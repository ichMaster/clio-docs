import { editorViewCtx, parserCtx, remarkCtx, schemaCtx, serializerCtx } from '@milkdown/kit/core';
import type { Ctx } from '@milkdown/kit/ctx';
import type { Node } from '@milkdown/kit/prose/model';
import type { Root } from 'mdast';

import { blocksOf } from './blocks';
import { carry, cut, join, origins, type Parts } from './source';

const BOM = '\ufeff';

/**
 * Turns the editor's document back into Markdown.
 *
 * Milkdown writes the whole document in its own style. Here only edited places use its output; the
 * rest keeps the text the document was opened with, link definitions included.
 */
export class MarkdownSource {
  private readonly bom: string;
  private readonly newline: string;
  private readonly source: Parts;
  private readonly before: string[];
  private readonly cache = new WeakMap<Node, string>();

  constructor(
    private readonly ctx: Ctx,
    private readonly original: string,
  ) {
    this.bom = original.startsWith(BOM) ? BOM : '';
    const text = original.slice(this.bom.length);
    this.newline = text.includes('\r\n') ? '\r\n' : '\n';
    this.before = this.written(ctx.get(editorViewCtx).state.doc);
    const blocks = blocksOf(text, ctx.get(remarkCtx).parse(text) as Root);
    // If the numbers differ, no block can be told from another: the text is kept as one block.
    const isKnown = blocks.length === this.before.length;
    this.source = cut(text, isKnown ? blocks : [{ start: 0, end: text.length }]);
    if (!isKnown) this.before = [this.before.join('\n\n')];
  }

  /** The Markdown of the document as it is in the editor now. */
  text(): string {
    const doc = this.ctx.get(editorViewCtx).state.doc;
    const after = this.written(doc);
    if (same(this.before, after)) return this.original;

    const from = origins(this.before, after);
    const compose = (write: (source: string, before: string, after: string) => string) => {
      const blocks = after.map((written, i) => {
        const origin = from[i];
        const [source, before] = [this.source.parts[origin ?? -1], this.before[origin ?? -1]];
        if (source === undefined || before === undefined) {
          return { text: this.lines(written), origin: undefined };
        }
        return { text: write(source, before, written), origin };
      });
      return join(blocks, this.source.gaps, this.newline);
    };
    const mixed = compose((source, before, written) =>
      carry(source, before, written, this.newline),
    );
    const replaced = compose((source, before, written) =>
      before === written ? source : this.lines(written),
    );
    for (const text of [mixed, replaced]) if (same(this.reads(text), after)) return this.bom + text;

    // Not every edit can be written in Markdown exactly: a word in front of `<details>`, two lists
    // that touch. What counts then is that the blocks around the edit stay as they are.
    const [first, last] = touched(this.before, after, from);
    const read = this.reads(replaced);
    const rest = after.slice(last + 1);
    const isIntact =
      same(read.slice(0, first), after.slice(0, first)) &&
      same(read.slice(Math.max(first, read.length - rest.length)), rest);
    if (isIntact) return this.bom + replaced;

    // The edit reaches into the blocks after it. Milkdown knows how to part them.
    const kept = this.source.gaps.map((gap) => gap.trim()).filter((gap) => gap !== '');
    const whole = this.lines(this.ctx.get(serializerCtx)(doc).trimEnd());
    return this.bom + [whole, ...kept].join(this.newline + this.newline) + this.newline;
  }

  /** What the editor writes for every block. */
  written(doc: Node): string[] {
    const blocks: string[] = [];
    doc.forEach((node) => {
      if (this.isBlock(node)) blocks.push(this.write(node));
    });
    return blocks;
  }

  /** An empty paragraph exists only in the editor: it is not in the text and has no number. */
  isBlock(node: Node): boolean {
    return this.write(node) !== '';
  }

  private write(node: Node): string {
    let written = this.cache.get(node);
    if (written === undefined) {
      const doc = this.ctx.get(schemaCtx).topNodeType.create(null, node);
      written = tidy(node, this.ctx.get(serializerCtx)(doc));
      this.cache.set(node, written);
    }
    return written;
  }

  private reads(text: string): string[] {
    return this.written(this.ctx.get(parserCtx)(text));
  }

  private lines(text: string): string {
    return text.replaceAll('\n', this.newline);
  }
}

function tidy(node: Node, written: string): string {
  const text = written.replace(/\n$/, '');
  if (node.type.name !== 'table') return text;
  // `| - | -: |` is valid, but `| --- | ---: |` is how people write it.
  return text.replace(/\n.*/, (line) => line.replace(/-+/g, '---'));
}

/** The first and the last block that were edited or got a new neighbour. */
function touched(
  before: string[],
  after: string[],
  from: (number | undefined)[],
): [number, number] {
  const places = after.flatMap((written, i) => {
    const origin = from[i];
    const follows = (from[i - 1] ?? -1) + 1 === origin;
    if (origin !== undefined && follows && written === before[origin]) return [];
    return follows ? [i] : [i - 1, i];
  });
  if (from.at(-1) !== before.length - 1) places.push(after.length - 1);
  return [Math.max(0, Math.min(...places)), Math.max(...places)];
}

function same(a: string[], b: string[]): boolean {
  return a.length === b.length && a.every((text, i) => text === b[i]);
}
