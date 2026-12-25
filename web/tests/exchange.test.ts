// @vitest-environment jsdom
import { type Editor, editorViewCtx, parserCtx } from '@milkdown/kit/core';
import { TextSelection } from '@milkdown/kit/prose/state';
import { afterEach, describe, expect, test } from 'vitest';

import { exchange } from '../src/editor/exchange';
import { MarkdownSource } from '../src/editor/markdown';
import { milkdown } from '../src/editor/milkdown';

const TEXT = '# Plan\n\nFirst one.\n\nSecond two.\n\nThird three.\n\nFourth four.\n';
const LIST = `${TEXT}\n- one\n- two\n`; // the editor adds an empty paragraph after a list

let editor: Editor | undefined;
afterEach(async () => {
  await editor?.destroy();
});

async function open(text: string) {
  editor = await milkdown(document.createElement('div'), text).create();
  const { ctx } = editor;
  const view = ctx.get(editorViewCtx);
  let source = new MarkdownSource(ctx, text);
  return {
    view,
    text: () => source.text(),
    /** Put the cursor behind these words. */
    click(words: string) {
      let place = -1;
      view.state.doc.descendants((node, position) => {
        const at = node.isText ? (node.text ?? '').indexOf(words) : -1;
        if (at >= 0) place = position + at + words.length;
      });
      view.dispatch(view.state.tr.setSelection(TextSelection.create(view.state.doc, place)));
    },
    /** The text of another device arrives. */
    take(next: string) {
      const parsed = ctx.get(parserCtx)(next);
      view.dispatch(exchange(view.state, parsed, (node) => source.write(node)));
      source = new MarkdownSource(ctx, next);
    },
    type: (words: string) => view.dispatch(view.state.tr.insertText(words)),
  };
}

const change = (text: string, ...changes: [string, string][]) =>
  changes.reduce((result, [from, to]) => result.replace(from, to), text);

test.each<[string, string, [string, string][]]>([
  ['one block above', TEXT, [['First', '1st']]],
  ['blocks on both sides', TEXT, [['First', '1st'], ['Fourth', '4th']]], // prettier-ignore
  ['one block above a list', LIST, [['First', '1st']]],
  ['a block and a list', LIST, [['First', '1st'], ['- two', '- 2']]], // prettier-ignore
  ['a new block on both sides', LIST, [['First', 'New.\n\nFirst'], ['Fourth', 'New.\n\nFourth']]], // prettier-ignore
  ['removed blocks', LIST, [['First one.\n\n', ''], ['Fourth four.\n\n', '']]], // prettier-ignore
  ['a new block directly above', TEXT, [['Second', 'New.\n\nSecond']]],
  ['the block of the cursor itself', LIST, [['First', '1st'], ['Second two', 'Second two too']]], // prettier-ignore
])('the user goes on typing at the same place: %s', async (_, text, changes) => {
  const { view, click, take, type, text: written } = await open(text);
  click('Second two');
  const other = change(text, ...changes);
  take(other);
  expect(written()).toBe(other);
  expect(view.state.selection.$from.parent.textContent).toMatch(/^Second/);
  type(' MINE');
  expect(written()).toBe(other.replace('Second two', 'Second two MINE'));
});

const ITEMS = 'Intro.\n\n- Order the paint\n- Call the electrician\n- Write to the landlord\n';
const CELLS = '| Room | Seats |\n| --- | --- |\n| Blue | 10 |\n| Red | 20 |\n| Green | 30 |\n';
const LINES = 'The first sentence is here. The second one is there. The third is last.\n';

