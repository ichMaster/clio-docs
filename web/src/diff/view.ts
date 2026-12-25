import { h } from '../dom';
import { type Change, compare } from './compare';

const CONTEXT = 1; // unchanged blocks shown on each side of a change

interface Names {
  before: string;
  after: string;
}

export type Show = (change: Change) => HTMLElement[];

const VIEWS: { name: string; show: Show }[] = [
  { name: 'in text', show: formatted },
  { name: 'in Markdown', show: (change) => [change.markdown()] },
];
/** The user's last choice counts for the next comparison too. */
let chosen = 0;

/** The choice between formatted text and Markdown. `show` is called now and after every choice. */
export function viewSwitch(show: (how: Show) => void): HTMLElement {
  const buttons = VIEWS.map(({ name }, i) =>
    h('button', { type: 'button', onclick: () => choose(i) }, name),
  );
  function choose(place: number): void {
    chosen = place;
    buttons.forEach((button, i) => button.setAttribute('aria-pressed', String(i === place)));
    show(VIEWS[place]?.show ?? formatted);
  }
  choose(chosen);
  return h('div', { class: 'switch' }, h('span', {}, 'Show changes:'), ...buttons);
}

/** What the marks in a comparison mean. */
export function legend(names: Names): HTMLElement {
  return h(
    'p',
    { class: 'legend' },
    h('del', {}, 'Struck out'),
    `: only in ${names.before}. `,
    h('ins', {}, 'Underlined'),
    `: only in ${names.after}.`,
  );
}

/** The differences between two texts, in formatted text or in Markdown. */
export function diffView(before: string, after: string, names: Names): HTMLElement {
  const changes = compare(before, after);
  const content = h('div', { class: 'markdown' });
  const element = h('div', { class: 'diff' });
  const show = (how: Show) => content.replaceChildren(...collapsed(changes, how));
  if (changes.some(({ isChanged }) => isChanged)) {
    element.append(legend(names), viewSwitch(show));
  } else {
    show(formatted);
    const isSame = before === after;
    element.append(
      h(
        'p',
        { class: 'secondary' },
        isSame ? 'The two texts are the same.' : 'Only empty lines or line ends are different.',
      ),
    );
  }
  element.append(content);
  return element;
}

export function formatted(change: Change): HTMLElement[] {
  const elements = change.formatted();
  const isMarked = elements.some((element) => element.closest('ins, del') ?? find(element));
  if (!change.isChanged || isMarked) return elements;
  const note = 'This block looks the same. Only its Markdown is different.';
  return [...elements, h('p', { class: 'note' }, note)];
}

const find = (element: HTMLElement) => element.querySelector('ins, del');

/** All changes with the blocks next to them. Longer unchanged parts are behind a button. */
function collapsed(changes: Change[], show: Show): HTMLElement[] {
  const isNear = (place: number) =>
    changes
      .slice(Math.max(0, place - CONTEXT), place + CONTEXT + 1)
      .some(({ isChanged }) => isChanged);
  const result: HTMLElement[] = [];
  for (let start = 0; start < changes.length;) {
    let end = start;
    while (end < changes.length && !isNear(end)) end++;
    const hidden = changes.slice(start, end);
    if (hidden.length > 0) {
      const count =
        hidden.length === 1 ? '1 more unchanged block' : `${hidden.length} more unchanged blocks`;
      const button = h(
        'button',
        {
          type: 'button',
          class: 'more',
          onclick: () => button.replaceWith(...hidden.flatMap(show)),
        },
        `Show ${count}`,
      );
      result.push(button);
      start = end;
    } else {
      const change = changes[start++];
      if (change) result.push(...show(change));
    }
  }
  return result;
}
