import { api, ApiFailure, type DocumentText, exportAddress } from '../api';
import { pathOf } from '../address';
import type { App, Page } from '../app';
import { diffView } from '../diff/view';
import { h } from '../dom';
import { afterLastRequest } from '../editor/lastRequest';
import { type OpenEditor, openEditor } from '../editor/open';
import type { Saver } from '../editor/saver';
import { moveTo, moveToTrash, rename } from '../library/actions';
import { menu } from '../library/menu';
import { renameInPlace } from '../library/rename';
import { saveText } from '../texts';

export async function documentPage(app: App, id: number): Promise<Page> {
  await app.savers.settled(id);
  const document = await afterLastRequest(id, () => api.document(id));
  const saver = app.savers.open(document);
  const page = new DocumentPage(app, document, saver);
  await page.open();
  return page;
}

class DocumentPage implements Page {
  readonly element: HTMLElement;
  private readonly heading = h('h1', { tabindex: '-1' });
  private readonly folder = h('a', { href: '/', class: 'folder' });
  private readonly status = h('span', { role: 'status', class: 'secondary' });
  private readonly content = h('div', { class: 'content' });
  private editor: OpenEditor | undefined;
  private isChecking = false;

  constructor(
    private readonly app: App,
    private readonly document: DocumentText,
    private readonly saver: Saver,
  ) {
    const { id } = document;
    const actions = menu(`Actions: ${this.title}`, [
      [
        'Rename',
        () => renameInPlace(this.heading, this.title, (name) => rename(app, 'document', id, name)),
      ],
      ['Move to…', () => void moveTo(app, 'document', { id, name: this.title })],
      ['Move to trash', () => void this.moveToTrash(), 'danger'],
    ]);
    this.element = h(
      'article',
      { class: 'document' },
      h(
        'header',
        {},
        this.folder,
        this.heading,
        this.status,
        h('a', { href: pathOf.history(id), class: 'button' }, 'History'),
        h('button', { type: 'button', onclick: () => void this.download() }, 'Download .md'),
        actions,
      ),
      this.content,
    );
    this.refresh();
    window.addEventListener('keydown', this.onKey);
    window.addEventListener('focus', this.onFocus);
  }

  get title(): string {
    return this.item?.name ?? this.document.name;
  }

  private get item() {
    return this.app.tree.documents.find(({ id }) => id === this.document.id);
  }

  async open(): Promise<void> {
    this.saver.watch = () => this.show();
    if (this.saver.state.kind !== 'conflict') this.use(await this.edit(this.saver.text()));
    this.show();
  }

  /** The name or the folder was changed. */
  refresh(): void {
    this.heading.textContent = this.title;
    const { folder_id } = this.item ?? this.document;
    const folder = this.app.tree.folders.find(({ id }) => id === folder_id);
    this.folder.textContent = folder?.name ?? 'Library';
    this.folder.setAttribute('href', pathOf.folder(folder?.id ?? null));
  }

  focus(): void {
    // Nothing to read in a new document, so the cursor is put into the text.
    if (this.editor && this.document.text === '') this.editor.focus();
    else this.heading.focus();
  }

  leave(): void {
    window.removeEventListener('keydown', this.onKey);
    window.removeEventListener('focus', this.onFocus);
    this.saver.watch = undefined;
    this.saver.leave();
    this.editor?.close();
  }

  private edit(text: string): Promise<OpenEditor> {
    return openEditor(text, () => this.saver.edited());
  }

  private use(editor: OpenEditor): void {
    this.editor?.close();
    this.editor = editor;
    this.saver.open(() => editor.text());
    this.content.replaceChildren(editor.element);
  }

  private show(): void {
    const { state } = this.saver;
    this.status.textContent = saveText(state);
    this.status.classList.toggle('error', state.kind === 'failed' || state.kind === 'conflict');
    if (state.kind === 'failed' && state.code === 'not_signed_in') this.app.signedOut();
    if (state.kind === 'conflict' && !this.content.querySelector('.conflict')) {
      this.showConflict(state.mine, state.other);
    }
  }

  private showConflict(mine: string, other: DocumentText): void {
    this.content.replaceChildren(this.conflict(mine, other));
    this.content.querySelector('h2')?.focus();
  }

  /** Both texts, and the choice between them. Until then the document cannot be edited here. */
  private conflict(mine: string, other: DocumentText): HTMLElement {
    const choose = async (action: () => Promise<void> | void) => {
      await this.app.attempt(async () => {
        await action();
        const { state } = this.saver;
        if (state.kind !== 'conflict') return this.use(await this.edit(this.saver.text()));
        this.showConflict(state.mine, state.other);
      });
    };
    return h(
      'section',
      { class: 'conflict', 'aria-labelledby': 'conflict-title' },
      h(
        'h2',
        { id: 'conflict-title', tabindex: '-1' },
        'This document was changed on another device',
      ),
      h(
        'p',
        {},
        'Your last changes are not saved. Choose the text to keep. If you keep yours, the other ' +
          'one stays in the history. If you keep the other one, your last changes are discarded.',
      ),
      h(
        'div',
        { class: 'buttons' },
        h(
          'button',
          { type: 'button', onclick: () => void choose(() => this.saver.keepOther()) },
          'Keep the other text',
        ),
        h(
          'button',
          {
            type: 'button',
            class: 'primary',
            onclick: () => void choose(() => this.saver.keepMine()),
          },
          'Keep my text',
        ),
      ),
      diffView(other.text, mine, { before: 'the other text', after: 'your text' }),
    );
  }

  /** The text can be changed on another device while this window is in the background. */
  private async check(): Promise<void> {
    if (this.isChecking || this.saver.isPending) return;
    this.isChecking = true;
    try {
      const document = await api.document(this.document.id);
      // The text can have been typed and saved here since the server was asked.
      const isNewer = () => !this.saver.isPending && document.draft_revision > this.saver.revision;
      if (!isNewer()) return;
      const editor = await this.edit(document.text);
      if (!isNewer() || !this.element.isConnected) return editor.close();
      this.saver.replace(document);
      this.use(editor);
    } catch (failure) {
      // The next request will say what is wrong.
      if (!(failure instanceof ApiFailure)) throw failure;
    } finally {
      this.isChecking = false;
    }
  }

  private async download(): Promise<void> {
    // The server exports the draft, so the last words have to be there first.
    if (!(await this.saver.save())) return;
    h('a', { href: exportAddress.document(this.document.id), download: true }).click();
  }

  private async moveToTrash(): Promise<void> {
    const item = { id: this.document.id, name: this.title };
    await this.saver.save('left');
    await moveToTrash(this.app, 'document', item, pathOf.folder(this.item?.folder_id ?? null));
  }

  private readonly onFocus = () => void this.check();

  private readonly onKey = (event: KeyboardEvent) => {
    // By its place on the keyboard: with a Ukrainian layout the key gives another letter.
    const isSave = event.code === 'KeyS' && (event.metaKey || event.ctrlKey);
    if (!isSave || event.altKey || event.shiftKey) return;
    event.preventDefault();
    void this.saver.save('saved');
  };
}
