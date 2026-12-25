import { api, type Version } from '../api';
import { pathOf } from '../address';
import type { App, Page } from '../app';
import { formatDateTime } from '../dates';
import { diffView } from '../diff/view';
import { h } from '../dom';
import { phone as phoneScreen } from '../screen';
import { reasonText } from '../texts';

export async function historyPage(app: App, id: number): Promise<Page> {
  await app.savers.settled(id);
  const document = await api.document(id);
  const list = h('ol', { class: 'versions' });
  const details = h('section', { class: 'version', 'aria-label': 'The version' });
  const phone = phoneScreen();
  let versions: Version[] = [];
  let buttons: HTMLElement[] = [];
  let current = document.text;
  let chosen: Version | undefined;

  /** On a phone the details stand under the version, on a computer beside the list. */
  function place(): void {
    const item = buttons[versions.findIndex((version) => version.id === chosen?.id)]?.parentElement;
    if (phone.matches && item) item.append(details);
    else element.append(details);
    details.hidden = !chosen;
  }

  async function load(): Promise<void> {
    versions = await api.versions(id);
    const now = Date.now();
    buttons = versions.map((version) =>
      h(
        'button',
        {
          type: 'button',
          'aria-expanded': 'false',
          onclick: () => void app.attempt(() => choose(version)),
        },
        h('b', {}, `Version ${version.number}`),
        h('span', { class: 'secondary' }, formatDateTime(version.created_at, now)),
        h('span', {}, version.author_name ?? 'You'),
        h('span', { class: 'secondary' }, reasonText(version)),
      ),
    );
    list.replaceChildren(...buttons.map((button) => h('li', {}, button)));
  }

  async function choose(version: Version, message = ''): Promise<void> {
    // A second tap closes the version on a phone, where the details are inside the list.
    chosen = phone.matches && chosen?.id === version.id && message === '' ? undefined : version;
    buttons.forEach((button, i) => {
      button.setAttribute('aria-expanded', String(versions[i]?.id === chosen?.id));
    });
    if (chosen) await show(chosen, message);
    place();
  }

  async function show(version: Version, message: string): Promise<void> {
    const { text } = await api.version(version.id);
    const previous = versions.find(({ number }) => number === version.number - 1);
    const others = versions.filter(({ id: other }) => other !== version.id);
    const result = h('div');
    const select = h(
      'select',
      { id: 'compared-with', onchange: () => void app.attempt(compare) },
      ...(previous
        ? [h('option', { value: 'previous' }, 'the previous version')]
        : [h('option', { value: 'nothing' }, 'an empty document')]),
      h('option', { value: 'current' }, 'the current text'),
      ...others.map(({ id: other, number }) =>
        h('option', { value: String(other) }, `version ${number}`),
      ),
    );

    /** The older text is always the first one, so that added text is really newer. */
    async function compare(): Promise<void> {
      const { value } = select;
      const self = `version ${version.number}`;
      if (value === 'nothing') {
        result.replaceChildren(diffView('', text, { before: 'the empty document', after: self }));
      } else if (value === 'current') {
        result.replaceChildren(
          diffView(text, current, { before: self, after: 'the current text' }),
        );
      } else {
        const other =
          value === 'previous' ? previous : others.find((one) => String(one.id) === value);
        if (!other) return;
        const answer = await api.version(other.id);
        if (select.value !== value) return;
        const name = `version ${other.number}`;
        result.replaceChildren(
          other.number < version.number
            ? diffView(answer.text, text, { before: name, after: self })
            : diffView(text, answer.text, { before: self, after: name }),
        );
      }
    }

    await compare();
    if (chosen !== version) return;
    details.replaceChildren(
      h(
        'header',
        {},
        h('h2', {}, `Version ${version.number}`),
        h('label', { for: 'compared-with', class: 'secondary' }, 'compared with'),
        select,
        text === current
          ? h('span', { class: 'secondary' }, 'The current text')
          : h(
              'button',
              { type: 'button', class: 'accept', onclick: () => void restore(version) },
              'Restore this version',
            ),
      ),
      ...(message === '' ? [] : [h('p', { role: 'status', class: 'message' }, message)]),
      h(
        'dl',
        {},
        h('dt', {}, 'Author'),
        h('dd', {}, version.author_name ?? 'You'),
        h('dt', {}, 'Reason'),
        h('dd', {}, reasonText(version)),
        ...(version.comment_text === null
          ? []
          : [h('dt', {}, 'Comment'), h('dd', {}, version.comment_text)]),
        ...(version.proposal_id === null
          ? []
          : [
              h('dt', {}, 'Proposal'),
              h(
                'dd',
                {},
                h('a', { href: pathOf.proposal(version.proposal_id) }, 'Open the proposal'),
              ),
            ]),
      ),
      result,
    );
  }

  async function restore(version: Version): Promise<void> {
    await app.attempt(async () => {
      current = (await api.restore(id, version.id)).text;
      await load();
      const [last] = versions;
      if (!last) return;
      await choose(
        last,
        `Version ${last.number} was created with the text of version ${version.number}. ` +
          'All other versions are kept.',
      );
    });
  }

  await load();
  const element = h(
    'div',
    { class: 'history' },
    h(
      'section',
      { class: 'list', 'aria-label': 'Versions' },
      h('a', { href: pathOf.document(id) }, 'Back to the document'),
      h('h1', { tabindex: '-1' }, `History: ${document.name}`),
      list,
    ),
  );
  if (!phone.matches && versions[0]) await choose(versions[0]);
  phone.addEventListener('change', place);
  return {
    title: `History: ${document.name}`,
    element,
    leave: () => phone.removeEventListener('change', place),
  };
}
