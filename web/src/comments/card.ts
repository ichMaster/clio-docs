import { ApiFailure, type Comment, type CommentProposal, type Entry, type Review } from '../api';
import { h, keepFocus } from '../dom';
import { errorText, failureText, proposalText, statusText } from '../texts';
import { TextField } from './field';

/** What the user can do on a card. A failure is shown on the card. */
export interface CardActions {
  reply(comment: Comment, text: string): Promise<void>;
  /** Ask Tiro again after it could not answer. */
  retry(comment: Comment): Promise<void>;
  close(comment: Comment): Promise<void>;
  reopen(comment: Comment): Promise<void>;
  /** Show the changes of a proposal in the text. */
  review(proposal: number): Promise<void>;
  hide(): void;
  accept(): Promise<void>;
  reject(proposal: number): Promise<void>;
  /** Ask Tiro for a proposal in place of one that is out of date. */
  redo(proposal: number): Promise<void>;
  signedOut(): void;
}

/** The proposal whose changes are shown in the text. */
export interface Reviewed {
  id: number;
  canAccept: boolean;
  /** Until then the user cannot decide. */
  isSettled: boolean;
}

interface Shown {
  comment?: Comment;
  proposal?: Review;
  /** The number of the block now. */
  number: number | undefined;
  reviewed: Reviewed | undefined;
}

/** A comment with its thread, or a proposal without a comment. It keeps what is being typed. */
export class Card {
  readonly element = h('section', { class: 'card', tabindex: '-1' });
  private readonly content = h('div', { class: 'thread' });
  private readonly message = h('p', { role: 'status', class: 'message' });
  private readonly reply: { field: TextField; form: HTMLFormElement } | undefined;
  private comment: Comment | undefined;

  constructor(
    private readonly actions: CardActions,
    comment: Comment | undefined,
  ) {
    this.comment = comment;
    this.element.append(this.content, this.message);
    if (comment) {
      this.reply = this.replyForm(comment.id);
      this.element.append(this.reply.form);
    }
  }

  show({ comment, proposal, number, reviewed }: Shown): void {
    this.comment = comment;
    const place = number === undefined ? 'Deleted block' : `Block ${number}`;
    const label = comment ? 'Comment on' : 'Proposal for';
    this.element.setAttribute('aria-label', `${label} ${place[0]?.toLowerCase()}${place.slice(1)}`);
    const status = comment?.status ?? (proposal?.merged ? 'ready' : 'out_of_date');
    this.element.dataset.status = status;
    const text = comment ? statusText(comment) : proposal?.merged ? 'Proposal' : 'Out of date';
    keepFocus(this.content, () =>
      this.content.replaceChildren(
        h('header', {}, h('b', {}, place), h('span', { class: 'state' }, text)),
        ...(comment ? this.thread(comment, number, reviewed) : []),
        ...(proposal
          ? this.proposal({ ...proposal, is_out_of_date: proposal.merged === null }, reviewed)
          : []),
      ),
    );
    if (this.reply) this.reply.form.hidden = comment?.state === 'closed';
  }

  /** Say something on the card until the next action. */
  say(text: string): void {
    this.message.textContent = text;
  }

  focus(): void {
    this.element.focus({ preventScroll: true });
  }

  private thread(
    comment: Comment,
    number: number | undefined,
    reviewed: Reviewed | undefined,
  ): HTMLElement[] {
    const entries = [
      ...comment.replies.map((reply) => ({ at: reply.created_at, show: () => [entry(reply)] })),
      ...comment.proposals.map((item) => ({
        at: item.created_at,
        show: () => this.proposal(item, reviewed),
      })),
    ].sort((a, b) => a.at.localeCompare(b.at));
    if (comment.state === 'closed') {
      return [
        ...(number === undefined ? [h('blockquote', {}, comment.block_text)] : []),
        entry(comment, true),
        ...entries.flatMap(({ show }) => show()),
        h(
          'div',
          { class: 'buttons' },
          this.button('Reopen', () => this.actions.reopen(comment)),
        ),
      ];
    }
    return [
      entry(comment, true),
      ...entries.flatMap(({ show }) => show()),
      ...(comment.failure === null ? [] : this.failure(comment, comment.failure)),
    ];
  }

