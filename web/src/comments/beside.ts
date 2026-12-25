import {
  api,
  ApiFailure,
  type BlockPlace,
  type Comment,
  type CommentList,
  type DocumentText,
  type Review,
} from '../api';
import { pathOf } from '../address';
import type { App } from '../app';
import { viewSwitch } from '../diff/view';
import { h } from '../dom';
import type { Insert, OpenEditor } from '../editor/open';
import type { Saver } from '../editor/saver';
import { oneAtATime } from '../oneAtATime';
import { phone, wide } from '../screen';
import { errorText, proposalText } from '../texts';
import { Card, type CardActions } from './card';
import { TextField } from './field';
import { blockOf, partsOf, SETTLE } from './review';

const GAP = 10; // pixels between cards
const NEW = 'new comment'; // the name of the block that the user has chosen
const NOT_SAVED = 'The changes can be shown when your text is saved.';
const CHOOSE_ANOTHER = 'The block was deleted. Press the number of another one.';

interface Item {
  name: string;
  /** The number of the block in the text that the server has. */
  number: number | null;
  revision: number;
  card: Card;
  comment?: Comment;
  proposal?: Review;
}

/** The proposal whose changes are shown in the text. */
interface Reviewed {
  review: Review;
  signature: string;
  /** Whether the changes are on the screen, and the user has had the time to see them. */
  isSettled: boolean;
  elements: HTMLElement[];
  /** The shown changes by the number of the block that each of them hides. */
  replaced: Map<number, HTMLElement>;
}

/**
 * Comments beside the text, or under their blocks on a narrow screen. The positions follow the
 * user's edits here, and the server's after every save.
 */
export class Comments {
  readonly element = h('div', { class: 'commented' });
  readonly form: HTMLFormElement;
  private readonly numbers = h('div', { class: 'numbers', role: 'group', 'aria-label': 'Blocks' });
  private readonly cards = h('div', { class: 'cards', role: 'region', 'aria-label': 'Comments' });
  private readonly label = h('label', { for: 'new-comment' });
  private readonly problem = h('p', { role: 'status' });
  private readonly button = h('button', { type: 'submit', class: 'primary' }, 'Send to Tiro');
  private readonly field: TextField;
  private readonly observer = new ResizeObserver(() => this.layOut());
  private readonly known = new Map<string, Card>();
  /**
   * Comments that were closed while the page is open. They stay until it is left, so that the user
   * sees what became of them and can reopen them.
   */
  private readonly closedHere = new Set<number>();
  private editor: OpenEditor | undefined;
  private list: CommentList = { draft_revision: 0, comments: [] };
  /** The block beside which each card stood last. */
  private readonly stood = new Map<string, number>();
  /** Proposals that do not answer a comment. */
  private loose: Review[] = [];
  private items: Item[] = [];
  private reviewed: Reviewed | undefined;
  /** The closed comment that the user is choosing a block for. */
  private reopened: Comment | undefined;
  /** What is on its way for the chosen block, and later whether it has worked. */
  private sending: Promise<boolean> | undefined;
  private frame = 0;
  private timer: ReturnType<typeof setTimeout> | undefined;
  isClosedShown = false;

  constructor(
    private readonly app: App,
    private readonly id: number,
    private readonly saver: Saver,
    /** Show the text of the server, if it is newer. */
    private readonly check: () => Promise<void>,
    /** Show the text of an accepted proposal. */
    private readonly take: (document: DocumentText) => void,
  ) {
    this.field = new TextField(
      `document ${id}`,
      { id: 'new-comment', placeholder: 'Write what to change' },
      () => this.form.requestSubmit(this.button),
    );
    const cancel = h('button', { type: 'button', onclick: () => this.cancel() }, 'Cancel');
    this.form = h(
      'form',
      {
        class: 'new-comment',
        hidden: true,
        onsubmit: (event) => {
          event.preventDefault();
          void this.once(() => this.send());
        },
        onkeydown: (event) => {
          if ((event as KeyboardEvent).key === 'Escape') this.cancel();
        },
      },
      this.label,
      this.field.element,
      h('div', { class: 'buttons' }, cancel, this.button),
      this.problem,
    );
    this.numbers.addEventListener('keydown', (event) => this.moveAlong(event));
    wide().addEventListener('change', this.onResize);
  }

