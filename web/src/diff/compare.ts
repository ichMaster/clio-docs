import { diffArrays, diffLines } from 'diff';
import type { Nodes, PhrasingContent, Table, TableRow } from 'mdast';

import { h } from '../dom';
import { elementsOf } from '../editor/blocks';
import { origins } from '../editor/source';
import {
  container,
  type Definitions,
  definitionsOf,
  inline,
  parse,
  render,
  sameMark,
  sourceOf,
  tableOf,
  type Token,
  tokensOf,
} from './render';

/** One top-level block in both texts, or a block that only one of them has. */
export interface Change {
  isChanged: boolean;
  /** The number of the block in the old text; empty when it has none. */
  replaces: number | undefined;
  /** The number of the last block before this place in the old text, or 0. */
  after: number;
  /** The Markdown of the block; empty in the text that does not have it. */
  before: string | undefined;
  now: string | undefined;
  /** The block with its changes marked. */
  formatted(): HTMLElement[];
  /** The Markdown of the block with its changes marked. */
  markdown(): HTMLElement;
}

/** Compare two Markdown texts block by block. */
export function compare(before: string, after: string): Change[] {
  const [old, now] = [new Side(before), new Side(after)];
  let last = 0;
  return pairs(old.sources, now.sources).map(([i, j]) => {
    const isNumbered = i !== undefined && old.blocks[i]?.type !== 'definition';
    const place = { after: last, replaces: isNumbered ? last + 1 : undefined };
    if (isNumbered) last++;
    const source = (side: Side, place: number | undefined) =>
      place === undefined ? undefined : side.sources[place];
    const [oldSource, newSource] = [source(old, i), source(now, j)];
    return {
      ...place,
      before: oldSource,
      now: newSource,
      isChanged: oldSource !== newSource,
      formatted: () => block(old, now, old.blocks[i ?? -1], now.blocks[j ?? -1]),
      markdown: () => h('pre', {}, h('code', {}, ...lines(oldSource, newSource))),
    };
  });
}

/** One of the two texts. */
class Side {
  readonly blocks: Nodes[];
  readonly sources: string[];
  readonly definitions: Definitions;
  private readonly text: string;

  constructor(original: string) {
    this.text = original.replace(/^\ufeff/, '').replace(/\r\n?/g, '\n');
    const root = parse(this.text);
    this.blocks = root.children;
    this.sources = elementsOf(this.text, root).map(({ start, end }) => this.text.slice(start, end));
    this.definitions = definitionsOf(root);
  }

  source({ position }: Nodes): string {
    return this.text.slice(position?.start.offset, position?.end.offset);
  }

  tokens(nodes: PhrasingContent[]): Token[] {
    return tokensOf(nodes, this.definitions);
  }

  /** The whole block as removed or added. */
  whole(tag: 'del' | 'ins', node: Nodes): HTMLElement {
    const element = render(node, this.definitions, true);
    if (node.type !== 'listItem') return h(tag, { class: 'block' }, element);
    element.replaceChildren(h(tag, { class: 'block' }, ...element.childNodes));
    return element;
  }
}

/**
 * Find what belongs together: places in both lists, or in one of them for what was removed or
 * added. What was removed stands before what was added in its place.
 */
function pairs(before: string[], after: string[]): [number | undefined, number | undefined][] {
  const from = origins(before, after);
  const result: [number | undefined, number | undefined][] = [];
  let next = 0;
  const removeUpTo = (end: number) => {
    while (next < end) result.push([next++, undefined]);
  };
  from.forEach((origin, i) => {
    removeUpTo(origin ?? from.slice(i).find((one) => one !== undefined) ?? before.length);
    result.push([origin, i]);
    if (origin !== undefined) next = origin + 1;
  });
  removeUpTo(before.length);
  return result;
}

function block(old: Side, now: Side, before?: Nodes, after?: Nodes): HTMLElement[] {
  const replaced = () => [
    ...(before ? [old.whole('del', before)] : []),
    ...(after ? [now.whole('ins', after)] : []),
  ];
  if (!before || !after || kindOf(before) !== kindOf(after)) return replaced();
  if (old.source(before) === now.source(after)) return [render(after, now.definitions)];

  if (before.type === 'table' && after.type === 'table') return table(old, now, before, after);
  if (after.type === 'paragraph' && before.type === 'paragraph') {
    return [h('p', {}, ...words(old.tokens(before.children), now.tokens(after.children)))];
  }
  if (after.type === 'heading' && before.type === 'heading') {
    const content = words(old.tokens(before.children), now.tokens(after.children));
    return [h(`h${after.depth}`, {}, ...content)];
  }
  if ('children' in before && 'children' in after) {
    const [first, second] = [before.children, after.children];
    const content = pairs(
      first.map((node) => old.source(node)),
      second.map((node) => now.source(node)),
    ).flatMap(([i, j]) => block(old, now, first[i ?? -1], second[j ?? -1]));
    return [container(after, content)];
  }
  return [h('pre', {}, h('code', {}, ...lines(sourceOf(before), sourceOf(after))))];
}

