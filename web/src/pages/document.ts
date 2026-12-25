import { api, ApiFailure, type DocumentText, exportAddress } from '../api';
import { pathOf } from '../address';
import type { App, Page } from '../app';
import { Comments } from '../comments/beside';
import { diffView } from '../diff/view';
import { h } from '../dom';
import { afterLastRequest } from '../editor/lastRequest';
import { type OpenEditor, openEditor } from '../editor/open';
import type { Saver } from '../editor/saver';
import type { Change } from '../events';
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
  private readonly comments: Comments;
  private editor: OpenEditor | undefined;
  private checking: Promise<void> | undefined;
  /** The newest revision that the server has told about. */
  private newest = 0;

  constructor(
    private readonly app: App,
    private readonly document: DocumentText,
    private readonly saver: Saver,
  ) {
    const { id } = document;
    this.comments = new Comments(
      app,
      id,
      saver,
      () => this.check(),
      (accepted) => this.take(accepted),
    );
    const closed = h(
      'button',
      {
        type: 'button',
        onclick: () => {
          const isShown = !this.comments.isClosedShown;
          closed.textContent = isShown ? 'Hide closed comments' : 'Show closed comments';
          this.comments.showClosed(isShown);
        },
      },
      'Show closed comments',
    );
    const actions = menu(`Actions: ${this.title}`, [
      [
        'Rename',
        () => renameInPlace(this.heading, this.title, (name) => rename(app, 'document', id, name)),
      ],
      ['Move to…', () => void moveTo(app, 'document', { id, name: this.title })],
      closed,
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
      this.comments.form,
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
    void this.comments.load();
    const [, proposal] = /^#proposal-(\d+)$/.exec(location.hash) ?? [];
    if (proposal) void this.app.attempt(() => this.comments.review(Number(proposal)));
  }

  changed(change: Change): void {
    if (change.name === 'ready') void this.check();
    else if (!('document_id' in change) || change.document_id !== this.document.id) return;
    if (change.name === 'document.changed') {
      this.newest = Math.max(this.newest, change.draft_revision);
      this.follow();
    }
    void this.comments.load();
  }

  /** Read the text when another device or an acceptance has changed it. */
  private follow(): void {
    if (this.newest > this.saver.revision) void this.check();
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
    this.comments.leave();
    this.editor?.close();
    this.editor = undefined;
  }

  private edit(text: string): Promise<OpenEditor> {
    return openEditor(text, () => {
      this.saver.edited();
      this.comments.edited();
    });
  }

  private use(editor: OpenEditor): void {
    this.editor?.close();
    this.editor = editor;
    this.saver.open(() => editor.text());
    this.comments.attach(editor);
    this.content.replaceChildren(this.comments.element);
  }

  /** Show a newer text of the server in the open editor. */
  private take(document: DocumentText): void {
    const { editor } = this;
    if (!editor) return;
    this.saver.replace(document);
    editor.replace(document.text);
    this.saver.open(() => editor.text());
    this.comments.replaced();
    void this.comments.load();
  }

  private show(): void {
    const { state } = this.saver;
    this.status.textContent = saveText(state);
    this.status.classList.toggle('error', state.kind === 'failed' || state.kind === 'conflict');
    if (state.kind === 'failed' && state.code === 'not_signed_in') this.app.signedOut();
    if (state.kind === 'saved') {
      this.comments.saved();
      setTimeout(() => this.follow()); // the request is over then
    }
    if (state.kind === 'conflict' && !this.content.querySelector('.conflict')) {
      this.showConflict(state.mine, state.other);
    }
  }

  private showConflict(mine: string, other: DocumentText): void {
    this.comments.detach();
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

  /** Show the text of the server if it was changed on another device. */
  private check(): Promise<void> {
    return (this.checking ??= this.readAgain().finally(() => (this.checking = undefined)));
  }

  private async readAgain(): Promise<void> {
    try {
      do {
        if (this.saver.isPending) return;
        const document = await api.document(this.document.id);
        // The text can have been typed and saved here since the server was asked.
        if (this.saver.isPending || document.draft_revision <= this.saver.revision) return;
        if (!this.element.isConnected) return;
        this.take(document);
      } while (this.newest > this.saver.revision);
    } catch (failure) {
      // The next request will say what is wrong.
      if (!(failure instanceof ApiFailure)) throw failure;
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

  /** The connection for events can be lost without a sign. */
  private readonly onFocus = () => void this.check();

  private readonly onKey = (event: KeyboardEvent) => {
    // By its place on the keyboard: with a Ukrainian layout the key gives another letter.
    const isSave = event.code === 'KeyS' && (event.metaKey || event.ctrlKey);
    if (!isSave || event.altKey || event.shiftKey) return;
    event.preventDefault();
    void this.saver.save('saved');
  };
}
