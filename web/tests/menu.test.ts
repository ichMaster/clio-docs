// @vitest-environment jsdom
import { afterEach, expect, test, vi } from 'vitest';

import { h } from '../src/dom';
import { menu } from '../src/library/menu';

const rename = vi.fn();
const outside = h('button', {}, 'outside');

function open(): HTMLDetailsElement {
  const element = menu('Actions: Concept', [['Rename', rename]]) as HTMLDetailsElement;
  document.body.replaceChildren(element, outside);
  element.open = true;
  return element;
}

afterEach(() => {
  rename.mockReset();
});

test('an action runs also in Safari, where a pressed button does not get the focus', () => {
  const element = open();
  const button = element.querySelector('button');
  button?.dispatchEvent(new Event('pointerdown', { bubbles: true }));
  element
    .querySelector('summary')
    ?.dispatchEvent(new FocusEvent('focusout', { bubbles: true, relatedTarget: null }));
  expect(element.open).toBe(true);
  button?.click();
  expect(rename).toHaveBeenCalledOnce();
  expect(element.open).toBe(false);
});

test('the menu closes when the user goes elsewhere with the mouse or the keyboard', () => {
  const element = open();
  outside.dispatchEvent(new Event('pointerdown', { bubbles: true }));
  expect(element.open).toBe(false);

  element.open = true;
  element.dispatchEvent(new FocusEvent('focusout', { bubbles: true, relatedTarget: outside }));
  expect(element.open).toBe(false);
});