  /** Stand beside this editor. */
  attach(editor: OpenEditor): void {
    this.editor = editor;
    this.element.replaceChildren(this.numbers, editor.element, this.cards);
    this.observer.disconnect();
    this.observer.observe(editor.element);
    for (const { card } of this.items) this.observer.observe(card.element);
    this.place();
  }

  /** There is no text to stand beside, because the user has to choose between two. */
  detach(): void {
    this.cancel();
    this.hide();
    this.editor = undefined;
  }

  leave(): void {
    this.editor = undefined; // it is closed, and an answer can still be on its way
    this.observer.disconnect();
    cancelAnimationFrame(this.frame);
    clearTimeout(this.timer);
    wide().removeEventListener('change', this.onResize);
  }

  /** The editor shows a newer text of the server. */
  replaced(): void {
    // The changes are attached to the blocks beside them, and go when such a block is exchanged.
    if (this.reviewed?.elements.some((element) => !element.isConnected)) {
      clearTimeout(this.timer);
      Object.assign(this.reviewed, { signature: '', isSettled: false, replaced: new Map() });
      this.editor?.insert([]);
    }
    this.place();
    if (this.form.hidden || this.reopened || this.editor?.anchors().has(NEW)) return;
    this.label.textContent = CHOOSE_ANOTHER;
  }

  /** The user has typed something. */
  edited(): void {
    this.layOut();
  }

  /** The server has the text of this editor now. */
  saved(): void {
    if (this.list.draft_revision !== this.saver.revision) void this.load();
  }

  showClosed(isShown: boolean): void {
    this.isClosedShown = isShown;
    void this.load();
  }

  /** Read the comments and the shown proposal again. */
  readonly load = oneAtATime(async () => {
    try {
      const [list, waiting] = await Promise.all([this.comments(), api.waitingProposals()]);
      const loose = waiting.filter(
        ({ document_id, comment_id }) => document_id === this.id && comment_id === null,
      );
      const [shown, ...reviews] = await Promise.all([
        this.reviewed && api.proposal(this.reviewed.review.id),
        ...loose.map(({ id }) => api.proposal(id)),
      ]);
      this.list = list;
      this.loose = reviews;
      if (shown && shown.id === this.reviewed?.review.id) this.showReview(shown);
    } catch (failure) {
      this.failed(failure);
      return;
    }
    this.show();
  });

  private async comments(): Promise<CommentList> {
    const isAllNeeded = this.isClosedShown || this.closedHere.size > 0;
    const list = await api.comments(this.id, isAllNeeded ? 'all' : 'open');
    const open = openIn(list);
    const closed = openIn(this.list).filter((id) => !open.includes(id));
    for (const id of closed) this.closedHere.add(id);
    return closed.length === 0 || isAllNeeded ? list : api.comments(this.id, 'all');
  }

  /** Show the changes of a proposal in the text, or on a page of its own on a phone. */
  async review(id: number): Promise<void> {
    if (phone().matches) return this.app.go(pathOf.proposal(id));
    const isSaved = await this.saver.save();
    this.hide();
    if (!this.editor) return; // the user has to choose between two texts, or has left the page
    if (!isSaved) return this.app.notify(NOT_SAVED);
    let review = await api.proposal(id);
    if (review.draft_revision !== this.saver.revision) {
      await this.check();
      review = await api.proposal(id);
    }
    if (review.state !== 'pending') {
      this.app.notify(`This proposal is no longer waiting. ${proposalText(review)}`);
      return this.load();
    }
    this.showReview(review, true);
    this.show();
    const [first] = this.element.querySelectorAll('.change');
    first?.scrollIntoView({ block: 'center' });
    this.items.find((item) => proposalsOf(item).includes(id))?.card.focus();
  }

