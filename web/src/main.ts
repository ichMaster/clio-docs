import '@fontsource-variable/golos-text/wght.css';
import './styles.css';

import { api, ApiFailure } from './api';
import { h } from './dom';
import { libraryPage } from './pages/library';
import { settingsPage } from './pages/settings';
import { signInPage } from './pages/signIn';
import { PAGES, shell } from './shell';
import { errorText } from './texts';

const root = h('div', { id: 'app' });
document.body.append(root);

function show(title: string, content: HTMLElement): void {
  document.title = title === '' ? 'Clio Docs' : `${title} — Clio Docs`;
  root.replaceChildren(content);
}

function showSignIn(): void {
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
async function open(): Promise<void> {
  const address = location.pathname;
  try {
    await api.checkSession();
  } catch (failure) {
    const { code } = failure as ApiFailure;
    if (code === 'not_signed_in') showSignIn();
    else showNoAnswer(code);
    return;
  }
  if (address !== location.pathname) return; // the user went on while the answer was on its way
  const { path, name } = PAGES.find((page) => page.path === address) ?? PAGES[0];
  show(name, shell(path, path === '/settings' ? settingsPage(showSignIn) : libraryPage()));
  root.querySelector('h1')?.focus();
}

root.addEventListener('click', (event) => {
  const link = (event.target as Element).closest('a');
  const newTab = event.ctrlKey || event.metaKey || event.shiftKey || event.altKey;
  if (!link || link.origin !== location.origin || newTab) return;
  event.preventDefault();
  if (link.pathname !== location.pathname) history.pushState(null, '', link.pathname);
  void open();
});
window.addEventListener('popstate', () => void open());

void open();
