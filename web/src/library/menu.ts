import { h } from '../dom';

document.addEventListener('pointerdown', (event) => {
  for (const element of document.querySelectorAll<HTMLDetailsElement>('.menu[open]')) {
    if (!element.contains(event.target as Node)) element.open = false;
  }
});

const MARGIN = 8; // pixels between the list and the edge of the screen

type MenuItem = readonly [text: string, action: (() => void) | string, kind?: string];

/** A button that opens a list of actions. An action is a function or the address of a download. */
export function menu(label: string, items: (MenuItem | HTMLElement)[]): HTMLElement {
  const button = h('summary', { class: 'button', 'aria-label': label }, 'Actions');
  const list = h(
    'div',
    { class: 'menu-items' },
    ...items.map((item) => {
      if (item instanceof HTMLElement) return item;
      const [text, action, kind = ''] = item;
      return typeof action === 'string'
        ? h('a', { href: action, download: true, class: kind }, text)
        : h('button', { type: 'button', class: kind, onclick: action }, text);
    }),
  );
  const element = h('details', { class: 'menu' }, button, list);
  element.addEventListener('toggle', () => {
    // The list ends where the button ends. A button at the left of a phone has no room for that.
    list.style.right = '';
    const { left } = list.getBoundingClientRect();
    if (left < MARGIN) list.style.right = `${left - MARGIN}px`;
  });
  const close = () => (element.open = false);
  element.addEventListener('click', (event) => {
    if ((event.target as Element).closest('.menu-items')) close();
  });
  element.addEventListener('focusout', (event) => {
    // Safari does not focus a button that is pressed: then nothing gets the focus.
    const next = event.relatedTarget as Node | null;
    if (next && !element.contains(next)) close();
  });
  element.addEventListener('keydown', (event) => {
    if (event.key !== 'Escape' || !element.open) return;
    close();
    button.focus();
  });
  return element;
}
