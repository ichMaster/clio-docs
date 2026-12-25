import { api, ApiFailure, type DocumentItem, exportAddress, type Folder, type Kind } from '../api';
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
import { menu } from '../library/menu';
import { renameInPlace } from '../library/rename';
import { contents, countDocuments, pathTo } from '../library/tree';
import { errorText } from '../texts';

/** Pasted text that could not be imported, for the panel on the page that is shown next. */
let unsent = '';

export function libraryPage(app: App, folderId: number | null): Page {
  const path = pathTo(app.tree, folderId);
  const folder = path.at(-1);
  if (folderId !== null && !folder) return missingPage('Folder');

  const { folders, documents } = contents(app.tree, folderId);
  const now = Date.now();
  const heading = h('h1', { tabindex: '-1' }, folder?.name ?? 'Library');
  const hasUnsent = unsent !== '';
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
      return row(app, 'folder', item, count === 0 ? 'empty' : documentsText(count));
    }),
    ...documents.map((item) => row(app, 'document', item, '', item, lastVersion(item, now))),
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
  if (location.hash === '#import' || hasUnsent) queueMicrotask(() => showImport(true));
  return { title: folder?.name ?? 'Library', element };
}

/** For an address that leads to nothing. */
export function missingPage(kind: 'Folder' | 'Document'): Page {
  const title = `${kind} not found`;
  const element = h(
    'div',
    { class: 'page' },
    h('h1', { tabindex: '-1' }, title),
    h('p', {}, 'It was deleted, or the address is wrong. Deleted items are in the trash.'),
    h('a', { href: '/' }, 'Open the library'),
  );
  return { title, element };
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
  const names = ['Name', 'Open comments', 'Proposals', 'Latest version', 'Actions'];
  const columns = names.map((name) => h('th', { scope: 'col' }, name));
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
  counts: Partial<Pick<DocumentItem, 'open_comments' | 'waiting_proposals'>> = {},
  version = '',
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
    h('td', { class: 'comments' }, String(counts.open_comments || '')),
    h('td', { class: 'waiting' }, String(counts.waiting_proposals || '')),
    h('td', { class: 'version-time' }, version),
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

function importPanel(app: App, folder: Folder | undefined): HTMLElement {
  const files = h('input', {
    id: 'import-files',
    type: 'file',
    multiple: true,
    accept: '.md,.markdown,text/markdown',
  });
  const pasted = h('textarea', { id: 'import-text', rows: '4' });
  [pasted.value, unsent] = [unsent, ''];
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
    app.notify('');
    const refused: string[] = [];
    const missing: string[] = [];
    let failure = '';
    let imported = 0;
    /** After a failure the rest is not sent: it would fail for the same reason. */
    const send = async (source: string, name: string, text: string) => {
      if (failure === '') {
        try {
          await api.createDocument(name, folder?.id ?? null, text);
          imported++;
          return;
        } catch (error) {
          if (!(error instanceof ApiFailure)) throw error;
          failure = error.code;
        }
      }
      missing.push(source);
    };
    for (const file of chosen) {
      const text = await readMarkdown(file).catch((error: unknown) => {
        refused.push(`“${file.name}” was not imported: ${(error as Error).message}.`);
      });
      if (text !== undefined) await send(`“${file.name}”`, nameOfFile(file.name), text);
    }
    if (pasted.value.trim() !== '') {
      await send('the pasted text', nameOfText(pasted.value), pasted.value);
    }
    button.disabled = false;
    if (failure !== '' && (imported > 0 || failure === 'not_signed_in')) unsent = pasted.value;
    if (failure === 'not_signed_in') return app.signedOut();
    if (imported > 0) await app.refresh();
    app.notify(
      [
        `${documentsText(imported)} imported.`,
        ...refused,
        ...(failure === '' ? [] : [`Not imported: ${missing.join(', ')}.`, errorText(failure)]),
      ].join(' '),
    );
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
