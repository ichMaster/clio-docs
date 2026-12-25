// @vitest-environment jsdom
import { expect, test } from 'vitest';

import type { Review } from '../src/api';
import { blockOf, partsOf } from '../src/comments/review';
import { compare } from '../src/diff/compare';

const TEXT = '# Plan\n\nFirst.\n\n[a]: https://example.com\n\nSecond.\n\nThird.\n';

const review = (more: Partial<Review>) =>
  ({ current: TEXT, merged: null, conflicts: [], ...more }) as Review;
const places = (merged: string) =>
  partsOf(review({ merged })).parts.map(({ replaces, after }) => [replaces, after]);

test('changes have the numbers of the current text; a link definition has none', () => {
  const numbers = compare(TEXT, TEXT).map(({ replaces, after }) => [replaces, after]);
  expect(numbers).toEqual([[1, 0], [2, 1], [undefined, 2], [3, 2], [4, 3]]); // prettier-ignore
});

test.each([
  ['a changed block', TEXT.replace('Second', 'Another'), [[3, 2]]],
  ['a removed block', TEXT.replace('Second.\n\n', ''), [[3, 2]]],
  ['a new block', TEXT.replace('Third.', 'New.\n\nThird.'), [[undefined, 3]]],
  ['a new block at the start', `New.\n\n${TEXT}`, [[undefined, 0]]],
  ['a new block at the end', `${TEXT}\nNew.\n`, [[undefined, 4]]],
  [
    'two changes',
    TEXT.replace('First', 'A').replace('Third', 'B'),
    [
      [2, 1],
      [4, 3],
    ],
  ],
])('%s is shown at its place', (_, merged, expected) => {
  expect(places(merged)).toEqual(expected);
});

test('the card of a proposal stands beside the first changed block', () => {
  const at = (merged: string) => blockOf(partsOf(review({ merged })).parts);
  expect(at(TEXT.replace('Second', 'Another'))).toBe(3);
  expect(at(TEXT.replace('Third.', 'New.\n\nThird.'))).toBe(3);
  expect(at(`New.\n\n${TEXT}`)).toBe(1);
  expect(blockOf([])).toBe(1);
});

test('D0.3.5 a change elsewhere in the text does not count as another review', () => {
  const merged = TEXT.replace('Second', 'Another');
  const [first, elsewhere, above] = [
    review({ merged }),
    review({
      current: TEXT.replace('Third', 'The third'),
      merged: merged.replace('Third', 'The third'),
    }),
    review({ current: TEXT.replace('Second.', 'Second!'), merged }),
  ].map((one) => partsOf(one).signature);
  expect(elsewhere).toBe(first);
  expect(above).not.toBe(first);
});

test('D0.3.3 a conflict shows both texts and stands behind the block', () => {
  const conflicts = [{ block: 3, current: 'Second by the user.', proposed: 'Second by Tiro.' }];
  const { parts } = partsOf(review({ conflicts }));
  expect(parts.map(({ replaces, after }) => [replaces, after])).toEqual([[undefined, 3]]);
  const text = parts[0]?.show((change) => change.formatted()).map(({ textContent }) => textContent);
  expect(text?.join(' ')).toContain('disagree');
  expect(text?.join(' ')).toContain('the user');
  expect(text?.join(' ')).toContain('Tiro');
});
