import { h } from '../dom';

type MenuItem = readonly [text: string, action: (() => void) | string, kind?: string];

/** A button that opens a list of actions. An action is a function or the address of a download. */
export function menu(label: string, items: MenuItem[]): HTMLElement {
  const button = h('summary', { class: 'button', 'aria-label': label }, 'Actions');
  const element = h(
    'details',
    { class: 'menu' },
    button,
    h(
      'div',
      { class: 'menu-items' },
      ...items.map(([text, action, kind = '']) =>
        typeof action === 'string'
          ? h('a', { href: action, download: true, class: kind }, text)
          : h('button', { type: 'button', class: kind, onclick: action }, text),
      ),
    ),
  );
  const close = () => (element.open = false);
  element.addEventListener('click', (event) => {
    if ((event.target as Element).closest('.menu-items')) close();
  });
  element.addEventListener('focusout', (event) => {
    if (!element.contains(event.relatedTarget as Node | null)) close();
  });
  element.addEventListener('keydown', (event) => {
    if (event.key !== 'Escape' || !element.open) return;
    close();
    button.focus();
  });
  return element;
}