  private failed(failure: unknown): void {
    if (!(failure instanceof ApiFailure)) throw failure;
    // Without a connection there is nothing to say: everything is read again after the next one.
    if (failure.code === 'not_signed_in') this.app.signedOut();
  }

  private show(): void {
    const comments = this.list.comments.filter(
      ({ id, state }) => state === 'open' || this.isClosedShown || this.closedHere.has(id),
    );
    this.items = [
      ...comments.map((comment) => ({
        name: `comment ${comment.id}`,
        number: comment.block_index,
        revision: this.list.draft_revision,
        card: this.card(`comment ${comment.id}`, comment),
        comment,
      })),
      ...this.loose.map((proposal) => ({
        name: `proposal ${proposal.id}`,
        number: blockOf(partsOf(proposal).parts),
        revision: proposal.draft_revision,
        card: this.card(`proposal ${proposal.id}`, undefined),
        proposal,
      })),
    ];
    for (const [name, card] of this.known) {
      if (this.items.some((item) => item.card === card)) continue;
      this.observer.unobserve(card.element);
      card.element.remove();
      this.known.delete(name);
    }
    this.place();
  }

  private card(name: string, comment: Comment | undefined): Card {
    let card = this.known.get(name);
    if (!card) {
      card = new Card(this.actions, comment);
      this.known.set(name, card);
      this.observer.observe(card.element);
    }
    return card;
  }

  /** Tell the editor where the comments are. While text is unsaved, the editor knows it better. */
  private place(): void {
    const { editor, saver } = this;
    if (!editor) return;
    const here = editor.anchors();
    const numbers = new Map<string, number>();
    const last = editor.blocks().length;
    for (const { name, number, revision } of this.items) {
      const isCurrent = revision === saver.revision && !saver.isPending;
      const place = isCurrent ? number : (here.get(name) ?? number);
      if (place !== null) this.stood.set(name, place);
      const beside = place ?? this.stood.get(name);
      if (beside !== undefined) numbers.set(name, Math.min(beside, last));
    }
    const chosen = here.get(NEW);
    if (chosen !== undefined) numbers.set(NEW, chosen);
    editor.setAnchors(numbers);

    this.items.sort((a, b) => (numbers.get(a.name) ?? 0) - (numbers.get(b.name) ?? 0));
    const reviewed = this.reviewed && {
      id: this.reviewed.review.id,
      canAccept: this.reviewed.review.merged !== null,
      isSettled: this.reviewed.isSettled,
    };
    this.items.forEach(({ name, card, comment, proposal }, i) => {
      const isDeleted = comment?.block_index === null;
      const number = isDeleted ? undefined : numbers.get(name);
      card.show({ ...(comment && { comment }), ...(proposal && { proposal }), number, reviewed });
      // Moving an element takes the focus away, so only what is in the wrong place is moved.
      const there = this.cards.children[i];
      if (there !== card.element) this.cards.insertBefore(card.element, there ?? null);
    });
    this.layOut();
  }

  /** Put the numbers and the cards beside their blocks after everything has its size. */
  private layOut(): void {
    cancelAnimationFrame(this.frame);
    this.frame = requestAnimationFrame(() => this.measure());
  }

