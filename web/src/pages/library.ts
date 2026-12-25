import { api, type DocumentItem, exportAddress, type Folder, type Kind } from '../api';
import { pathOf } from '../address';
import type { App, Page } from '../app';
import { formatDateTime } from '../dates';
import { h } from '../dom';
import {
  documents as documentsText,
  moveTo,
  moveToTrash,
  newDocument,
  newFolder,
  rename,
} from '../library/actions';
import { draggable } from '../library/drag';
import { nameOfFile, nameOfText, readMarkdown } from '../library/importing';
import { renameInPlace } from '../library/rename';
import { contents, countDocuments, pathTo } from '../library/tree';

export function libraryPage(app: App, folderId: number | null): Page {
  const path = pathTo(app.tree, folderId);
  const folder = path.at(-1);
  if (folderId !== null && !folder) return missing();

  const { folders, documents } = contents(app.tree, folderId);
  const now = Date.now();
  const heading = h('h1', { tabindex: '-1' }, folder?.name ?? 'Library');
  const importing = importPanel(app, folder);
  const importButton = h(
    'button',
    {
      type: 'button',
      'aria-expanded': 'false',
      onclick: () => showImport(Boolean(importing.hidden)),
    },
    'Import Markdown',
  );

  function showImport(isShown: boolean): void {
    importing.hidden = !isShown;
    importButton.setAttribute('aria-expanded', String(isShown));
    if (isShown) importing.querySelector('input')?.focus();
  }

  const rows = [
    ...folders.map((item) => {
      const count = countDocuments(app.tree, item.id);
      return row(app, 'folder', item, count === 0 ? 'empty' : documentsText(count), '');
    }),
    ...documents.map((item) => row(app, 'document', item, '', lastVersion(item, now))),
  ];
  const element = h(
    'div',
    { class: 'page' },
    ...(folder ? [breadcrumbs(path.slice(0, -1))] : []),
    h(
      'header',
      { class: 'page-header' },
      heading,
      ...(folder ? [folderActions(app, folder, heading)] : []),
      importButton,
      h('button', { type: 'button', onclick: () => void newFolder(app, folderId) }, 'New folder'),
      h(
        'button',
        { type: 'button', class: 'primary', onclick: () => void newDocument(app, folderId) },
        'New document',
      ),
    ),
    importing,
    rows.length > 0
      ? table(rows)
      : h('p', { class: 'secondary' }, folder ? 'This folder is empty.' : 'No documents yet.'),
    // On a computer the trash is in the sidebar.
    h('a', { href: '/trash', class: 'phone-only' }, 'Trash'),
  );
  if (location.hash === '#import') queueMicrotask(() => showImport(true));
  return { title: folder?.name ?? 'Library', element };
}

function missing(): Page {
  const element = h(
    'div',
    { class: 'page' },
    h('h1', { tabindex: '-1' }, 'Folder not found'),
    h('p', {}, 'It was deleted, or the address is wrong. Deleted folders are in the trash.'),
    h('a', { href: '/' }, 'Open the library'),
  );
  return { title: 'Folder not found', element };
}

function breadcrumbs(path: Folder[]): HTMLElement {
  const links = path.map(({ id, name }) => h('a', { href: pathOf.folder(id) }, name));
  return h(
    'p',
    { class: 'breadcrumbs' },
    h('a', { href: '/' }, 'Library'),
    ...links.flatMap((link) => [' / ', link]),
  );
}

function lastVersion({ version_created_at, version_author }: DocumentItem, now: number): string {
  return `${formatDateTime(version_created_at, now)}, ${version_author ?? 'you'}`;
}

function table(rows: HTMLElement[]): HTMLElement {
  const columns = ['Name', 'Latest version', 'Actions'].map((name) =>
    h('th', { scope: 'col' }, name),
  );
  return h(
    'table',
    { class: 'library' },
    h('thead', {}, h('tr', {}, ...columns)),
    h('tbody', {}, ...rows),
  );
}

