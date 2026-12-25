import { api, ApiFailure, type Device, exportAddress } from '../api';
import type { App, Page } from '../app';
import { formatDateTime } from '../dates';
import { h } from '../dom';
import { errorText } from '../texts';
import { tiroConnection } from './tiro';
import { agentTokens } from './tokens';

export async function settingsPage(app: App): Promise<Page> {
  // Read first: if it came later, the buttons below would move under the user's finger.
  const tiro = tiroConnection((await api.session()).tiro);
  const devices = h('tbody');
  const table = h(
    'table',
    { 'aria-labelledby': 'devices', hidden: true },
    h(
      'thead',
      {},
      h(
        'tr',
        {},
        h('th', { scope: 'col' }, 'Device'),
        h('th', { scope: 'col' }, 'Last active'),
        h('th', { scope: 'col' }, 'Action'),
      ),
    ),
    devices,
  );
  const done = h('p', { role: 'status', class: 'secondary' });
  const error = h('p', { role: 'alert', class: 'error' });

  /** Run a request and show its failure on the page. */
  async function attempt(action: () => Promise<void>): Promise<void> {
    done.textContent = '';
    error.textContent = '';
    try {
      await action();
    } catch (failure) {
      const { code } = failure as ApiFailure;
      if (code === 'not_signed_in') app.signedOut();
      else error.textContent = errorText(code);
    }
  }

  async function load(): Promise<void> {
    const now = Date.now();
    devices.replaceChildren(...(await api.devices()).map((device) => row(device, now)));
    table.hidden = false;
  }

  async function signOut(device: Device, button: HTMLButtonElement): Promise<void> {
    button.disabled = true;
    try {
      await api.signOutDevice(device.id);
    } catch (failure) {
      // The device is already signed out, for example from another one.
      if ((failure as ApiFailure).code !== 'not_found') throw failure;
    } finally {
      button.disabled = false;
    }
    if (device.current) {
      app.signedOut();
      return;
    }
    // The row stays in its place. If the list moved up, the second click of a double click would
    // sign out the next device.
    button.replaceWith('Signed out');
    done.textContent = `${device.device_name} is signed out.`;
  }

  async function signOutEverywhere(): Promise<void> {
    await api.signOutEverywhere();
    app.signedOut();
  }

  function row(device: Device, now: number): HTMLElement {
    const lastUse = device.current ? 'This device' : formatDateTime(device.last_used_at, now);
    const button = h(
      'button',
      { type: 'button', 'aria-label': `Sign out: ${device.device_name}, ${lastUse}` },
      'Sign out',
    );
    button.addEventListener('click', () => void attempt(() => signOut(device, button)));
    return h(
      'tr',
      {},
      h('th', { scope: 'row' }, device.device_name),
      h('td', {}, lastUse),
      h('td', {}, button),
    );
  }

  void attempt(load);
  const element = h(
    'div',
    { class: 'page' },
    h('h1', { tabindex: '-1' }, 'Settings'),
    tiro.element,
    agentTokens(app),
    h(
      'section',
      { class: 'setting' },
      h(
        'div',
        { class: 'setting-title' },
        h('h2', { id: 'devices' }, 'Devices'),
        h('p', { class: 'secondary' }, 'Lost your phone? Sign it out here.'),
      ),
      h(
        'div',
        { class: 'setting-body' },
        table,
        done,
        error,
        h(
          'button',
          {
            type: 'button',
            class: 'danger',
            onclick: () => void attempt(signOutEverywhere),
          },
          'Sign out on all devices',
        ),
      ),
    ),
    h(
      'section',
      { class: 'setting' },
      h(
        'div',
        { class: 'setting-title' },
        h('h2', {}, 'Export'),
        h(
          'p',
          { class: 'secondary' },
          'The whole library in one ZIP archive: .md files in the same folders.',
        ),
      ),
      h(
        'div',
        { class: 'setting-body' },
        h(
          'a',
          { href: exportAddress.library, download: true, class: 'button' },
          'Download the library',
        ),
      ),
    ),
  );
  return { title: 'Settings', element, changed: tiro.changed };
}