  private measure(): void {
    const { editor } = this;
    if (!editor || !this.element.isConnected) return;
    const anchors = editor.anchors();
    const blocks = editor.blocks();
    // A block without a text of its own on the screen is where its changes are shown.
    const elements = blocks.map((block, i) => this.reviewed?.replaced.get(i + 1) ?? block);
    this.element.classList.toggle('unplaced', blocks.length === 0);
    const isBeside = wide().matches;
    const placed = this.items.map(({ name, card }) => ({
      number: Math.min(anchors.get(name) ?? 1, blocks.length),
      element: card.element,
      height: card.element.offsetHeight,
    }));

    const spaces = new Map<number, number>();
    if (!isBeside) {
      for (const { number, height } of placed) {
        spaces.set(number, (spaces.get(number) ?? GAP) + height + GAP);
      }
    }
    for (const [number, element] of this.reviewed?.replaced ?? []) {
      element.style.marginBottom = spaces.has(number) ? `${spaces.get(number)}px` : '';
    }
    editor.reserve(spaces);

    const { top } = this.element.getBoundingClientRect();
    const places = elements.map((element) => element.getBoundingClientRect());
    this.showNumbers(elements, anchors.get(NEW));
    [...this.numbers.children].forEach((button, i) => {
      (button as HTMLElement).style.top = `${(places[i]?.top ?? 0) - top}px`;
    });
    let free = 0;
    for (const { number, element, height } of placed) {
      const block = places[number - 1];
      const wanted = block ? (isBeside ? block.top : block.bottom + GAP) - top : 0;
      const at = Math.max(wanted, free);
      element.style.top = `${at}px`;
      free = at + height + GAP;
    }
    this.element.style.minHeight = `${free}px`;
  }

  private showNumbers(blocks: HTMLElement[], chosen: number | undefined): void {
    const { numbers } = this;
    while (numbers.children.length > blocks.length) numbers.lastChild?.remove();
    for (let number = numbers.children.length + 1; number <= blocks.length; number++) {
      const button = h(
        'button',
        {
          type: 'button',
          'aria-label': `Comment on block ${number}`,
          onclick: () => void this.choose(number),
        },
        String(number),
      );
      numbers.append(button);
    }
    [...numbers.children].forEach((button, i) => {
      const isChosen = i + 1 === chosen;
      button.setAttribute('aria-pressed', String(isChosen));
      button.setAttribute('data-kind', blocks[i]?.tagName.toLowerCase() ?? '');
      // One stop for the Tab key: the arrows go from number to number.
      button.setAttribute('tabindex', isChosen || (!chosen && i === 0) ? '0' : '-1');
    });
    if (chosen) this.label.textContent = this.question(chosen);
  }

  private moveAlong(event: KeyboardEvent): void {
    const step = { ArrowDown: 1, ArrowUp: -1 }[event.key];
    const buttons = [...this.numbers.children] as HTMLElement[];
    const next = buttons[buttons.indexOf(event.target as HTMLElement) + (step ?? NaN)];
    if (!next) return;
    event.preventDefault();
    for (const button of buttons) button.tabIndex = button === next ? 0 : -1;
    next.focus();
  }

  private question(number: number): string {
    return this.reopened ? `Reopen the comment on block ${number}` : `Comment on block ${number}`;
  }

  /** Send something for the chosen block. Until the answer comes, nothing else is sent. */
  private async once(send: () => Promise<boolean>): Promise<void> {
    if (this.sending) return;
    this.button.disabled = true;
    this.sending = send();
    try {
      await this.sending;
    } finally {
      this.sending = undefined;
      this.button.disabled = false;
    }
  }

  private async choose(number: number): Promise<void> {
    const { editor, reopened, sending } = this;
    if (!editor) return;
    if (sending) return this.chooseAfter(sending, editor, number);
    if (reopened) return this.once(() => this.reopenAt(reopened, number));
    editor.setAnchors(new Map([...editor.anchors(), [NEW, number]]));
    editor.choose(number);
    this.label.textContent = this.question(number);
    this.problem.textContent = '';
    this.form.hidden = false;
    this.field.element.hidden = false;
    this.layOut();
    this.field.element.focus();
    editor.blocks()[number - 1]?.scrollIntoView({ block: 'nearest' });
  }

  /** The block chosen before belongs to what is on its way, so this one has to wait. */
  private async chooseAfter(
    sending: Promise<boolean>,
    editor: OpenEditor,
    number: number,
  ): Promise<void> {
    const block = editor.blocks()[number - 1];
    const button = this.numbers.children[number - 1] as HTMLElement | undefined;
    button?.focus();
    if (this.reopened || !(await sending) || !block) return;
    // The user can have gone on to something else.
    if (this.editor !== editor || document.activeElement !== button) return;
    const place = editor.blocks().indexOf(block) + 1;
    if (place > 0) await this.choose(place);
  }

