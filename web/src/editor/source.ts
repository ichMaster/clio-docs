import { diffArrays } from 'diff';

/** A text cut into parts. `gaps[i]` stands before `parts[i]`, the last gap after the last part. */
export interface Parts {
  parts: string[];
  gaps: string[];
}

export function cut(text: string, spans: { start: number; end: number }[]): Parts {
  const gaps: string[] = [];
  let position = 0;
  for (const { start, end } of spans) {
    gaps.push(text.slice(position, start));
    position = end;
  }
  gaps.push(text.slice(position));
  return { parts: spans.map(({ start, end }) => text.slice(start, end)), gaps };
}

/** The share of common words from which two blocks are taken for one block before and after an edit. */
const ALIKE = 0.3;

/** For every new block, the old one it came from. Old blocks are used at most once, in order. */
export function origins(before: string[], after: string[]): (number | undefined)[] {
  const result: (number | undefined)[] = [];
  let old = 0;
  let removed = 0;
  for (const change of diffArrays(before, after)) {
    if (change.removed) {
      removed = change.count;
      continue;
    }
    if (change.added) {
      for (const match of pair(before.slice(old, old + removed), change.value)) {
        result.push(match === undefined ? undefined : old + match);
      }
    }
    old += removed;
    removed = 0;
    if (!change.added) for (let i = 0; i < change.count; i++) result.push(old++);
  }
  return result;
}

/** Match the blocks of one changed place by their words, or one by one if there are as many. */
function pair(before: string[], after: string[]): (number | undefined)[] {
  const score = (i: number, j: number) => similarity(before[i] ?? '', after[j] ?? '');
  const inOrder = after.map((_, i) => i);
  const isOneByOne = before.length === after.length;
  // To compare every block with every other one takes long in a long text.
  if (isOneByOne && (after.length > 30 || inOrder.every((i) => score(i, i) > ALIKE))) {
    return inOrder;
  }
  let next = 0;
  const similar = after.map((_, j) => {
    let best: number | undefined;
    let bestScore = ALIKE;
    for (let i = next; i < before.length; i++) {
      if (score(i, j) > bestScore) [best, bestScore] = [i, score(i, j)];
    }
    if (best !== undefined) next = best + 1;
    return best;
  });
  const total = (pairs: (number | undefined)[]) =>
    pairs.reduce<number>((sum, i, j) => sum + (i === undefined ? 0 : score(i, j)), 0);
  return isOneByOne && total(inOrder) >= total(similar) ? inOrder : similar;
}

/** The share of common words, from 0 to 1. */
function similarity(a: string, b: string): number {
  const words = (text: string) => text.toLowerCase().match(/[\p{L}\p{N}]+/gu) ?? [];
  const [first, second] = [words(a), words(b)];
  const counts = new Map<string, number>();
  for (const word of first) counts.set(word, (counts.get(word) ?? 0) + 1);
  let common = 0;
  for (const word of second) {
    const count = counts.get(word) ?? 0;
    if (count > 0) common += 1;
    counts.set(word, count - 1);
  }
  return first.length + second.length === 0 ? 0 : (2 * common) / (first.length + second.length);
}

const LINES = /[^\n]*\n|[^\n]+$/g;
const WORDS = /\s+|\S+/g;

/**
 * Write an edited block with as much of its source text as possible.
 *
 * `before` and `after` are what the editor writes for the block before and after the edit. This is
 * a three-way merge: where the edit changed nothing, the source text is taken, first by lines and
 * then, in the lines the edit did change, by words.
 */
