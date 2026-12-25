import { type AgentToken, api, ApiFailure } from '../api';
import type { App } from '../app';
import { formatDateTime } from '../dates';
import { h } from '../dom';
import { confirm } from '../library/dialogs';
import { errorText } from '../texts';

/** Settings: tokens for agents that connect from outside (UX.md UC-9). */
export function agentTokens(app: App): HTMLElement {
  const rows = h('tbody');
  const columns = ['Token name', 'Last used', 'Action'].map((name) =>
    h('th', { scope: 'col' }, name),
  );
  const table = h(
    'table',
    { 'aria-labelledby': 'agents', hidden: true },
    h('thead', {}, h('tr', {}, ...columns)),
    rows,
  );
  const name = h('input', {
    id: 'token-name',
    type: 'text',
    autocomplete: 'off',
    maxlength: '100',
    'aria-describedby': 'token-error',
  });
  const error = h('p', { id: 'token-error', role: 'alert', class: 'error' });
  const created = h('div', { class: 'created', role: 'status', hidden: true });

  async function attempt(action: () => Promise<void>): Promise<void> {
    error.textContent = '';
    try {
      await action();
    } catch (failure) {
      if (!(failure instanceof ApiFailure)) throw failure;
      if (failure.code === 'not_signed_in') app.signedOut();
      else error.textContent = errorText(failure.code);
    }
  }

  async function load(): Promise<void> {
    const now = Date.now();
    const tokens = await api.tokens();
    rows.replaceChildren(...tokens.map((token) => row(token, now)));
    table.hidden = tokens.length === 0;
  }

  async function create(): Promise<void> {
    const value = name.value.trim();
    if (value === '') {
      error.textContent = 'Enter a name, for example the name of the agent and the computer.';
      name.focus();
      return;
    }
    const { token } = await api.createToken(value);
    name.value = '';
    showToken(value, token);
    await load();
  }

  async function revoke({ id, name: revoked }: AgentToken): Promise<void> {
    const text =
      'The agent loses access immediately. Its earlier comments and proposals stay in the library.';
    if (!(await confirm(`Revoke “${revoked}”?`, text, 'Revoke'))) return;
    await attempt(async () => {
      try {
        await api.revokeToken(id);
      } catch (failure) {
        // It was already revoked on another device.
        if ((failure as ApiFailure).code !== 'not_found') throw failure;
      }
      created.hidden = true;
      created.replaceChildren();
      await load();
    });
  }

  function row(token: AgentToken, now: number): HTMLElement {
    const { last_used_at: used } = token;
    return h(
      'tr',
      {},
      h('th', { scope: 'row' }, token.name),
      h('td', {}, used ? formatDateTime(used, now) : 'Not used yet'),
      h(
        'td',
        {},
        h(
          'button',
          {
            type: 'button',
            class: 'danger',
            'aria-label': `Revoke: ${token.name}`,
            onclick: () => void revoke(token),
          },
          'Revoke',
        ),
      ),
    );
  }

  /** The server gives a token only once, so it is on the page until the user leaves it. */
  function showToken(of: string, token: string): void {
    const address = `${location.origin}/mcp`;
    const command =
      `claude mcp add --transport http clio-docs ${address} ` +
      `--header "Authorization: Bearer ${token}"`;
    created.replaceChildren(
      h('b', {}, `Token “${of}” was created. Copy it now: it will not be shown again.`),
      h(
        'dl',
        {},
        ...[
          ['Token', token] as const,
          ['MCP address', address] as const,
          ['For Claude Code', command] as const,
        ].flatMap(([label, value]) => [
          h('dt', {}, label),
          h('dd', {}, h('code', {}, value), copyButton(label, value)),
        ]),
      ),
    );
    created.hidden = false;
  }

  void attempt(load);
  return h(
    'section',
    { class: 'setting' },
    h(
      'div',
      { class: 'setting-title' },
      h('h2', { id: 'agents' }, 'External agents'),
      h(
        'p',
        { class: 'secondary' },
        'An agent with a token reads the whole library, comments and proposes edits. ' +
          'Only you accept them.',
      ),
    ),
    h(
      'div',
      { class: 'setting-body' },
      table,
      h(
        'form',
        {
          class: 'new-token',
          onsubmit: (event) => {
            event.preventDefault();
            void attempt(create);
          },
        },
        h('label', { for: 'token-name' }, 'Name of the new token'),
        name,
        h('button', { type: 'submit', class: 'primary' }, 'Create token'),
      ),
      error,
      created,
    ),
  );
}

function copyButton(label: string, value: string): HTMLElement {
  const button = h(
    'button',
    {
      type: 'button',
      'aria-label': `Copy: ${label}`,
      onclick: () => {
        void copy(value).then((isCopied) => {
          button.textContent = isCopied ? 'Copied' : 'Not copied';
        });
      },
    },
    'Copy',
  );
  return button;
}

/** At an address without HTTPS the browser has no `navigator.clipboard`. */
async function copy(text: string): Promise<boolean> {
  try {
    await navigator.clipboard.writeText(text);
    return true;
  } catch {
    const field = h('textarea', { class: 'copied', readonly: true });
    field.value = text;
    document.body.append(field);
    field.select();
    const isCopied = document.execCommand('copy');
    field.remove();
    return isCopied;
  }
}
