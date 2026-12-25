import '@fontsource-variable/golos-text/wght.css';
import './styles.css';

import { type Address, readAddress } from './address';
import { api, ApiFailure, type Tree } from './api';
import type { App, Page } from './app';
import { h } from './dom';
import { libraryPage } from './pages/library';
import { settingsPage } from './pages/settings';
import { signInPage } from './pages/signIn';
import { trashPage } from './pages/trash';
import { Shell } from './shell';
import { errorText } from './texts';

const root = h('div', { id: 'app' });
document.body.append(root);

let tree: Tree = { folders: [], documents: [] };
let page: Page | undefined;
/** Counts the pages that were asked for, so that a late answer cannot replace a newer page. */
let turn = 0;

const app: App = {
  get tree() {
    return tree;
  },
  go(path) {
    history.pushState(null, '', path);
    void open();
  },
  refresh: () => open({ isSamePage: true }),
  async attempt(action) {
    shell.notify('');
    try {
      await action();
      return true;
    } catch (failure) {
      if (!(failure instanceof ApiFailure)) throw failure;
      if (failure.code === 'not_signed_in') showSignIn();
      else shell.notify(errorText(failure.code));
      return false;
    }
  },
  notify: (text) => shell.notify(text),
  signedOut: showSignIn,
};
const shell = new Shell(app);

function show(title: string, content: HTMLElement): void {
  document.title = title === '' ? 'Clio Docs' : `${title} — Clio Docs`;
  if (root.firstChild !== content) root.replaceChildren(content);
}

function leavePage(): void {
  page?.leave?.();
  page = undefined;
}

function showSignIn(): void {
  turn++;
  leavePage();
  show(
    'Sign in',
    signInPage(() => void open()),
  );
  root.querySelector('input')?.focus();
}

function showNoAnswer(code: string): void {
  const again = h('button', { type: 'button', onclick: () => void open() }, 'Try again');
  show('', h('main', { class: 'page' }, h('p', { role: 'alert' }, errorText(code)), again));
}

/** Show the page of the current address, or the sign-in page when this device is signed out. */
async function open({ isSamePage = false } = {}): Promise<void> {
  const mine = ++turn;
  if (!isSamePage) leavePage();
  let next: Page;
  try {
    const answer = await api.tree();
    if (mine !== turn) return;
    tree = answer;
    next = await makePage(readAddress(location.pathname));
  } catch (failure) {
    if (!(failure instanceof ApiFailure)) throw failure;
    if (mine !== turn) return;
    if (failure.code === 'not_signed_in') showSignIn();
    else showNoAnswer(failure.code);
    return;
  }
  if (mine !== turn) {
    next.leave?.();
    return;
  }
  leavePage();
  page = next;
  shell.show(readAddress(location.pathname), location.pathname, next.element);
  show(next.title, shell.element);
  if (!isSamePage) root.querySelector<HTMLElement>('main h1')?.focus();
}

function makePage(address: Address): Page | Promise<Page> {
  switch (address.page) {
    case 'library':
      return libraryPage(app, address.folder);
    case 'trash':
      return trashPage(app);
    case 'settings':
      return settingsPage(app);
    case 'document':
    case 'history':
      return libraryPage(app, null);
  }
}

root.addEventListener('click', (event) => {
  const link = (event.target as Element).closest('a');
  const newTab = event.ctrlKey || event.metaKey || event.shiftKey || event.altKey;
  if (!link || link.origin !== location.origin || link.hasAttribute('download') || newTab) return;
  event.preventDefault();
  const isNew = link.pathname + link.hash !== location.pathname + location.hash;
  if (isNew) history.pushState(null, '', link.pathname + link.hash);
  void open();
});
window.addEventListener('popstate', () => void open());

void open();
