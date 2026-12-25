import type { Node } from '@milkdown/kit/prose/model';
import { type EditorState, Selection, type Transaction } from '@milkdown/kit/prose/state';

import { follow } from './follow';
import { origins } from './source';

/** Set by `exchange`: where the blocks began that are not in the new text any more. */
export const REMOVED = 'removed blocks';

interface Block {
  node: Node;
  text: string;
  from: number;
  to: number;
}

/**
 * Make the document the same as `next`, block by block. The cursor and everything that is shown at
 * the other blocks keep their places, and so do the empty paragraphs that exist only in the editor.
 *
 * `write` gives the Markdown of a block, and nothing for such an empty paragraph.
 */
export function exchange(
  state: EditorState,
  next: Node,
  write: (node: Node) => string,
): Transaction {
  const { tr, selection } = state;
  const blocks = (doc: Node) => {
    const result: Block[] = [];
    doc.forEach((node, from) => {
      const text = write(node);
      if (text !== '') result.push({ node, text, from, to: from + node.nodeSize });
    });
    return result;
  };
  const [old, now] = [blocks(state.doc), blocks(next)];
  const from = origins(
    old.map(({ text }) => text),
    now.map(({ text }) => text),
  );
  const start = ({ from }: Block) => tr.mapping.map(from);
  const end = ({ to }: Block) => tr.mapping.map(to, -1);

  let cursor: number | undefined;
  const removed: number[] = [];
  let place = 0; // the end of the last old block that stays
  let first = 0; // the number of the next old block
  let added: Node[] = [];
  /** The old blocks before this number are gone, and the added ones are in their place. */
  const goTo = (number: number) => {
    const gone = old.slice(first, number);
    const [one, last] = [gone[0], gone.at(-1)];
    if (one && last && added.length > 0) tr.replaceWith(start(one), end(last), added);
    else if (added.length > 0) tr.insert(tr.mapping.map(place), added);
    else for (const block of gone) tr.delete(start(block), end(block));
    removed.push(...gone.map((block) => block.from));
    added = [];
  };
  now.forEach(({ node, text }, i) => {
    const origin = from[i];
    const block = old[origin ?? -1];
    if (origin === undefined || !block) return added.push(node);
    goTo(origin);
    [place, first] = [block.to, origin + 1];
    if (block.text === text) return;
    const at = start(block);
    tr.replaceWith(at, end(block), node);
    const offset = selection.head - block.from;
    if (offset >= 0 && offset < block.node.nodeSize) {
      cursor = at + follow(block.node, node, offset);
    }
  });
  goTo(old.length);
  // The cursor in a block that was changed too stays in this block.
  if (cursor !== undefined) tr.setSelection(Selection.near(tr.doc.resolve(cursor), -1));

  // Front matter can only be the first block, so not every document can be made step by step.
  const result = blocks(tr.doc);
  const isSame = result.length === now.length && result.every((b, i) => b.text === now[i]?.text);
  if (isSame) return tr.setMeta(REMOVED, removed);
  const { doc } = state;
  return state.tr.replaceWith(0, doc.content.size, next.content).setMeta(
    REMOVED,
    old.map((block) => block.from),
  );
}