function row(
  app: App,
  kind: Kind,
  item: { id: number; name: string },
  note: string,
  version: string,
): HTMLElement {
  const link = h('a', { href: pathOf[kind](item.id), class: kind }, item.name);
  draggable(link, { kind, id: item.id });
  const actions = menu(`Actions: ${item.name}`, [
    ['Rename', () => renameInPlace(link, item.name, (name) => rename(app, kind, item.id, name))],
    ['Move to…', () => void moveTo(app, kind, item)],
    ...(kind === 'document' ? [['Download .md', exportAddress.document(item.id)] as const] : []),
    ['Move to trash', () => void moveToTrash(app, kind, item), 'danger'],
  ]);
  return h(
    'tr',
    {},
    h('th', { scope: 'row' }, link, ...(note ? [h('span', { class: 'note' }, note)] : [])),
    h('td', {}, version),
    h('td', {}, actions),
  );
}

function folderActions(app: App, folder: Folder, heading: HTMLElement): HTMLElement {
  return menu(`Actions: ${folder.name}`, [
    [
      'Rename',
      () => renameInPlace(heading, folder.name, (name) => rename(app, 'folder', folder.id, name)),
    ],
    ['Move to…', () => void moveTo(app, 'folder', folder)],
    [
      'Move to trash',
      () => void moveToTrash(app, 'folder', folder, pathOf.folder(folder.parent_id)),
      'danger',
    ],
  ]);
}

type MenuItem = readonly [text: string, action: (() => void) | string, kind?: string];

/** A button that opens a list of actions. An action is a function or the address of a download. */
function menu(label: string, items: MenuItem[]): HTMLElement {
  const button = h('summary', { class: 'button', 'aria-label': label }, 'Actions');
  const element = h(
    'details',
    { class: 'menu' },
    button,
    h(
      'div',
      { class: 'menu-items' },
      ...items.map(([text, action, kind = '']) =>
        typeof action === 'string'
          ? h('a', { href: action, download: true, class: kind }, text)
          : h('button', { type: 'button', class: kind, onclick: action }, text),
      ),
    ),
  );
  const close = () => (element.open = false);
  element.addEventListener('click', (event) => {
    if ((event.target as Element).closest('.menu-items')) close();
  });
  element.addEventListener('focusout', (event) => {
    if (!element.contains(event.relatedTarget as Node | null)) close();
  });
  element.addEventListener('keydown', (event) => {
    if (event.key !== 'Escape' || !element.open) return;
    close();
    button.focus();
  });
  return element;
}

function importPanel(app: App, folder: Folder | undefined): HTMLElement {
  const files = h('input', {
    id: 'import-files',
    type: 'file',
    multiple: true,
    accept: '.md,.markdown,text/markdown',
  });
  const pasted = h('textarea', { id: 'import-text', rows: '4' });
  const result = h('p', { role: 'status' });
  const button = h('button', { type: 'submit', class: 'primary' }, 'Import');

  async function submit(event: Event): Promise<void> {
    event.preventDefault();
    const chosen = [...(files.files ?? [])];
    if (chosen.length === 0 && pasted.value.trim() === '') {
      result.textContent = 'Choose a file or paste text.';
      return;
    }
    button.disabled = true;
    const refused: string[] = [];
    let imported = 0;
    await app.attempt(async () => {
      for (const file of chosen) {
        const text = await readMarkdown(file).catch((error: unknown) => {
          refused.push(`“${file.name}” was not imported: ${(error as Error).message}.`);
        });
        if (text === undefined) continue;
        await api.createDocument(nameOfFile(file.name), folder?.id ?? null, text);
        imported++;
      }
      if (pasted.value.trim() !== '') {
        await api.createDocument(nameOfText(pasted.value), folder?.id ?? null, pasted.value);
        imported++;
      }
    });
    button.disabled = false;
    if (imported > 0) await app.refresh();
    const done = `${documentsText(imported)} imported.`;
    if (imported > 0 || refused.length > 0) app.notify([done, ...refused].join(' '));
  }

  return h(
    'form',
    { class: 'import', 'aria-label': 'Import', hidden: true, onsubmit: (e) => void submit(e) },
    h(
      'div',
      {},
      h('label', { for: 'import-files' }, 'Choose one or more .md files'),
      files,
      h(
        'p',
        { class: 'secondary' },
        `Each file becomes a document in “${folder?.name ?? 'Library'}”. ` +
          'The text is stored exactly as it is in the file.',
      ),
    ),
    h('div', {}, h('label', { for: 'import-text' }, 'Or paste Markdown text'), pasted),
    h('div', { class: 'buttons' }, result, button),
  );
}
