import { h } from '../dom';

export function libraryPage(): HTMLElement {
  return h(
    'div',
    { class: 'page' },
    h('h1', { tabindex: '-1' }, 'Library'),
    h('p', {}, 'There are no documents yet.'),
    h('p', { class: 'secondary' }, 'Writing and importing documents comes with version 0.2.'),
  );
}
