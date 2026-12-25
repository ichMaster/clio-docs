import type { Tree } from './api';
import type { App } from './app';
import { type Address, pathOf } from './address';
import { h, keepFocus } from './dom';
import type { Saver } from './editor/saver';
import { move, newDocument } from './library/actions';
import { draggable, dropTarget } from './library/drag';
import { contents } from './library/tree';

/** The folder that new documents go to: the open one, or the one of the open document. */
export function currentFolder(tree: Tree, address: Address): number | null {
  if (address.page === 'library') return address.folder;
  if (!('document' in address)) return null;
  return tree.documents.find(({ id }) => id === address.document)?.folder_id ?? null;
}

/**
 * The navigation: the library on the left on a computer, a bar at the bottom on a phone. It stays
 * while the pages change, so its place does not jump.
 */
export class Shell {
  readonly element: HTMLElement;
  private readonly navigation = h('nav', { 'aria-label': 'Main navigation' });
  private readonly notice = h('p', { role: 'alert', class: 'notice' });
  private readonly unsaved = h('p', { role: 'status', class: 'notice' });
  private readonly main = h('main');

  constructor(private readonly app: App) {
    this.element = h('div', { class: 'shell' }, this.navigation, this.main);
  }

  show(address: Address, path: string, page: HTMLElement): void {
    this.notify('');
    this.update(address, path, page);
  }

  /** The same without taking a message away. */
  update(address: Address, path: string, page: HTMLElement): void {
    keepFocus(this.element, () => this.replace(address, path, page));
  }

  private replace(address: Address, path: string, page: HTMLElement): void {
    this.showNavigation(address, path);
    // A page that stays keeps its cursor and its place on the screen.
    if (page.parentElement !== this.main) {
      this.main.replaceChildren(this.notice, this.unsaved, page);
    }
  }

  notify(text: string): void {
    this.notice.textContent = text;
  }

  /** Name the documents with text that the server does not have yet. */
  showUnsaved(savers: Saver[]): void {
    const links = savers.map(({ id, name }) => h('a', { href: pathOf.document(id) }, name));
    const list = links.flatMap((link, i) => (i === 0 ? [link] : [', ', link]));
    this.unsaved.replaceChildren(...(links.length > 0 ? ['Not saved yet: ', ...list] : []));
  }

  private showNavigation(address: Address, path: string): void {
    const { app } = this;
    const folder = currentFolder(app.tree, address);
    const link = (
      href: string,
      name: string,
      attributes: Record<string, string> = {},
      ...note: HTMLElement[]
    ) => {
      const element = h('a', { href, ...attributes }, name, ...note);
      if (href === path) element.setAttribute('aria-current', 'page');
      return element;
    };

    const level = (parent: number | null): HTMLElement => {
      const { folders, documents } = contents(app.tree, parent);
      const list = h('ul');
      for (const { id, name } of folders) {
        const item = link(pathOf.folder(id), name, { class: 'folder' });
        draggable(item, { kind: 'folder', id });
        dropTarget(item, (dragged) => void move(app, dragged.kind, dragged.id, id));
        list.append(h('li', {}, item, level(id)));
      }
      for (const { id, name, open_comments } of documents) {
        const item = link(pathOf.document(id), name, {}, ...count(open_comments, 'open comments'));
        if (path === pathOf.history(id)) item.setAttribute('aria-current', 'true');
        draggable(item, { kind: 'document', id });
        list.append(h('li', {}, item));
      }
      return list;
    };

    const waiting = app.tree.documents.reduce((sum, item) => sum + item.waiting_proposals, 0);
    const library = link('/', 'Library');
    dropTarget(library, (dragged) => void move(app, dragged.kind, dragged.id, null));
    this.navigation.replaceChildren(
      h('span', { class: 'product' }, 'Clio Docs'),
      h(
        'div',
        { class: 'new' },
        h(
          'button',
          { type: 'button', class: 'primary', onclick: () => void newDocument(app, folder) },
          'New',
        ),
        h('a', { href: `${pathOf.folder(folder)}#import`, class: 'button' }, 'Import'),
      ),
      library,
      link('/proposals', 'Proposals', {}, ...count(waiting, 'waiting')),
      h('div', { class: 'tree' }, level(null)),
      h('div', { class: 'bottom' }, link('/trash', 'Trash'), link('/settings', 'Settings')),
    );
  }
}

/** A number after a name. The word is for a phone and for screen readers. */
function count(number: number, word: string): HTMLElement[] {
  if (number === 0) return [];
  return [h('span', { class: 'count' }, String(number), h('span', {}, ` ${word}`))];
}
