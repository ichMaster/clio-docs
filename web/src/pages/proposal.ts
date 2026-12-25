import { api, ApiFailure, type Review } from '../api';
import { pathOf } from '../address';
import type { App, Page } from '../app';
import { blockOf, partsOf, SETTLE } from '../comments/review';
import { formatDateTime } from '../dates';
import { viewSwitch } from '../diff/view';
import { h, keepFocus } from '../dom';
import { oneAtATime } from '../oneAtATime';
import { phone } from '../screen';
import { errorText, proposalText } from '../texts';
import { documentPage } from './document';

/**
 * One proposal. On a computer the document opens at the changed text (A14). On a phone, and for a
 * proposal that is already decided, it has a page of its own.
 */
export async function proposalPage(app: App, id: number): Promise<Page> {
  const review = await api.proposal(id);
  if (review.state === 'pending' && !phone().matches) {
    history.replaceState(null, '', `${pathOf.document(review.document_id)}#proposal-${id}`);
    return documentPage(app, review.document_id);
  }
  // The last words typed on this device belong to the text that the proposal is compared with.
  await app.savers.settled(review.document_id);
  return new ProposalPage(app, await api.proposal(id));
}

class ProposalPage implements Page {
  readonly element: HTMLElement;
  readonly title: string;
  private readonly content = h('div', { class: 'proposal' });
  private readonly bar = h('div', { class: 'decision-bar' });
  private readonly message = h('p', { role: 'status', class: 'message' });
  private signature = '';
  /** Whether the user has had the time to see the changes. */
  private isSettled = false;
  private timer: ReturnType<typeof setTimeout> | undefined;

  constructor(
    private readonly app: App,
    private review: Review,
  ) {
    this.title = `Proposal: ${review.document_name}`;
    this.element = h(
      'article',
      { class: 'proposal-page' },
      h('a', { href: '/proposals', class: 'back' }, 'All proposals'),
      this.content,
      this.bar,
    );
    this.show(review);
  }

  refresh(): void {}

  leave(): void {
    clearTimeout(this.timer);
  }

  changed(): void {
    void this.load();
  }

  private readonly load = oneAtATime(async () => {
    try {
      this.show(await api.proposal(this.review.id));
    } catch (failure) {
      this.failed(failure);
    }
  });

  private show(review: Review): void {
    this.review = review;
    const { parts, signature } = partsOf(review);
    const isPending = review.state === 'pending';
    const next = `${review.state} ${signature}`;
    if (next === this.signature) return;
    this.signature = next;

    const name = isPending
      ? `${review.document_name}, block ${blockOf(parts)}`
      : review.document_name;
    const time = formatDateTime(review.created_at, Date.now());
    const changes = parts.map(() => h('div', { class: 'change diff markdown' }));
    const choice = viewSwitch((how) =>
      parts.forEach((part, i) => changes[i]?.replaceChildren(...part.show(how))),
    );
    const outcome = proposalText({
      ...review,
      is_out_of_date: isPending && review.merged === null,
    });
    this.content.replaceChildren(
      h('h1', { tabindex: '-1' }, name),
      h('p', { class: 'secondary' }, `Proposal from ${review.agent_name}. ${time}`),
      ...(review.comment_text === null
        ? []
        : [h('p', { class: 'asked' }, h('b', {}, 'Comment: '), review.comment_text)]),
      ...(review.note === null
        ? []
        : [h('p', {}, h('b', {}, `${review.agent_name}: `), review.note)]),
      ...(outcome === '' ? [] : [h('p', { class: 'outcome' }, outcome)]),
      ...(isPending ? [choice, ...changes] : []),
      h('a', { href: pathOf.document(review.document_id) }, 'Open the whole document'),
    );
    keepFocus(this.bar, () => this.bar.replaceChildren(this.message, ...this.buttons()));
    this.isSettled = false;
    this.allow();
    clearTimeout(this.timer);
    this.timer = setTimeout(() => {
      this.isSettled = true;
      this.allow();
    }, SETTLE);
  }

  /** Enable the buttons for what the user can do now. */
  private allow(): void {
    for (const button of this.bar.querySelectorAll('button')) {
      const isPossible = button.className !== 'accept' || this.review.merged !== null;
      button.disabled = !this.isSettled || !isPossible;
    }
  }

  private buttons(): HTMLElement[] {
    if (this.review.state !== 'pending') return [];
    const canRedo = this.review.merged === null && this.review.comment_id !== null;
    const redo = h(
      'button',
      { type: 'button', class: 'redo', onclick: () => void this.decide(() => this.redo()) },
      'Ask for a new proposal',
    );
    return [
      ...(canRedo ? [redo] : []),
      h(
        'button',
        { type: 'button', onclick: () => void this.decide(() => api.reject(this.review.id)) },
        'Reject',
      ),
      h(
        'button',
        { type: 'button', class: 'accept', onclick: () => void this.decide(() => this.accept()) },
        'Accept',
      ),
    ];
  }

  private accept(): Promise<unknown> {
    return api.accept(this.review.id, this.review.draft_revision);
  }

  private async redo(): Promise<void> {
    await api.redo(this.review.id);
    this.message.textContent =
      'Tiro is asked for a new proposal. It will appear in the document and in the list.';
  }

  private async decide(action: () => Promise<unknown>): Promise<void> {
    for (const button of this.bar.querySelectorAll('button')) button.disabled = true;
    this.message.textContent = '';
    try {
      await action();
      await this.load();
    } catch (failure) {
      this.failed(failure);
    } finally {
      this.allow();
    }
  }

  private failed(failure: unknown): void {
    if (!(failure instanceof ApiFailure)) throw failure;
    if (failure.code === 'not_signed_in') return this.app.signedOut();
    const review = failure.fields.proposal as Review | undefined;
    if (review) this.show(review);
    this.message.textContent =
      failure.code === 'document_changed'
        ? 'Not accepted: the text was changed. Check the changes and accept them again.'
        : errorText(failure.code);
  }
}