test.each<[string, string, string, [string, string][]]>([
  [
    'an item above',
    ITEMS,
    'electrician',
    [['Order the paint', 'Order five litres of white paint']],
  ],
  ['an item above goes', ITEMS, 'electrician', [['- Order the paint\n', '']]],
  [
    'items on both sides',
    ITEMS,
    'electrician',
    [
      ['- Order', '- One\n- Two\n- Order'],
      ['Write', 'Do not write'],
    ],
  ],
  ['a row above', CELLS, 'Red', [['Blue | 10', 'The blue one | 100']]],
  ['a new row above', CELLS, '20', [['| Blue', '| Black | 5 |\n| Blue']]],
  ['an earlier sentence', LINES, 'there', [['The first sentence is here', 'It begins']]],
  ['a word directly before', LINES, 'there', [['is there', 'was there']]],
])('the cursor stays at its word when its block changes: %s', async (_, text, word, changes) => {
  const { click, take, type, text: written } = await open(text);
  click(word);
  const other = change(text, ...changes);
  take(other);
  type(' MINE');
  expect(written()).toBe(other.replace(word, `${word} MINE`));
});

test.each<[string, string, string, [string, string][], RegExp]>([
  ['its item goes', ITEMS, 'electrician', [['- Call the electrician\n', '']], /^(Order|Write)/],
  ['its word changes', LINES, 'second', [['The second one', 'The other one']], /^The first/],
])('the cursor stays near its place when %s', async (_, text, word, changes, block) => {
  const { view, click, take } = await open(text);
  click(word);
  take(change(text, ...changes));
  expect(view.state.selection.$from.parent.textContent).toMatch(block);
});

test('a new empty paragraph with the cursor stays', async () => {
  const { view, take, type, text } = await open(TEXT);
  const { doc, schema, tr } = view.state;
  const [paragraph] = schema.nodes.paragraph ? [schema.nodes.paragraph.create()] : [];
  if (!paragraph) throw new Error('no paragraph');
  tr.insert(doc.content.size, paragraph);
  view.dispatch(tr.setSelection(TextSelection.create(tr.doc, doc.content.size + 1)));
  const other = change(TEXT, ['First', '1st'], ['Fourth', '4th']);
  take(other);
  type('A new paragraph.');
  expect(text()).toBe(`${other}\nA new paragraph.\n`);
});

const SHORT_ROWS = '| A | B |\n|---|---|\n| one |\n| two |';
const STYLES = '1. a\n1. b\n\n~~~\ncode\n~~~\n\nSee [site][1].\n\n[1]: https://example.com';

describe.each([
  ['rows with too few cells', SHORT_ROWS],
  ['a row with too few cells', '| A | B |\n|---|---|\n| one | 1 |\n| two |'],
  ['a row with too many cells', '| A |\n|---|\n| one | 1 |'],
  ['only the head', '| A | B |\n|---|---|'],
  ['a table in a list', '- a\n\n  | A | B |\n  |---|---|\n  | one |'],
])('%s', (_, table) => {
  const before = `Intro.\n\n${STYLES}\n\nA table comes.\n`;
  const after = `Intro.\n\n${STYLES}\n\n${table}\n`;

  test('a table from another device does not change the text', async () => {
    const { click, take, type, text } = await open(before);
    take(after);
    expect(text()).toBe(after);
    click('Intro.');
    type(' Mine.');
    expect(text()).toBe(after.replace('Intro.', 'Intro. Mine.'));
  });

  test('an edit in the table changes nothing else', async () => {
    const { click, type, text } = await open(after);
    click('A');
    type('x');
    expect(text()).toBe(after.replace('| A', '| Ax'));
  });
});

test('the words of a short row stay in their column', async () => {
  const { view, click, type } = await open(SHORT_ROWS);
  click('one');
  type('x');
  const cells: string[] = [];
  view.state.doc.descendants((node) => {
    if (node.type.name === 'table_cell') cells.push(node.textContent);
  });
  expect(cells).toEqual(['onex', '', 'two', '']);
});

test.each([
  ['everything goes', TEXT, ''],
  ['the first text', '', TEXT],
  ['another document', TEXT, '- a\n- b\n\n> c\n'],
  ['front matter goes', `---\na: b\n---\n\n${TEXT}`, 'New.\n\n- a: b\n'],
  ['front matter becomes a list below new text', '---\na: b\nc: d\n---\n', 'New.\n\na: b, c: d\n'],
  ['front matter comes', TEXT, `---\na: b\n---\n\nNew.\n\n${TEXT}`],
])('%s', async (_, before, after) => {
  const { take, text } = await open(before);
  take(after);
  expect(text()).toBe(after);
});
