// @vitest-environment jsdom
import { type Editor, editorViewCtx } from '@milkdown/kit/core';
import type { Transaction } from '@milkdown/kit/prose/state';
import { afterEach, describe, expect, test } from 'vitest';

import { MarkdownSource } from '../src/editor/markdown';
import { milkdown } from '../src/editor/milkdown';

let editor: Editor | undefined;
afterEach(async () => {
  await editor?.destroy();
});

/** The text after a change in the editor. */
async function edited(text: string, change: (tr: Transaction) => void): Promise<string> {
  editor = await milkdown(document.createElement('div'), text).create();
  const source = new MarkdownSource(editor.ctx, text);
  const view = editor.ctx.get(editorViewCtx);
  const { tr } = view.state;
  change(tr);
  view.dispatch(tr);
  return source.text();
}

/** The place of a piece of text in the document. */
function find(tr: Transaction, text: string): number {
  let place = -1;
  tr.doc.descendants((node, position) => {
    const index = node.isText ? (node.text ?? '').indexOf(text) : -1;
    if (index >= 0 && place < 0) place = position + index;
  });
  if (place < 0) throw new Error(`"${text}" is not in the document`);
  return place;
}

const replace = (from: string, to: string) => (tr: Transaction) => {
  const place = find(tr, from);
  tr.insertText(to, place, place + from.length);
};

/** Remove the top-level block with this text. */
const remove = (text: string) => (tr: Transaction) => {
  const place = tr.doc.resolve(find(tr, text));
  tr.delete(place.before(1), place.after(1));
};

const addAfter = (text: string, added: string) => (tr: Transaction) => {
  const { schema } = tr.doc.type;
  const place = tr.doc.resolve(find(tr, text)).after(1);
  tr.insert(place, schema.node('paragraph', null, schema.text(added)));
};

describe('D0.2.1 an edited block changes as little as possible', () => {
  test('a table keeps its padding, its separator row and the other rows', async () => {
    const text = '| Name   | Value |\n| ------ | ----: |\n| one    | 1     |\n|two|2|\n';
    expect(await edited(text, replace('one', 'seven'))).toBe(text.replace('one', 'seven'));
  });

  test('a table keeps them also with a space at the end of a cell', async () => {
    const text = '| Name   | Value |\n| ------ | ----: |\n| one    | 1     |\n|two|2|\n';
    expect(await edited(text, replace('one', 'one more '))).toBe(text.replace('one', 'one more'));
  });

  test('a list keeps its marks, its numbers and the empty lines between items', async () => {
    const text = '1. first\n1. second\n\n1. third\n   * deep\n     line\n';
    expect(await edited(text, replace('second', 'other'))).toBe(text.replace('second', 'other'));
    expect(await edited(text, replace('line', 'row'))).toBe(text.replace('line', 'row'));
  });

  test('an empty item inside another one does not make a heading of it', async () => {
    const text = '- a\n- b\n  - c\n- d\n';
    const stored = await edited(text, (tr) => tr.delete(find(tr, 'c'), find(tr, 'c') + 1));
    expect(stored).toBe('- a\n- b\n\n  -\n- d\n');
    // The items are the same when the text is opened again, the empty one included.
    const opened = await milkdown(document.createElement('div'), stored).create();
    const items: string[] = [];
    opened.ctx.get(editorViewCtx).state.doc.descendants((node) => {
      if (node.type.name === 'paragraph') items.push(node.textContent);
      if (node.type.name === 'heading') throw new Error('a heading');
    });
    await opened.destroy();
    expect(items).toEqual(['a', 'b', '', 'd']);
  });

  test('the marks of a paragraph stay as typed', async () => {
    const text = 'A *word*, __another__ and\na [[document]] & a [link][1].\n\n[1]: /x\n';
    expect(await edited(text, replace('another', 'one more'))).toBe(
      text.replace('another', 'one more'),
    );
  });

  test('a code block keeps its fence', async () => {
    const text = '~~~ js\nlet a\n\nlet b\n~~~\n\ntext\n';
    expect(await edited(text, replace('let b', 'let c'))).toBe(text.replace('let b', 'let c'));
  });

  test('an indented code block becomes a fenced one', async () => {
    expect(await edited('a\n\n    b\n\nc\n', replace('b', 'x'))).toBe('a\n\n```\nx\n```\n\nc\n');
  });

  test('a new table gets a separator row people would write', async () => {
    const text = '| a |\n| :-: |\n| b |\n';
    const added = (tr: Transaction) => {
      tr.insert(tr.doc.content.size, tr.doc.child(0));
    };
    expect(await edited(text, added)).toBe(`${text}\n| a |\n| :---: |\n| b |\n`);
  });

  test('the line ends and the byte order mark of a Windows file stay', async () => {
    const text = '\ufeff# Title\r\n\r\n- one\r\n- two\r\n\r\ntext\r\n';
    expect(await edited(text, replace('two', 'three'))).toBe(text.replace('two', 'three'));
    expect(await edited(text, addAfter('text', 'more'))).toBe(`${text}\r\nmore\r\n`);
  });
});

