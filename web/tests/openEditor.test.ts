// @vitest-environment jsdom
import { readdirSync, readFileSync } from 'node:fs';
import path from 'node:path';

import { afterEach, describe, expect, test, vi } from 'vitest';

import { h } from '../src/dom';
import { openEditor, type OpenEditor } from '../src/editor/open';

const samples = path.resolve(import.meta.dirname, '../../samples');
const files = readdirSync(samples).filter((name) => name.endsWith('.md'));
const sample = (name: string) => readFileSync(path.join(samples, name), 'utf8');

const TEXT = `# Plan

First paragraph.

[address]: https://example.com

- one
- two

Last paragraph.
`;

const editors: OpenEditor[] = [];

async function open(text: string, edited = () => {}): Promise<OpenEditor> {
  const editor = await openEditor(text, edited);
  document.body.append(editor.element);
  editors.push(editor);
  return editor;
}

const contents = (editor: OpenEditor) =>
  editor.blocks().map(({ tagName, textContent }) => [tagName, textContent]);

afterEach(() => {
  for (const editor of editors.splice(0)) editor.close();
  document.body.replaceChildren();
});

describe('another text in the open editor', () => {
  test.each(files.map((file, i) => [file, files[(i + 1) % files.length] ?? file]))(
    '%s, then %s',
    async (first, second) => {
      const edited = vi.fn();
      const editor = await open(sample(first), edited);
      editor.replace(sample(second));
      const fresh = await open(sample(second));
      expect(editor.text()).toBe(sample(second));
      expect(contents(editor)).toEqual(contents(fresh));
      expect(edited).not.toHaveBeenCalled();
    },
  );

  test('leaves the elements of equal blocks as they are', async () => {
    const editor = await open(TEXT);
    const before = editor.blocks();
    editor.replace(TEXT.replace('First', 'Second'));
    const after = editor.blocks();
    expect(after[1]?.textContent).toBe('Second paragraph.');
    for (const i of [0, 2, 3]) expect(after[i]).toBe(before[i]);
  });
});

test('blocks have the numbers of the server; a link definition has none', async () => {
  const editor = await open(TEXT);
  expect(editor.blocks().map(({ textContent }) => textContent)).toEqual([
    'Plan',
    'First paragraph.',
    'onetwo',
    'Last paragraph.',
  ]);
  expect(editor.blockText(3)).toBe('- one\n- two');
  expect(editor.blockText(5)).toBeUndefined();
});

test('names given to blocks follow them', async () => {
  const editor = await open(TEXT);
  editor.setAnchors(new Map([['first', 2], ['last', 4], ['none', 9]])); // prettier-ignore
  editor.replace(TEXT.replace('First', 'New.\n\nFirst'));
  expect(editor.anchors().get('last')).toBe(5);
  expect(editor.anchors().get('first')).toBe(3);
  expect(editor.anchors().has('none')).toBe(false);
});

test('names stay with their blocks when a newer text of the server is shown', async () => {
  const text = `${TEXT}\n- a\n- b\n`; // the editor adds an empty paragraph after a list
  const editor = await open(text);
  editor.setAnchors(new Map([['first', 2], ['list', 3], ['last', 5]])); // prettier-ignore
  const next = text
    .replace('Plan', 'Our plan')
    .replace('- two', '- 2\n\nNew.')
    .replace('First paragraph.\n\n', '');
  editor.replace(next);
  expect([...editor.anchors()]).toEqual([
    ['list', 2],
    ['last', 5],
  ]);
});

test('what is shown at a block is not a part of the text', async () => {
  const edited = vi.fn();
  const editor = await open(TEXT, edited);
  const element = h('div', {}, h('ins', {}, 'Another paragraph.'), h('button', {}, 'Switch'));
  editor.insert([{ element, replaces: 2, after: 1 }]);
  editor.choose(2);
  editor.reserve(new Map([[2, 40]]));
  expect(editor.element.contains(element)).toBe(true);
  expect(editor.blocks()[1]?.className).toContain('replaced');
  expect(editor.blocks()[1]?.style.marginBottom).toBe('40px');
  expect(editor.blocks()).toHaveLength(4);

  // The changes stay in their place when another block changes, and go when they are taken away.
  editor.replace(TEXT.replace('Last', 'The last'));
  expect(editor.element.contains(element)).toBe(true);
  editor.insert([]);
  editor.choose(undefined);
  expect(editor.element.contains(element)).toBe(false);
  expect(editor.blocks()[1]?.className).not.toContain('replaced');
  expect(editor.text()).toBe(TEXT.replace('Last', 'The last'));
  expect(edited).not.toHaveBeenCalled();
});
