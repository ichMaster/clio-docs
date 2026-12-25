import type { Kind, Tree } from '../api';
import { h } from '../dom';
import { placesFor } from './tree';

/** Show a question over the page and wait for the answer. Escape and "Cancel" give `undefined`. */
function ask<Answer>(
  title: string,
  action: { text: string; kind: 'primary' | 'danger' },
  fields: HTMLElement[],
  answer: () => Answer | undefined,
): Promise<Answer | undefined> {
  return new Promise((resolve) => {
    let result: Answer | undefined;
    const heading = h('h2', { id: 'dialog-title' }, title);
    const form = h(
      'form',
      {
        novalidate: true,
        onsubmit: (event) => {
          event.preventDefault();
          result = answer();
          if (result !== undefined) dialog.close();
        },
      },
      heading,
      ...fields,
      h(
        'div',
        { class: 'buttons' },
        h('button', { type: 'button', onclick: () => dialog.close() }, 'Cancel'),
        h('button', { type: 'submit', class: action.kind }, action.text),
      ),
    );
    const dialog = h('dialog', { 'aria-labelledby': 'dialog-title' }, form);
    dialog.addEventListener('close', () => {
      dialog.remove();
      resolve(result);
    });
    document.body.append(dialog);
    dialog.showModal();
  });
}

export function askName(title: string, action: string): Promise<string | undefined> {
  const name = h('input', {
    id: 'dialog-name',
    type: 'text',
    autocomplete: 'off',
    maxlength: '200',
    'aria-describedby': 'dialog-error',
  });
  const error = h('p', { id: 'dialog-error', role: 'alert', class: 'error' });
  const field = h(
    'div',
    { class: 'field' },
    h('label', { for: 'dialog-name' }, 'Name'),
    name,
    error,
  );
  return ask(title, { text: action, kind: 'primary' }, [field], () => {
    const value = name.value.trim();
    if (value !== '') return value;
    error.textContent = 'Enter a name.';
    name.focus();
    return undefined;
  });
}

/** Ask for a folder. The answer is wrapped, because `null` means the top level. */
export function askPlace(
  tree: Tree,
  kind: Kind,
  item: { id: number; name: string },
  current: number | null,
): Promise<{ folder: number | null } | undefined> {
  const places = placesFor(tree, kind, item.id);
  const select = h(
    'select',
    { id: 'dialog-place' },
    ...places.map(({ id, name, depth }) =>
      h(
        'option',
        { value: String(id ?? ''), selected: id === current },
        '\u2003'.repeat(depth) + name,
      ),
    ),
  );
  const field = h('div', { class: 'field' }, h('label', { for: 'dialog-place' }, 'Folder'), select);
  return ask(`Move “${item.name}”`, { text: 'Move', kind: 'primary' }, [field], () => ({
    folder: select.value === '' ? null : Number(select.value),
  }));
}

export async function confirm(title: string, text: string, action: string): Promise<boolean> {
  const answer = await ask(title, { text: action, kind: 'danger' }, [h('p', {}, text)], () => true);
  return answer === true;
}
