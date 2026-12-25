import { type Editor, editorViewCtx, parserCtx, remarkCtx } from '@milkdown/kit/core';
import type { Node } from '@milkdown/kit/prose/model';
import { Plugin } from '@milkdown/kit/prose/state';
import { Decoration } from '@milkdown/kit/prose/view';
import { $prose } from '@milkdown/kit/utils';
import type { Root } from 'mdast';

import { h } from '../dom';
import { blocksOf } from './blocks';
import { clicks } from './clicks';
import { images } from './images';
import { MarkdownSource } from './markdown';
import { Anchors, Layer } from './marks';
import { milkdown } from './milkdown';

/** An element to show at a block, or in its place. */
export interface Insert {
  element: HTMLElement;
  /** The number of the block that is hidden meanwhile. */
  replaces: number | undefined;
  /** The number of the block that the element follows; 0 is the start of the text. */
  after: number;
}

/** An editor with one text in it. */
export interface OpenEditor {
  element: HTMLElement;
  /** The Markdown as it is now. */
  text(): string;
  /** Show another text, for example a newer one. The cursor stays where it is if it can. */
  replace(text: string): void;
  /** Whether the user can type. */
  allowTyping(isAllowed: boolean): void;
  /**
   * The elements of the numbered blocks, the first one for block 1. There are none if the editor
   * and Markdown count the blocks of this text differently.
   */
  blocks(): HTMLElement[];
  /** The Markdown of a block. */
  blockText(number: number): string | undefined;
  /** The numbers of blocks that were named with `setAnchors`. They follow the user's edits. */
  anchors(): Map<string, number>;
  setAnchors(numbers: ReadonlyMap<string, number>): void;
  /** Mark a block; without a number none is marked. */
  choose(number: number | undefined): void;
  /** Keep so many pixels free under the blocks with these numbers. */
  reserve(spaces: ReadonlyMap<number, number>): void;
  insert(inserts: Insert[]): void;
  focus(): void;
  close(): void;
}