  private failure(comment: Comment, failure: string): HTMLElement[] {
    const isNotConnected = failure === 'not_connected';
    return [
      h(
        'p',
        { class: 'entry' },
        failureText(failure),
        ...(isNotConnected ? [' ', h('a', { href: '/settings' }, 'Open Settings')] : []),
      ),
      h(
        'div',
        { class: 'buttons' },
        this.button('Try again', () => this.actions.retry(comment)),
      ),
    ];
  }

  private proposal(item: CommentProposal, reviewed: Reviewed | undefined): HTMLElement[] {
    const what =
      item.note ?? (item.state === 'pending' ? 'proposes a change.' : 'proposed a change.');
    const about = h('p', { class: 'entry' }, h('b', {}, `${item.agent_name}:`), ` ${what}`);
    const outcome = proposalText(item);
    const result = outcome === '' ? [] : [h('p', { class: 'secondary' }, outcome)];
    if (item.state !== 'pending') return [about, ...result];

    const isShown = reviewed?.id === item.id;
    const name = (text: string) => `${text}: the proposal of ${item.agent_name}`;
    const review = this.button('Review', () => this.actions.review(item.id), 'review');
    review.setAttribute('aria-label', name('Review'));
    // Without a comment there is nothing that Tiro could answer.
    const redo =
      item.is_out_of_date && this.comment
        ? [this.button('Ask for a new proposal', () => this.actions.redo(item.id))]
        : [];
    if (!isShown) return [about, ...result, h('div', { class: 'buttons' }, review, ...redo)];

    const accept = this.button('Accept', () => this.actions.accept(), 'accept');
    accept.disabled = !reviewed.canAccept || !reviewed.isSettled;
    const reject = this.button('Reject', () => this.actions.reject(item.id));
    reject.disabled = !reviewed.isSettled;
    return [
      about,
      ...result,
      h('div', { class: 'buttons decision' }, accept, reject),
      h(
        'div',
        { class: 'buttons' },
        ...redo,
        h(
          'button',
          { type: 'button', class: 'link', onclick: () => this.actions.hide() },
          'Hide the changes',
        ),
      ),
    ];
  }

  private replyForm(id: number): { field: TextField; form: HTMLFormElement } {
    const submit = async () => {
      if (field.text === '' || !this.comment) return field.element.focus();
      const text = field.text;
      await this.actions.reply(this.comment, text);
      field.sent(text);
    };
    const send = h('button', { type: 'submit' }, 'Reply');
    const field = new TextField(
      `reply ${id}`,
      { 'aria-label': 'Reply', placeholder: 'Reply' },
      () => void this.run(send, submit),
    );
    const close = this.button('Close', async () => {
      if (this.comment) await this.actions.close(this.comment);
    });
    close.setAttribute('aria-label', 'Close the comment');
    const form = h(
      'form',
      {
        class: 'reply',
        onsubmit: (event) => {
          event.preventDefault();
          void this.run(send, submit);
        },
      },
      field.element,
      send,
      close,
    );
    return { field, form };
  }

  private button(text: string, action: () => Promise<void>, kind = ''): HTMLButtonElement {
    const button = h(
      'button',
      { type: 'button', class: kind, onclick: () => void this.run(button, action) },
      text,
    );
    return button;
  }

  /** A second click while the first one is being handled does nothing. */
  private async run(button: HTMLButtonElement, action: () => Promise<void>): Promise<void> {
    if (button.disabled) return;
    button.disabled = true;
    this.say('');
    try {
      await action();
    } catch (failure) {
      if (!(failure instanceof ApiFailure)) throw failure;
      if (failure.code === 'not_signed_in') this.actions.signedOut();
      else this.say(errorText(failure.code));
    } finally {
      button.disabled = false;
    }
  }
}

/** The user's own comment has no name: it is the first text on the card. */
function entry({ author_name, text }: Entry, isFirst = false): HTMLElement {
  const name = isFirst && !author_name ? [] : [h('b', {}, `${author_name ?? 'You'}:`), ' '];
  return h('p', { class: isFirst ? 'entry first' : 'entry' }, ...name, text);
}
