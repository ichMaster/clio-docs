import { h } from './dom';

export const PAGES = [
  { path: '/', name: 'Library' },
  { path: '/settings', name: 'Settings' },
] as const;

/** The navigation around a page: a sidebar on a computer, a bar at the bottom on a phone. */
export function shell(path: string, page: HTMLElement): HTMLElement {
  const links = PAGES.map(({ path: address, name }) =>
    h('a', { href: address, ...(address === path ? { 'aria-current': 'page' } : {}) }, name),
  );
  return h(
    'div',
    { class: 'shell' },
    h(
      'nav',
      { 'aria-label': 'Main navigation' },
      h('span', { class: 'product' }, 'Clio Docs'),
      ...links,
    ),
    h('main', {}, page),
  );
}