  private cancel(): void {
    const { activeElement } = document;
    const isHere = activeElement === document.body || this.form.contains(activeElement);
    this.reopened = undefined;
    this.form.hidden = true;
    this.form.classList.remove('choosing');
    const { editor } = this;
    if (!editor) return;
    const chosen = editor.anchors();
    const number = chosen.get(NEW);
    chosen.delete(NEW);
    editor.setAnchors(chosen);
    editor.choose(undefined);
    this.layOut();
    // The answer to a comment can come when the user is typing in the text again.
    if (number && isHere) (this.numbers.children[number - 1] as HTMLElement | undefined)?.focus();
  }

  /** The place of a block in the text that the server has. */
  private async placeOf(name: string): Promise<BlockPlace | undefined> {
    const isSaved = await this.saver.save();
    const number = this.editor?.anchors().get(name);
    const text = number === undefined ? undefined : this.editor?.blockText(number);
    if (!isSaved || number === undefined || text === undefined) return undefined;
    return { draft_revision: this.saver.revision, block_index: number, block_text: text };
  }

  private async send(): Promise<boolean> {
    const { text } = this.field;
    if (text === '') this.field.element.focus();
    if (text === '' || !this.editor?.anchors().has(NEW)) return false;
    this.problem.textContent = '';
    try {
      const place = await this.placeOf(NEW);
      if (!place) {
        this.problem.textContent = 'Not sent, because the text of the document is not saved yet.';
        return false;
      }
      await api.createComment(this.id, place, text);
    } catch (failure) {
      this.failed(failure);
      const { code } = failure as ApiFailure;
      this.problem.textContent = `Not sent. ${errorText(code)}`;
      if (code === 'document_changed') await this.check();
      return false;
    }
    this.field.sent(text);
    if (this.field.text === '') this.cancel();
    void this.load();
    return true;
  }

  private readonly actions: CardActions = {
    reply: async (comment, text) => {
      await api.reply(comment.id, text);
      void this.load();
    },
    retry: async (comment) => {
      await api.retry(comment.id);
      await this.load();
    },
    close: async (comment) => {
      await api.closeComment(comment.id);
      this.closedHere.add(comment.id);
      await this.load();
    },
    reopen: async (comment) => {
      if (comment.block_index === null) return this.chooseFor(comment);
      try {
        await api.reopenComment(comment.id);
      } catch (failure) {
        if ((failure as ApiFailure).code !== 'block_deleted') throw failure;
        return this.chooseFor(comment);
      }
      this.closedHere.delete(comment.id);
      await this.load();
    },
    review: (id) => this.review(id),
    hide: () => {
      this.hide();
      this.show();
    },
    accept: () => this.accept(),
    reject: async (id) => {
      await api.reject(id);
      if (this.reviewed?.review.id === id) this.hide();
      await this.load();
    },
    redo: async (id) => {
      await api.redo(id);
      if (this.reviewed?.review.id === id) this.hide();
      await this.load();
    },
    signedOut: () => this.app.signedOut(),
  };

  /** The block of a closed comment does not exist any more: the user chooses another one. */
  private chooseFor(comment: Comment): void {
    this.cancel();
    this.reopened = comment;
    this.label.textContent = 'Press the number of the block for this comment';
    this.problem.textContent = '';
    this.field.element.hidden = true;
    this.form.classList.add('choosing');
    this.form.hidden = false;
    (this.numbers.firstElementChild as HTMLElement | null)?.focus();
  }