describe('typed text is stored as it was typed', () => {
  test.each([
    'https://example.com/a_b and www.example.com',
    'me@example.com',
    'R&D and AT&T; 1 < 2',
    '2 * 3 * 4, ~5 km, _x and a `',
    'see [[Another document]] or [this](that',
    'a \\',
  ])('%s', async (typed) => {
    expect(await edited('one\n\ntwo\n', replace('one', typed))).toBe(`${typed}\n\ntwo\n`);
  });

  test.each([
    ['*x* and *y*', '\\*x* and \\*y*'],
    ['&copy; and <b>', '\\&copy; and \\<b>'],
    ['# x', '\\# x'],
  ])('what would become a mark is escaped: %s', async (typed, stored) => {
    expect(await edited('one\n\ntwo\n', replace('one', typed))).toBe(`${stored}\n\ntwo\n`);
  });

  test('without the space in front of the next word', async () => {
    expect(await edited('one\n\ntwo\n', replace('one', 'one '))).toBe('one\n\ntwo\n');
    expect(await edited('# one\n\ntwo\n', replace('one', 'one more '))).toBe('# one more\n\ntwo\n');
    expect(await edited('one\n\ntwo\n', replace('two', ' two'))).toBe('one\n\ntwo\n');
    expect(await edited('- a\n  - b\n', replace('b', 'b c '))).toBe('- a\n  - b c\n');
    expect(await edited('one\n\ntwo\n', replace('one', 'one &#x20;'))).toBe(
      'one \\&#x20;\n\ntwo\n',
    );
  });
});

describe('D0.2.1 blocks that are added and removed leave the others alone', () => {
  const text = 'one  \n\n\ntwo\n\n[a]: /a\n\n*three*\n\n[b]: /b\n\n* four\n';

  test('a new block', async () => {
    expect(await edited(text, addAfter('one', 'new'))).toBe(
      text.replace('one  \n\n', 'one  \n\nnew\n'),
    );
  });

  test('a removed block; the link definitions beside it stay', async () => {
    expect(await edited(text, remove('three'))).toBe(
      'one  \n\n\ntwo\n\n[a]: /a\n\n[b]: /b\n\n* four\n',
    );
  });

  test('all blocks removed', async () => {
    const all = await edited(text, (tr) => tr.delete(0, tr.doc.content.size));
    expect(all).toBe('[a]: /a\n\n[b]: /b\n');
  });

  test('a paragraph that is split', async () => {
    const place = await edited('one two\nthree\n\n* four\n', (tr) => {
      const at = find(tr, 'two');
      tr.delete(at - 1, at).split(at - 1);
    });
    expect(place).toBe('one\n\ntwo\nthree\n\n* four\n');
  });

  test('two lists that touch after a removal', async () => {
    const lists = '| a |\n|---|\n\n* one\n\ntext\n\n* two\n\n__last__\n';
    expect(await edited(lists, remove('text'))).toBe(
      '| a |\n|---|\n\n* one\n\n* two\n\n__last__\n',
    );
  });

  describe('a paragraph beside a list becomes a list itself', () => {
    const around = (middle: string) =>
      '| Name   | Value |\n|--------|------:|\n| one    | 1     |\n\n' +
      `${middle}\n\n[ref]: /x\n\n~~~\ncode\n~~~\n\n1. x\n1. y\n\n__last__\n`;
    const toList = (text: string, kind: 'bullet_list' | 'ordered_list') => (tr: Transaction) => {
      const { schema } = tr.doc.type;
      const place = tr.doc.resolve(find(tr, text));
      const item = schema.node('list_item', null, place.node(1));
      tr.replaceWith(place.before(1), place.after(1), schema.node(kind, null, item));
    };

    test('above it', async () => {
      const text = around('Intro __text__\n\n* one\n* two');
      expect(await edited(text, toList('Intro', 'bullet_list'))).toBe(
        around('- Intro __text__\n\n* one\n* two'),
      );
    });

    test('below it', async () => {
      const text = around('* one\n* two\n\nIntro');
      expect(await edited(text, toList('Intro', 'bullet_list'))).toBe(
        around('* one\n* two\n\n- Intro'),
      );
    });

    test('above indented code, which would become a part of the item', async () => {
      const text = around('Intro\n\n    code');
      expect(await edited(text, toList('Intro', 'bullet_list'))).toBe(
        around('* Intro\n\n```\ncode\n```'),
      );
    });

    test('between two, with numbers', async () => {
      const text = around('* one\n\nIntro\n\n1. one\n1. two');
      expect(await edited(text, toList('Intro', 'ordered_list'))).toBe(
        around('* one\n\n1) Intro\n\n1. one\n1. two'),
      );
    });
  });

  test('text in an empty document', async () => {
    const typed = await edited('', (tr) => tr.insertText('new', 1));
    expect(typed).toBe('new\n');
  });
});
