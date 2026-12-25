// @vitest-environment jsdom
import { readdirSync, readFileSync } from 'node:fs';
import path from 'node:path';

import { type Editor, editorViewCtx, remarkCtx } from '@milkdown/kit/core';
import type { Node } from '@milkdown/kit/prose/model';
import type { Root } from 'mdast';
import { afterEach, describe, expect, test } from 'vitest';

import { blocksOf } from '../src/editor/blocks';
import { MarkdownSource } from '../src/editor/markdown';
import { milkdown } from '../src/editor/milkdown';

const samples = path.resolve(import.meta.dirname, '../../samples');
const files = readdirSync(samples).filter((file) => file.endsWith('.md'));
const expected = JSON.parse(readFileSync(path.join(samples, 'blocks.json'), 'utf8')) as Record<
  string,
  [string, number, number][]
>;

const read = (file: string) =>
  new TextDecoder('utf-8', { ignoreBOM: true }).decode(readFileSync(path.join(samples, file)));

let editor: Editor | undefined;
afterEach(async () => {
  await editor?.destroy();
});

async function open(text: string) {
  editor = await milkdown(document.createElement('div'), text).create();
  const { ctx } = editor;
  const source = new MarkdownSource(ctx, text);
  return { source, ctx, view: ctx.get(editorViewCtx), blocks: blocksIn(ctx.get(remarkCtx), text) };
}

const blocksIn = (remark: { parse: (text: string) => unknown }, text: string) =>
  blocksOf(text, remark.parse(text) as Root);

/** The place of the first text in a block, or nothing for a block without text. */
function firstText(block: Node): number | undefined {
  let place: number | undefined;
  block.descendants((node, position) => {
    if (node.isText) place ??= position;
    return place === undefined;
  });
  return place;
}

describe.each(files)('%s', (file) => {
  test('D0.2.2 the editor finds the recorded blocks and shows each of them', async () => {
    const { source, view, blocks } = await open(read(file));
    expect(blocks.map((b) => [b.kind, b.firstLine, b.lastLine])).toEqual(expected[file]);
    expect(source.written(view.state.doc)).toHaveLength(blocks.length);
  });

  test('D0.2.1 opening the document leaves the text as it is', async () => {
    const text = read(file);
    const { source } = await open(text);
    expect(source.text()).toBe(text);
  });

  test('D0.2.1 editing one block changes only this block', async () => {
    const text = read(file);
    const { source, view, blocks, ctx } = await open(text);
    const opened = view.state;
    let number = 0;
    opened.doc.forEach((node, position) => {
      const block = blocks[number];
      if (source.isBlock(node)) number++;
      const place = node.isTextblock ? 0 : firstText(node);
      if (!block || !source.isBlock(node) || place === undefined || node.isAtom) return;

      view.dispatch(opened.tr.insertText('EDITED', position + 1 + place));
      const edited = source.text();
      view.updateState(opened);

      const tail = text.slice(block.end);
      expect(edited).toContain('EDITED');
      expect(edited.slice(0, block.start)).toBe(text.slice(0, block.start));
      expect(edited.slice(edited.length - tail.length)).toBe(tail);
      // A word in front of HTML can make two blocks of it.
      if (block.kind !== 'html') {
        expect(blocksIn(ctx.get(remarkCtx), edited)).toHaveLength(blocks.length);
      }
    });
    expect(number).toBe(blocks.length);
  });
});