/** Open a text for editing. `edited` is called when the user changes it. */
export async function openEditor(text: string, edited: () => void): Promise<OpenEditor> {
  const element = h('div', { class: 'markdown' });
  let isReplacing = false;
  const changes = $prose(
    () =>
      new Plugin({
        view: () => ({
          update(view, before) {
            if (!isReplacing && !before.doc.eq(view.state.doc)) edited();
          },
        }),
      }),
  );
  const anchors = new Anchors();
  const [chosen, spaces, inserted] = [new Layer(), new Layer(), new Layer()];
  const marks = [anchors, chosen, spaces, inserted].map(({ plugin }) => $prose(() => plugin));
  const editor: Editor = await milkdown(element, text, [
    images,
    clicks,
    changes,
    ...marks,
  ]).create();
  const view = editor.ctx.get(editorViewCtx);
  let source = new MarkdownSource(editor.ctx, text);

  /** The numbered blocks and where they begin in the document. */
  function numbered(): { node: Node; from: number }[] {
    const result: { node: Node; from: number }[] = [];
    if (!source.isKnown) return result;
    view.state.doc.forEach((node, from) => {
      if (source.isBlock(node)) result.push({ node, from });
    });
    return result;
  }

  /** Decorations for whole blocks. */
  function around(numbers: Iterable<[number, Record<string, string>]>): Decoration[] {
    const blocks = numbered();
    return [...numbers].flatMap(([number, attributes]) => {
      const block = blocks[number - 1];
      if (!block) return [];
      const to = block.from + block.node.nodeSize;
      return [Decoration.node(block.from, to, attributes, attributes)];
    });
  }

  return {
    element,
    text: () => source.text(),
    replace(next) {
      const { doc, tr } = view.state;
      const parsed = editor.ctx.get(parserCtx)(next);
      const { from, to, nodes } = difference(doc, parsed);
      isReplacing = true;
      try {
        view.dispatch(tr.replaceWith(from, to, nodes).setMeta('addToHistory', false));
      } finally {
        isReplacing = false;
      }
      source = new MarkdownSource(editor.ctx, next);
    },
    allowTyping: (isAllowed) => view.setProps({ editable: () => isAllowed }),
    blocks: () =>
      numbered().flatMap(({ from }) => {
        const node = view.nodeDOM(from);
        return node instanceof HTMLElement ? [node] : [];
      }),
    blockText(number) {
      const current = source.text();
      const tree = editor.ctx.get(remarkCtx).parse(current) as Root;
      const blocks = blocksOf(current, tree);
      const block = blocks[number - 1];
      if (!block || blocks.length !== numbered().length) return undefined;
      return current.slice(block.start, block.end);
    },
    anchors() {
      const starts = numbered().map(({ from }) => from);
      const result = new Map<string, number>();
      for (const [name, at] of anchors.read(view)) {
        // If the block was removed, the next one is in its place, or there is only the last one.
        const place = starts.findLastIndex((start) => start <= at) + 1;
        if (starts.length > 0) result.set(name, Math.max(1, place));
      }
      return result;
    },
    setAnchors(numbers) {
      const blocks = numbered();
      const places = [...numbers].flatMap(([name, number]): [string, number][] => {
        const block = blocks[number - 1];
        return block ? [[name, block.from]] : [];
      });
      anchors.put(view, new Map(places));
    },
    choose(number) {
      chosen.show(view, around(number === undefined ? [] : [[number, { class: 'chosen' }]]));
    },
    reserve(pixels) {
      const next = around(
        [...pixels].map(([number, height]) => [number, { style: `margin-bottom: ${height}px` }]),
      );
      // Showing the same again would make the layout begin once more.
      if (!sameMarks(next, spaces.shown(view))) spaces.show(view, next);
    },
    insert(inserts) {
      const blocks = numbered();
      const hidden = inserts.flatMap(({ replaces }) => {
        return replaces === undefined ? [] : around([[replaces, { class: 'replaced' }]]);
      });
      const widgets = inserts.map(({ element, after }, i) => {
        const block = blocks[after - 1];
        const at = block ? block.from + block.node.nodeSize : 0;
        const spec = { side: -1, key: `insert ${i}`, stopEvent: () => true, ignoreSelection: true };
        return Decoration.widget(at, () => element, spec);
      });
      inserted.show(view, [...hidden, ...widgets]);
    },
    focus: () => view.focus(),
    close: () => void editor.destroy(),
  };
}

function sameMarks(a: Decoration[], b: Decoration[]): boolean {
  const text = (marks: Decoration[]) =>
    marks.map(({ from, to, spec }) => `${from} ${to} ${JSON.stringify(spec)}`).sort();
  return JSON.stringify(text(a)) === JSON.stringify(text(b));
}

/** The blocks that have to be exchanged to make one document from another. */
function difference(before: Node, after: Node): { from: number; to: number; nodes: Node[] } {
  const [old, next] = [before.children, after.children];
  const shorter = Math.min(old.length, next.length);
  let start = 0;
  while (start < shorter && isSame(old[start], next[start])) start++;
  let end = 0;
  while (end < shorter - start && isSame(old.at(-1 - end), next.at(-1 - end))) end++;
  const size = (nodes: Node[]) => nodes.reduce((sum, node) => sum + node.nodeSize, 0);
  return {
    from: size(old.slice(0, start)),
    to: size(old.slice(0, old.length - end)),
    nodes: next.slice(start, next.length - end),
  };
}

/** Milkdown gives headings an id after a text was read; it is not part of the text. */
function isSame(a: Node | undefined, b: Node | undefined): boolean {
  if (!a || !b) return false;
  if (a.eq(b)) return true;
  if (a.type.name !== 'heading' || b.type.name !== 'heading') return false;
  return a.attrs.level === b.attrs.level && a.content.eq(b.content);
}
