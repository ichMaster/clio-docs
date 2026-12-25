import type { Node } from '@milkdown/kit/prose/model';
import { diffArrays } from 'diff';

/** To compare two blocks that have little in common takes long, and says nothing. */
const MANY_CHANGES = 2000;

/**
 * Where a place in a block is after the block was changed. The words around it decide, so it stays
 * in its list item, table cell or sentence when something before it was changed.
 */
export function follow(before: Node, after: Node, place: number): number {
  const changes = diffArrays(piecesOf(before), piecesOf(after), { maxEditLength: MANY_CHANGES });
  const last = after.nodeSize - 1;
  let [old, now] = [0, 0];
  let removed = 0; // the size of what was removed directly before
  for (const { value, added, removed: isRemoved } of changes ?? []) {
    const size = value.reduce((sum, piece) => sum + sizeOf(piece), 0);
    if (isRemoved) {
      removed = size;
    } else if (added) {
      if (place < old + removed) return Math.min(now + Math.min(place - old, size), last);
      [old, now, removed] = [old + removed, now + size, 0];
    } else {
      if (place < old + removed) return Math.min(now, last);
      old += removed;
      removed = 0;
      // A place between two pieces belongs to the one before it, where the user was typing.
      if (place <= old + size) return Math.min(now + place - old, last);
      [old, now] = [old + size, now + size];
    }
  }
  return Math.min(place, last);
}

/** A word, the space between two, or the beginning or the end of an element. */
type Piece = string;
const MARK = '\0';

const sizeOf = (piece: Piece) => (piece.startsWith(MARK) ? 1 : piece.length);

function piecesOf(node: Node): Piece[] {
  if (node.isText) return node.text?.match(/\s+|\S+/g) ?? [];
  if (node.isLeaf) return [`${MARK}${node.type.name}`];
  const name = `${MARK}${node.type.name}`;
  return [name, ...node.children.flatMap(piecesOf), `${name} end`];
}
