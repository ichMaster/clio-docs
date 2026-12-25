import { expect, test } from 'vitest';

import { oneAtATime } from '../src/oneAtATime';

test('calls during a run lead to one more run after it', async () => {
  const ends: (() => void)[] = [];
  const run = oneAtATime(() => new Promise((end) => ends.push(end)));
  const first = run();
  await Promise.resolve();
  expect(ends).toHaveLength(1);
  const others = [run(), run()];
  expect(ends).toHaveLength(1);

  ends[0]?.();
  await expect.poll(() => ends.length).toBe(2);
  ends[1]?.();
  await Promise.all([first, ...others]);
  expect(ends).toHaveLength(2);
});

test('a run that failed does not stop the next one', async () => {
  let runs = 0;
  const run = oneAtATime(() => (++runs === 1 ? Promise.reject(new Error('x')) : Promise.resolve()));
  await expect(run()).rejects.toThrow('x');
  await run();
  expect(runs).toBe(2);
});
