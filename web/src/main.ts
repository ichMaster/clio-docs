import '@fontsource-variable/golos-text/wght.css';
import '@milkdown/kit/prose/view/style/prosemirror.css';
import './styles.css';

import { type Address, readAddress } from './address';
import { api, ApiFailure, type Tree } from './api';
import type { App, Page } from './app';
import { h } from './dom';
import { Savers } from './editor/saver';
import { type Change, LiveUpdates } from './events';
import { isDragging } from './library/drag';
import { oneAtATime } from './oneAtATime';
import { documentPage } from './pages/document';
import { historyPage } from './pages/history';
import { libraryPage, missingPage } from './pages/library';
import { proposalPage } from './pages/proposal';
import { proposalsPage } from './pages/proposals';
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

const savers = new Savers(api, () => showUnsaved());

const app: App = {
  get tree() {
    return tree;
  },
  savers,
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
const live = new LiveUpdates(changed, isSignedIn);

function show(title: string, content: HTMLElement): void {
  document.title = title === '' ? 'Clio Docs' : `${title} — Clio Docs`;
  if (root.firstChild !== content) root.replaceChildren(content);
}

function leavePage(): void {
  const left = page;
  page = undefined;
  left?.leave?.();
}

/** Text that waits for a connection or a decision while its document is not open. */
function showUnsaved(): void {
  const waiting = savers.all.filter(({ state, watch }) => {
    return !watch && (state.kind === 'failed' || state.kind === 'conflict');
  });
  shell.showUnsaved(waiting);
}

function showSignIn(): void {
  turn++;
  live.stop();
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

function showMissing(): void {
  const missing = missingPage('Document');
  shell.show(readAddress(location.pathname), location.pathname, missing.element);
  show(missing.title, shell.element);
}

/** Show the page of the current address, or the sign-in page when this device is signed out. */
async function open({ isSamePage = false } = {}): Promise<void> {
  const mine = ++turn;
  const kept = isSamePage && page?.refresh ? page : undefined;
  if (!isSamePage) leavePage();
  let next: Page;
  try {
    const answer = await api.tree();
    if (mine !== turn) return;
    tree = answer;
    live.start();
    kept?.refresh?.();
    next = kept ?? (await makePage(readAddress(location.pathname)));
  } catch (failure) {
    if (!(failure instanceof ApiFailure)) throw failure;
    if (mine !== turn) return;
    if (failure.code === 'not_signed_in') showSignIn();
    else if (failure.code === 'not_found') showMissing();
    else showNoAnswer(failure.code);
    return;
  }
  if (mine !== turn) {
    next.leave?.();
    return;
  }
  if (next !== page) leavePage();
  page = next;
  shell.show(readAddress(location.pathname), location.pathname, next.element);
  show(next.title, shell.element);
  if (isSamePage) return;
  if (page.focus) page.focus();
  else root.querySelector<HTMLElement>('main h1')?.focus();
}

/** After the server refused the event stream: whether this device is still signed in. */
async function isSignedIn(): Promise<boolean> {
  try {
    await api.tree();
  } catch (failure) {
    if (!(failure instanceof ApiFailure)) throw failure;
    if (failure.code === 'not_signed_in') {
      showSignIn();
      return false;
    }
  }
  return true;
}

function changed(change: Change): void {
  page?.changed?.(change);
  // A document is saved every few seconds while the user types. Only the library shows the time.
  const isShown = readAddress(location.pathname).page === 'library';
  if (change.name !== 'document.changed' || isShown) void follow();
}

let later: ReturnType<typeof setTimeout> | undefined;

/** Show the library as it is now, without disturbing what the user is doing. */
const follow = oneAtATime(async () => {
  const mine = turn;
  let answer: Tree;
  try {
    answer = await api.tree();
  } catch (failure) {
    if (!(failure instanceof ApiFailure)) throw failure;
    return; // the connection is lost, and the next one begins with `ready`
  }
  if (mine !== turn || JSON.stringify(answer) === JSON.stringify(tree)) return;
  const address = readAddress(location.pathname);
  const isLibrary = address.page === 'library';
  if (isDragging() || (isLibrary && isBusy())) {
    clearTimeout(later);
    later = setTimeout(() => void follow(), 1_000);
    return;
  }
  tree = answer;
  if (!page) return;
  if (isLibrary) page = libraryPage(app, address.folder);
  else page.refresh?.();
  shell.update(address, location.pathname, page.element);
  show(page.title, shell.element);
});

/** Whether the user is typing or choosing something on the library page. */
function isBusy(): boolean {
  const open =
    'main :is(input, textarea, select):focus, .menu[open], .import:not([hidden]), dialog';
  return document.querySelector(open) !== null;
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
      return documentPage(app, address.document);
    case 'history':
      return historyPage(app, address.document);
    case 'proposals':
      return proposalsPage(app);
    case 'proposal':
      return proposalPage(app, address.proposal);
  }
}

root.addEventListener('click', (event) => {
  const link = (event.target as Element).closest('a');
  if (event.defaultPrevented || link?.target === '_blank') return;
  const newTab = event.ctrlKey || event.metaKey || event.shiftKey || event.altKey;
  if (!link || link.origin !== location.origin || link.hasAttribute('download') || newTab) return;
  event.preventDefault();
  const isNew = link.pathname + link.hash !== location.pathname + location.hash;
  if (isNew) history.pushState(null, '', link.pathname + link.hash);
  void open();
});
window.addEventListener('popstate', () => void open());

window.addEventListener('online', () => {
  for (const saver of savers.all) saver.reconnected();
});
document.addEventListener('visibilitychange', () => {
  if (document.visibilityState === 'visible') return;
  // A phone can end the page at any time after this.
  for (const saver of savers.all) if (saver.state.kind === 'saving') void saver.save();
});
window.addEventListener('pagehide', () => savers.all.forEach((saver) => saver.closing()));
window.addEventListener('beforeunload', (event) => {
  if (savers.all.some((saver) => saver.isAtRisk)) event.preventDefault();
});

void open();
