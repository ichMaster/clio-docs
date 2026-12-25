import { editorViewCtx, parserCtx, remarkCtx, schemaCtx, serializerCtx } from '@milkdown/kit/core';
import type { Ctx } from '@milkdown/kit/ctx';
import type { Node } from '@milkdown/kit/prose/model';
import type { Root } from 'mdast';

import { blocksOf } from './blocks';
import { carry, cut, join, origins, type Parts, partLists, type WrittenBlock } from './source';

const BOM = '\ufeff';
/** A block with more escaped characters keeps them, because each has to be tried. */
const MANY_MARKS = 40;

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
  /** Whether the editor and Markdown count the same blocks. */
  readonly isKnown: boolean;
  private readonly hasDefinitions: boolean;
  private readonly cache = new WeakMap<Node, string>();

  constructor(
    private readonly ctx: Ctx,
    private readonly original: string,
  ) {
    this.bom = original.startsWith(BOM) ? BOM : '';
    const text = original.slice(this.bom.length);
    this.newline = text.includes('\r\n') ? '\r\n' : '\n';
    this.hasDefinitions = /^ {0,3}\[[^\]]+\]:/m.test(text);
    this.before = this.written(ctx.get(editorViewCtx).state.doc);
    const blocks = blocksOf(text, ctx.get(remarkCtx).parse(text) as Root);
    // If the numbers differ, no block can be told from another: the text is kept as one block.
    this.isKnown = blocks.length === this.before.length;
    this.source = cut(text, this.isKnown ? blocks : [{ start: 0, end: text.length }]);
    if (!this.isKnown) this.before = [this.before.join('\n\n')];
  }

  /** The Markdown of the document as it is in the editor now. */
  text(): string {
    const nodes = this.nodes(this.ctx.get(editorViewCtx).state.doc);
    const after = nodes.map((node) => this.write(node));
    if (same(this.before, after)) return this.original;

    const from = origins(this.before, after);
    const compose = (write: (source: string, before: string, after: string) => string) => {
      const blocks = after.map((written, i) => {
        const origin = from[i];
        const [source, before] = [this.source.parts[origin ?? -1], this.before[origin ?? -1]];
        if (source === undefined || before === undefined) {
          return { text: this.lines(written), origin: undefined, isEdited: true };
        }
        return { text: write(source, before, written), origin, isEdited: before !== written };
      });
      return partLists(blocks, after);
    };
    const mixed = this.join(
      compose((source, before, written) => carry(source, before, written, this.newline)),
    );
    const replaced = compose((source, before, written) =>
      before === written ? source : this.lines(written),
    );
    for (const text of [mixed, this.join(replaced)]) {
      if (same(this.reads(text), after)) return this.bom + text;
    }

    // Not every edit can be written in Markdown exactly: a word in front of `<details>`, two lists
    // that touch. What counts then is that the blocks around the edit stay as they are.
    let [start, end] = touched(this.before, after, from);
    let blocks: WrittenBlock[] = replaced;
    for (let more = 1; ; more *= 2) {
      const text = this.join(blocks);
      const read = this.reads(text);
      const rest = after.slice(end);
      const isIntactBefore = same(read.slice(0, start), after.slice(0, start));
      const isIntactAfter = same(read.slice(Math.max(start, read.length - rest.length)), rest);
      if (isIntactBefore && isIntactAfter) return this.bom + text;

      // The edit reaches into the blocks beside it. Milkdown knows how to part them, so it writes
      // them together, in the end the whole document.
      if (!isIntactBefore) start = Math.max(0, start - more);
      if (!isIntactAfter) end = Math.min(nodes.length, end + more);
      const together = this.lines(this.serialize(nodes.slice(start, end)).trimEnd());
      blocks = [
        ...replaced.slice(0, start),
        { text: together, origin: undefined },
        ...replaced.slice(end),
      ];
    }
  }

  /** What the editor writes for every block. */
  written(doc: Node): string[] {
    return this.nodes(doc).map((node) => this.write(node));
  }

  private nodes(doc: Node): Node[] {
    return doc.children.filter((node) => this.isBlock(node));
  }

  /** An empty paragraph exists only in the editor: it is not in the text and has no number. */
  isBlock(node: Node): boolean {
    return this.write(node) !== '';
  }

  /** The Markdown of one block. */
  write(node: Node): string {
    let written = this.cache.get(node);
    if (written === undefined) {
      written = this.plain(tidy(node, this.serialize([node])));
      this.cache.set(node, written);
    }
    return written;
  }

  /**
   * Without the backslashes that change nothing. Milkdown puts one in front of every character that
   * could be a mark, as in `2 \* 3`.
   */
  private plain(written: string): string {
    // `[x]` becomes a link when the document has a definition for it, which this block cannot tell.
    const marks = this.hasDefinitions ? /\\[\\*_~`<(&]/g : /\\(?:[\\*_~`<(&]|\[(?!\^))/g;
    const places = [...written.matchAll(marks)].map(({ index }) => index);
    if (places.length === 0 || places.length > MANY_MARKS) return written;
    const parse = this.ctx.get(parserCtx);
    const meant = parse(written);
    return places.reduceRight((text, place) => {
      const shorter = text.slice(0, place) + text.slice(place + 1);
      return parse(shorter).eq(meant) ? shorter : text;
    }, written);
  }

  private serialize(nodes: Node[]): string {
    const doc = this.ctx.get(schemaCtx).topNodeType.create(null, nodes);
    return this.ctx.get(serializerCtx)(doc);
  }

  private join(blocks: WrittenBlock[]): string {
    return join(blocks, this.source.gaps, this.newline);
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

/** Where the blocks that were edited or got a new neighbour begin and end. */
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
  return [Math.max(0, Math.min(...places)), Math.max(...places) + 1];
}

function same(a: string[], b: string[]): boolean {
  return a.length === b.length && a.every((text, i) => text === b[i]);
}
