// @vitest-environment jsdom
import { beforeEach, expect, test, vi } from 'vitest';

import { afterLastRequest, rememberLastRequest } from '../src/editor/lastRequest';

const answers = (...revisions: number[]) =>
  vi.fn(() => Promise.resolve({ draft_revision: revisions.shift() ?? NaN }));

beforeEach(() => {
  vi.useFakeTimers();
  sessionStorage.clear();
});

test('D0.2.6 a reloaded page waits for the last request of the closed one', async () => {
  rememberLastRequest(7, 3);
  const read = answers(3, 3, 4);
  const document = afterLastRequest(7, read);
  await vi.runAllTimersAsync();
  expect(await document).toEqual({ draft_revision: 4 });

  const again = answers(4);
  expect(await afterLastRequest(7, again)).toEqual({ draft_revision: 4 });
  expect(again).toHaveBeenCalledOnce();
});

test('another document is opened without waiting', async () => {
  rememberLastRequest(7, 3);
  const read = answers(3);
  expect(await afterLastRequest(8, read)).toEqual({ draft_revision: 3 });
  expect(read).toHaveBeenCalledOnce();
});

test('a last request that never arrived does not keep the document closed', async () => {
  rememberLastRequest(7, 3);
  const start = Date.now();
  const document = afterLastRequest(7, () => Promise.resolve({ draft_revision: 3 }));
  await vi.runAllTimersAsync();
  expect(await document).toEqual({ draft_revision: 3 });
  expect(Date.now() - start).toBeLessThan(4_000);
});