/** Blocks of different kinds are not compared word by word: one replaces the other. */
function kindOf(node: Nodes): string {
  switch (node.type) {
    case 'heading':
      return `${node.type} ${node.depth}`;
    case 'list':
      return `${node.type} ${node.ordered}`;
    case 'listItem':
      return `${node.type} ${node.checked}`;
    case 'code':
      return `${node.type} ${node.lang} ${node.meta}`;
    case 'footnoteDefinition':
      return `${node.type} ${node.identifier}`;
    default:
      return node.type;
  }
}

function table(old: Side, now: Side, before: Table, after: Table): HTMLElement[] {
  const width = ({ children }: Table) => children[0]?.children.length;
  if (width(before) !== width(after)) {
    return [old.whole('del', before), now.whole('ins', after)];
  }
  type Cell = PhrasingContent[];
  const row = (nodes: TableRow[], content: (...cells: Cell[]) => (Node | string)[]) => {
    const isHeader = nodes.some((node) => [before.children[0], after.children[0]].includes(node));
    // A row can have fewer cells than the header, also in only one of the two texts.
    const width = Math.max(...nodes.map(({ children }) => children.length));
    const cells = Array.from({ length: width }, (_, i) =>
      content(...nodes.map(({ children }) => children[i]?.children ?? [])),
    );
    return h('tr', {}, ...cells.map((cell) => h(isHeader ? 'th' : 'td', {}, ...cell)));
  };
  const whole = (side: Side, tag: 'del' | 'ins', node: TableRow) =>
    row([node], (cell = []) =>
      cell.length === 0 ? [] : [h(tag, {}, ...inline(side.tokens(cell), true))],
    );

  const [first, second] = [before.children, after.children];
  const rows = pairs(
    first.map((node) => old.source(node)),
    second.map((node) => now.source(node)),
  ).map(([i, j]) => {
    const [removed, added] = [first[i ?? -1], second[j ?? -1]];
    if (removed && added) {
      return row([removed, added], (first = [], second = []) =>
        words(old.tokens(first), now.tokens(second)),
      );
    }
    return removed ? whole(old, 'del', removed) : whole(now, 'ins', added as TableRow);
  });
  return [tableOf(after, rows)];
}

interface Run {
  isChange: boolean;
  before: Token[];
  after: Token[];
}

/** Mark what changed in a line of text, by words. */
function words(before: Token[], after: Token[]): (Node | string)[] {
  let runs: Run[] = [];
  const add = (run: Run) => {
    const last = runs.at(-1);
    if (last?.isChange !== run.isChange) return void runs.push(run);
    last.before.push(...run.before);
    last.after.push(...run.after);
  };
  let [i, j] = [0, 0];
  for (const { added, removed, count } of diffArrays(before, after, { comparator: sameToken })) {
    add({
      isChange: added || removed,
      before: added ? [] : before.slice(i, (i += count)),
      after: removed ? [] : after.slice(j, (j += count)),
    });
  }

  // A lone space or comma between two changes only makes the result harder to read.
  const found = runs;
  runs = [];
  found.forEach((run, k) => {
    const isInside = k > 0 && k < found.length - 1;
    add({ ...run, isChange: run.isChange || (isInside && !run.after.some(isWord)) });
  });
  const kept = runs.filter((run) => !run.isChange).flatMap((run) => run.after.filter(isWord));
  const all = Math.max(before.filter(isWord).length, after.filter(isWord).length);
  if (kept.length < all * 0.25) runs = [{ isChange: true, before, after }];

  return runs.flatMap((run) => {
    if (!run.isChange) return inline(run.after);
    return [
      ...(run.before.length > 0 ? [h('del', {}, ...inline(run.before, true))] : []),
      ...(run.after.length > 0 ? [h('ins', {}, ...inline(run.after, true))] : []),
    ];
  });
}

const isWord = ({ text }: Token) => /[\p{L}\p{N}]/u.test(text);

function sameToken(a: Token, b: Token): boolean {
  if (a.text !== b.text || a.marks.length !== b.marks.length) return false;
  return a.marks.every((mark, i) => sameMark(mark, b.marks[i]));
}

function lines(before = '', after = ''): (Node | string)[] {
  // The last line gets an end, so that it is not different only because another one follows.
  const end = (text: string) => (text === '' ? '' : `${text}\n`);
  return diffLines(end(before), end(after)).map(({ added, removed, value }) => {
    if (!added && !removed) return value;
    return h(added ? 'ins' : 'del', {}, value);
  });
}
