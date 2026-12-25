import type { Root } from 'mdast';

/** A top-level Markdown element as whole lines: `text.slice(start, end)`, without the last line end. */
export interface Block {
  kind: string;
  /** Counted from 1. */
  firstLine: number;
  lastLine: number;
  start: number;
  end: number;
}

/** The numbered blocks of a text. The server finds the same ones: server/services/blocks.py. */
export function blocksOf(text: string, tree: Root): Block[] {
  // Link definitions have no number: they are not shown, so nobody can comment on them.
  return elementsOf(text, tree).filter(({ kind }) => kind !== 'definition');
}

/** All top-level elements of a text, with link definitions. */
export function elementsOf(text: string, tree: Root): Block[] {
  const starts = [0];
  const ends: number[] = [];
  for (const match of text.matchAll(/\r\n|\n|\r/g)) {
    ends.push(match.index);
    starts.push(match.index + match[0].length);
  }
  ends.push(text.length);
  const line = (number: number) => text.slice(starts[number - 1], ends[number - 1]);

  return tree.children.map(({ type, position }) => {
    const firstLine = position?.start.line ?? 1;
    let lastLine = position?.end.line ?? firstLine;
    if (position?.end.column === 1 && lastLine > firstLine) lastLine--;
    // An unclosed code block runs to the end of the text, empty lines included.
    while (lastLine > firstLine && /^[ \t]*$/.test(line(lastLine))) lastLine--;
    const [start, end] = [starts[firstLine - 1] ?? 0, ends[lastLine - 1] ?? 0];
    return { kind: type, firstLine, lastLine, start, end };
  });
}