export function carry(source: string, before: string, after: string, newline: string): string {
  if (before === after) return source;
  const isIndentedCode = before.startsWith('```') && !/^ {0,3}[`~]/.test(source);
  if (isIndentedCode) return after.replaceAll('\n', newline); // it becomes a fenced one
  const lines = [source.replaceAll('\r\n', '\n'), before, after].map((text) => text + '\n');
  const merged = merge(...(lines as [string, string, string]), [LINES, WORDS]);
  return merged.replace(/\n$/, '').replaceAll('\n', newline);
}

function merge(source: string, before: string, after: string, [split, ...finer]: RegExp[]): string {
  if (after === before) return source;
  if (source === before || !split) return after;
  const [ours, base, theirs] = [source, before, after].map((text) => text.match(split) ?? []);
  const changes = [
    ...changesOf(base ?? [], ours ?? []).map((change) => ({ ...change, isEdit: false })),
    ...changesOf(base ?? [], theirs ?? []).map((change) => ({ ...change, isEdit: true })),
  ].sort((a, b) => a.start - b.start || a.end - b.end);

  let result = '';
  let place = 0;
  while (changes.length > 0) {
    // Changes that overlap belong together; those that only touch do not.
    const together = changes.splice(0, 1);
    const start = together[0]?.start ?? 0;
    let end = together[0]?.end ?? 0;
    for (let next = changes[0]; next; next = changes[0]) {
      if (next.start >= end && !(next.end === start && end === start)) break;
      together.push(...changes.splice(0, 1));
      end = Math.max(end, next.end);
    }
    const side = (isEdit: boolean) => {
      let text = '';
      let from = start;
      for (const change of together.filter((one) => one.isEdit === isEdit)) {
        text += base?.slice(from, change.start).join('') + change.text;
        from = change.end;
      }
      return text + base?.slice(from, end).join('');
    };
    const common = base?.slice(start, end).join('') ?? '';
    result += base?.slice(place, start).join('') + merge(side(false), common, side(true), finer);
    place = end;
  }
  return result + base?.slice(place).join('');
}

/**
 * What has to be replaced in one list of parts to get the other.
 *
 * Lines that differ only in their marks or spaces are paired, so that `1. text` in the source is
 * found again as `3. text` in what the editor writes.
 */
function changesOf(from: string[], to: string[]): { start: number; end: number; text: string }[] {
  const changes: { start: number; end: number; text: string }[] = [];
  let [place, other] = [0, 0];
  let last: (typeof changes)[number] | undefined;
  for (const { added, removed, count } of diffArrays(from.map(essence), to.map(essence))) {
    if (!added && !removed) {
      last = undefined;
      for (let i = 0; i < count; i++, place++, other++) {
        const text = to[other] ?? '';
        if (text !== from[place]) changes.push({ start: place, end: place + 1, text });
      }
      continue;
    }
    const parts = to.slice(other, other + (added ? count : 0));
    const space = parts.at(-1);
    if (!last && space?.trim() === '' && space === from[place - 1]) {
      // A word that is typed at the end of a table cell comes before the padding, not after it.
      changes.push((last = { start: place - 1, end: place - 1, text: '' }));
      parts.unshift(...parts.splice(-1));
    } else if (!last) changes.push((last = { start: place, end: place, text: '' }));
    if (removed) last.end = place += count;
    last.text += parts.join('');
    other += parts.length;
  }
  return changes;
}

function essence(part: string): string {
  if (!part.endsWith('\n')) return part;
  return part
    .replace(/^\s*(?:[-*+]|\d+[.)])\s/, '')
    .replace(/\s+/g, '')
    .replace(/-+/g, '-');
}

export interface WrittenBlock {
  text: string;
  /** The number of the source block it came from. */
  origin: number | undefined;
}

const MARK = /^ {0,3}(?:([-*+])|\d{1,9}([.)]))(?=\s|$)/;

/**
 * Give an edited list other marks when it stands beside a list with the same ones. In Markdown the
 * two would be one list. `written` is what the editor writes for the blocks: it tells a list from a
 * line such as `* * *`.
 */
export function partLists<Block extends WrittenBlock & { isEdited: boolean }>(
  blocks: Block[],
  written: string[],
): Block[] {
  const result = [...blocks];
  const markOf = (i: number) => {
    if (!MARK.test(written[i] ?? '')) return undefined;
    const [, bullet, delimiter] = MARK.exec(result[i]?.text ?? '') ?? [];
    return bullet ?? delimiter;
  };
  blocks.forEach((_, i) => {
    const mark = markOf(i);
    if (mark === undefined || mark !== markOf(i - 1)) return;
    const place = blocks[i]?.isEdited ? i : i - 1;
    const block = result[place];
    if (!block?.isEdited) return;
    const beside = [markOf(place - 1), markOf(place + 1)];
    const marks = ['.', ')'].includes(mark) ? ['.', ')'] : ['-', '*', '+'];
    const free = marks.find((other) => !beside.includes(other));
    if (free) result[place] = { ...block, text: withMark(block.text, free) };
  });
  return result;
}

/** Only the marks of the list itself: those of a list inside an item are further to the right. */
function withMark(list: string, mark: string): string {
  const indent = /^ */.exec(list)?.[0] ?? '';
  const marks = new RegExp(`^${indent}(?:[-*+]|(\\d{1,9})[.)])(?=\\s|$)`, 'gm');
  return list.replace(marks, (_, number = '') => `${indent}${number}${mark}`);
}

/** Put the blocks of a document together. Link definitions stay, whatever happens around them. */
export function join(blocks: WrittenBlock[], gaps: string[], newline: string): string {
  const empty = newline + newline;
  let result = '';
  let next = 0; // the source block that would stand here if nothing had been changed
  let follows = true; // the text so far ends where the gap before that block begins
  const skip = (to: number) => {
    const kept = gaps
      .slice(next, to)
      .map((gap) => gap.trim())
      .filter((gap) => gap !== '');
    return kept.join(empty);
  };
  for (const { text, origin } of blocks) {
    if (origin !== undefined && origin === next && follows) {
      result += gaps[origin] ?? '';
    } else if (origin === undefined) {
      if (result !== '') result += empty;
    } else {
      const kept = skip(origin + 1);
      if (result !== '') result += empty;
      if (kept !== '') result += kept + empty;
    }
    result += text;
    follows = origin !== undefined;
    if (origin !== undefined) next = origin + 1;
  }
  const last = gaps.at(-1) ?? '';
  if (follows && next === gaps.length - 1) return result + last;
  const kept = skip(gaps.length);
  if (result !== '' && kept !== '') result += empty;
  result += kept;
  const endsWithNewline = gaps.length === 1 || /\n[ \t]*$/.test(last);
  return result !== '' && endsWithNewline ? result + newline : result;
}