  private async reopenAt(comment: Comment, number: number): Promise<boolean> {
    const { editor } = this;
    editor?.setAnchors(new Map([...editor.anchors(), [NEW, number]]));
    try {
      const place = await this.placeOf(NEW);
      if (!place) {
        this.problem.textContent = 'Not reopened, because the text is not saved yet.';
        return false;
      }
      await api.reopenComment(comment.id, place);
    } catch (failure) {
      this.failed(failure);
      const { code } = failure as ApiFailure;
      this.problem.textContent = errorText(code);
      if (code === 'document_changed') await this.check();
      return false;
    }
    this.closedHere.delete(comment.id);
    this.cancel();
    void this.load();
    return true;
  }

  /** Mark in the text what the proposal changes. */
  private showReview(review: Review, isNew = false): void {
    if (!this.editor) return;
    if (review.state !== 'pending') {
      this.hide();
      this.app.notify(`This proposal is no longer waiting. ${proposalText(review)}`);
      return;
    }
    const { parts, signature } = partsOf(review);
    // The user has typed since: the shown changes move with the text until it is saved.
    const isCurrent = review.draft_revision === this.saver.revision && !this.saver.isPending;
    if (!isNew && !isCurrent) return;
    if (this.reviewed?.signature === signature && !isNew) {
      this.reviewed.review = review;
      return;
    }
    const replaced = new Map<number, HTMLElement>();
    const changes = parts.map(() => h('div', { class: 'change diff markdown' }));
    const choice = viewSwitch((how) =>
      parts.forEach((part, i) => changes[i]?.replaceChildren(...part.show(how))),
    );
    const inserts = parts.map(({ replaces, after }, i): Insert => {
      // Everything has to be inside this element: the editor takes the rest for the user's text.
      const content = [changes[i] ?? '', ...(i === parts.length - 1 ? [choice] : [])];
      const element = h('div', {}, ...content);
      if (replaces !== undefined) replaced.set(replaces, element);
      return { element, replaces, after };
    });
    const elements = inserts.map(({ element }) => element);
    const reviewed = { review, signature, isSettled: false, elements, replaced };
    this.reviewed = reviewed;
    this.editor.insert(inserts);
    clearTimeout(this.timer);
    this.timer = setTimeout(() => {
      reviewed.isSettled = true;
      this.place();
    }, SETTLE);
  }

  private hide(): void {
    if (!this.reviewed) return;
    this.reviewed = undefined;
    this.editor?.insert([]);
    this.layOut();
  }

  private async accept(): Promise<void> {
    const { reviewed, editor } = this;
    if (!reviewed || !editor) return;
    const card = this.items.find((item) => proposalsOf(item).includes(reviewed.review.id))?.card;
    // What is typed now would be based on the text before the acceptance.
    editor.allowTyping(false);
    try {
      if (!(await this.saver.save())) {
        card?.say('Not accepted, because your last changes are not saved yet.');
        return;
      }
      let { review } = reviewed;
      if (review.draft_revision !== this.saver.revision) {
        review = await api.proposal(review.id);
        if (partsOf(review).signature !== reviewed.signature)
          return this.changedSince(review, card);
      }
      const document = await api.accept(review.id, review.draft_revision);
      this.hide();
      if (review.comment_id !== null) this.closedHere.add(review.comment_id);
      this.take(document);
      await this.load();
    } catch (failure) {
      const review = failure instanceof ApiFailure && failure.fields.proposal;
      if (!review) throw failure;
      await this.check();
      this.changedSince(review as Review, card);
    } finally {
      if (this.editor === editor) editor.allowTyping(true);
    }
  }

  /** The text is not the one that the user has seen, so nothing is accepted. */
  private changedSince(review: Review, card: Card | undefined): void {
    if (review.state === 'pending') this.reviewed = undefined;
    this.showReview(review, true);
    this.show();
    if (review.state === 'pending') {
      card?.say('Not accepted: the text was changed. Check the changes and accept them again.');
    }
  }

  private readonly onResize = () => this.layOut();
}

const openIn = ({ comments }: CommentList) =>
  comments.filter(({ state }) => state === 'open').map(({ id }) => id);

function proposalsOf({ comment, proposal }: Item): number[] {
  return proposal ? [proposal.id] : (comment?.proposals.map(({ id }) => id) ?? []);
}
