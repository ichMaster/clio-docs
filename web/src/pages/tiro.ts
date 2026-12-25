import { api, ApiFailure, type Connection } from '../api';
import type { Change } from '../events';
import { h } from '../dom';

/** Settings: whether Claude answers Tiro, and how to authorize it again (UX.md UC-11). */
export function tiroConnection(state: Connection): {
  element: HTMLElement;
  changed: (change: Change) => void;
} {
  const body = h('div', { class: 'setting-body' });

  /** After a lost connection: what changed in the meantime is not known. */
  async function load(): Promise<void> {
    try {
      show((await api.session()).tiro);
    } catch (failure) {
      if (!(failure instanceof ApiFailure)) throw failure; // `ready` comes again
    }
  }

  function show(state: Connection): void {
    if (state === body.dataset.state) return;
    body.dataset.state = state;
    body.replaceChildren(...about(state));
  }

  show(state);
  return {
    element: h(
      'section',
      { class: 'setting' },
      h(
        'div',
        { class: 'setting-title' },
        h('h2', {}, 'Tiro'),
        h('p', { class: 'secondary' }, 'The built-in agent that answers your comments.'),
      ),
      body,
    ),
    changed(change) {
      if (change.name === 'agent.status') show(change.state);
      else if (change.name === 'ready') void load();
    },
  };
}

function about(state: Connection): HTMLElement[] {
  const code = (text: string) => h('code', {}, text);
  switch (state) {
    case 'connected':
      return [
        h('p', { class: 'state' }, 'Connected to your Claude subscription'),
        h(
          'p',
          { class: 'secondary' },
          'The authorization is valid for one year. When it ends, the steps to renew it appear here.',
        ),
      ];
    case 'usage_limit':
      return [
        h('p', { class: 'state' }, 'The usage limit of your Claude subscription is reached'),
        h(
          'p',
          { class: 'secondary' },
          'When you can use Claude again, press “Try again” on the comments that Tiro could not ' +
            'answer. Everything else works as usual.',
        ),
      ];
    case 'not_connected':
      return [
        h('p', { class: 'state' }, 'Not connected to Claude'),
        h(
          'ol',
          { class: 'steps' },
          h(
            'li',
            {},
            'On a computer with Claude Code and a browser, run ',
            code('claude setup-token'),
            ' and approve the request.',
          ),
          h(
            'li',
            {},
            'On the server, put the printed token into ',
            code('clio.env'),
            ' as ',
            code('CLAUDE_CODE_OAUTH_TOKEN=…'),
            '.',
          ),
          h(
            'li',
            {},
            'In the folder of this file, restart Clio Docs with ',
            code('docker compose up --detach'),
            '.',
          ),
          h('li', {}, 'Press “Try again” on the comments that Tiro could not answer.'),
        ),
        h('p', { class: 'secondary' }, 'Everything else works as usual in the meantime.'),
      ];
  }
}
