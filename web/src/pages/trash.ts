import { api, type TrashItem } from '../api';
import type { App, Page } from '../app';
import { h } from '../dom';
import { removalText } from '../dates';
import { documents } from '../library/actions';
import { confirm } from '../library/dialogs';

export async function trashPage(app: App): Promise<Page> {
  const items = await api.trash();
  const now = Date.now();

  async function change(action: () => Promise<unknown>): Promise<void> {
    await app.attempt(async () => {
      await action();
      await app.refresh();
    });
  }

  async function remove(item: TrashItem): Promise<void> {
    const text = `${describe(item)} will be deleted with all versions. This cannot be undone.`;
    if (await confirm('Delete permanently?', text, 'Delete permanently')) {
      await change(() => api.remove(item.kind, item.id));
    }
  }

  async function empty(): Promise<void> {
    const text = `Everything in the trash will be deleted: ${summary(items)}. This cannot be undone.`;
    if (await confirm('Empty the trash?', text, 'Delete permanently')) {
      await change(api.emptyTrash);
    }
  }

  const row = (item: TrashItem) =>
    h(
      'tr',
      {},
      h(
        'th',
        { scope: 'row' },
        item.name,
        ...(item.kind === 'folder'
          ? [h('span', { class: 'note' }, `folder, ${documents(item.documents)}`)]
          : []),
      ),
      h('td', {}, item.was_in ?? 'Library'),
      h('td', {}, removalText(item.removed_at, now)),
      h(
        'td',
        { class: 'buttons' },
        h(
          'button',
          {
            type: 'button',
            'aria-label': `Restore: ${item.name}`,
            onclick: () => void change(() => api.recover(item.kind, item.id)),
          },
          'Restore',
        ),
        h(
          'button',
          {
            type: 'button',
            'aria-label': `Delete: ${item.name}`,
            onclick: () => void remove(item),
          },
          'Delete',
        ),
      ),
    );

  const columns = ['Name', 'Was in', 'Removed permanently', 'Actions'];
  const element = h(
    'div',
    { class: 'page' },
    h(
      'header',
      { class: 'page-header' },
      h('h1', { tabindex: '-1' }, 'Trash'),
      ...(items.length > 0
        ? [
            h(
              'button',
              { type: 'button', class: 'danger', onclick: () => void empty() },
              'Empty the trash',
            ),
          ]
        : []),
    ),
    h(
      'p',
      { class: 'secondary' },
      'Deleted items are kept for 30 days with their versions. Agents cannot see them.',
    ),
    items.length > 0
      ? h(
          'table',
          { class: 'trash' },
          h('thead', {}, h('tr', {}, ...columns.map((name) => h('th', { scope: 'col' }, name)))),
          h('tbody', {}, ...items.map(row)),
        )
      : h('p', {}, 'The trash is empty.'),
  );
  return { title: 'Trash', element };
}

function describe({ kind, name, documents: count }: TrashItem): string {
  return kind === 'document' ? `“${name}”` : `The folder “${name}” with ${documents(count)}`;
}

function summary(items: TrashItem[]): string {
  const folders = items.filter(({ kind }) => kind === 'folder').length;
  const count = items.reduce((sum, item) => sum + (item.kind === 'folder' ? item.documents : 1), 0);
  if (folders === 0) return documents(count);
  return `${folders === 1 ? '1 folder' : `${folders} folders`} and ${documents(count)}`;
}
