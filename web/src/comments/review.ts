import type { Review } from '../api';
import { type Change, compare } from '../diff/compare';
import { legend, type Show } from '../diff/view';
import { h } from '../dom';
import type { Insert } from '../editor/open';

/**
 * How long the changes of a proposal have to be on the screen before the user can decide about it.
 * “Accept” appears where “Review” was, so the second click of a double click would press it.
 */
export const SETTLE = 600; // milliseconds

/** A place in the current text that a proposal changes, or where it disagrees with the text. */
export interface Part extends Pick<Insert, 'replaces' | 'after'> {
  show(how: Show): HTMLElement[];
}

/** What a proposal does to the current text. */
export interface Parts {
  parts: Part[];
  /** Equal for two reviews that look the same to the user. */
  signature: string;
}

export function partsOf(review: Review): Parts {
  if (review.merged !== null) {
    const changes = compare(review.current, review.merged).filter(({ isChanged }) => isChanged);
    return {
      parts: changes.map((change) => ({
        replaces: change.replaces,
        after: change.after,
        show: (how) => how(change),
      })),
      signature: JSON.stringify(changes.map(contents)),
    };
  }
  return {
    parts: review.conflicts.map(({ block, current, proposed }) => ({
      replaces: undefined,
      after: block,
      show: (how) => [
        h('p', {}, 'The text and the proposal disagree here:'),
        ...compare(current, proposed).flatMap(how),
        legend({ before: 'the current text', after: 'the proposal' }),
      ],
    })),
    signature: JSON.stringify(review.conflicts),
  };
}

/** The number of the block that a card for these parts stands beside. */
export function blockOf([first]: Part[]): number {
  return first?.replaces ?? Math.max(1, first?.after ?? 1);
}

const contents = ({ replaces, after, before, now }: Change) => [replaces, after, before, now];
