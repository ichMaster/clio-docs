import { api, type WaitingProposal } from '../api';
import { pathOf } from '../address';
import type { App, Page } from '../app';
import { partsOf } from '../comments/review';
import { formatted } from '../diff/view';
import { formatDateTime } from '../dates';
import { h, keepFocus } from '../dom';
import { oneAtATime } from '../oneAtATime';
import { phone } from '../screen';

/** All proposals that wait for a decision. */
export async function proposalsPage(app: App): Promise<Page> {
  const about = h('p', { class: 'secondary' });
  const rows = h('tbody');
  const columns = ['Document', 'Request and change', 'Agent', 'Status', 'Action'].map((name) =>
    h('th', { scope: 'col' }, name),
  );
  const table = h('table', { class: 'proposals' }, h('thead', {}, h('tr', {}, ...columns)), rows);
  let shown = '';

  async function read(): Promise<void> {
    const proposals = await api.waitingProposals();
    if (JSON.stringify(proposals) === shown) return;
    shown = JSON.stringify(proposals);
    const now = Date.now();
    about.textContent =
      proposals.length === 0
        ? 'No proposal is waiting for you.'
        : `${proposals.length} waiting. Documents do not change until you accept a proposal.`;
    keepFocus(rows, () => rows.replaceChildren(...proposals.map((item) => row(item, now))));
    table.hidden = proposals.length === 0;
  }

  await read();
  const load = oneAtATime(async () => void (await app.attempt(read)));
  const element = h(
    'div',
    { class: 'page' },
    h('h1', { tabindex: '-1' }, 'Proposals'),
    about,
    table,
  );
  return {
    title: 'Proposals',
    element,
    refresh: () => {},
    changed: () => void load(),
  };
}

function row(item: WaitingProposal, now: number): HTMLElement {
  const change = h('div', { class: 'preview diff markdown' });
  // On a phone there is no room for the change, so its text is not read either.
  if (!phone().matches) void preview(item, change);
  const request = item.comment_text ?? item.note;
  return h(
    'tr',
    {},
    h('th', { scope: 'row' }, item.document_name),
    h('td', {}, ...(request ? [h('p', { class: 'request' }, request)] : []), change),
    h(
      'td',
      {},
      item.agent_name,
      h('span', { class: 'note' }, formatDateTime(item.created_at, now)),
    ),
    item.is_out_of_date
      ? h(
          'td',
          { class: 'state out-of-date' },
          'Out of date',
          h('span', { class: 'note' }, 'The same part of the text was changed later.'),
        )
      : h('td', { class: 'state' }, 'Ready'),
    h(
      'td',
      {},
      h(
        'a',
        {
          href: pathOf.proposal(item.id),
          class: 'button',
          'aria-label': `Review: ${item.document_name}, ${item.agent_name}`,
        },
        'Review',
      ),
    ),
  );
}

async function preview(item: WaitingProposal, place: HTMLElement): Promise<void> {
  const review = await api.proposal(item.id).catch(() => undefined); // the list is enough
  if (!review) return;
  place.append(...partsOf(review).parts.flatMap(({ show }) => show(formatted)));
}
