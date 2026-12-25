// @vitest-environment jsdom
import { afterEach, beforeEach, expect, test, vi } from 'vitest';

import { type Change, LiveUpdates } from '../src/events';

class Source extends EventTarget {
  static readonly CLOSED = 2;
  static all: Source[] = [];
  readyState = 1;

  constructor(readonly address: string) {
    super();
    Source.all.push(this);
  }

  close(): void {
    this.readyState = 2;
  }

  send(name: string, data: object): void {
    this.dispatchEvent(new MessageEvent(name, { data: JSON.stringify(data) }));
  }

  /** The server refused the connection; after a lost one the browser tries again by itself. */
  refuse(): void {
    this.readyState = 2;
    this.dispatchEvent(new Event('error'));
  }
}

let changes: Change[];
let isSignedIn: boolean;
let live: LiveUpdates;

beforeEach(() => {
  vi.useFakeTimers();
  vi.stubGlobal('EventSource', Source);
  Source.all = [];
  changes = [];
  isSignedIn = true;
  live = new LiveUpdates(
    (change) => changes.push(change),
    () => Promise.resolve(isSignedIn),
  );
});

afterEach(() => {
  live.stop();
  vi.restoreAllMocks();
  vi.useRealTimers();
  vi.unstubAllGlobals();
});

const open = () => Source.all.filter(({ readyState }) => readyState !== 2).length;

function look(state: 'hidden' | 'visible'): void {
  vi.spyOn(document, 'visibilityState', 'get').mockReturnValue(state);
  document.dispatchEvent(new Event('visibilitychange'));
}

test('events arrive with their names', () => {
  live.start();
  live.start();
  expect(Source.all.map(({ address }) => address)).toEqual(['/api/events']);
  Source.all[0]?.send('ready', {});
  Source.all[0]?.send('comment.changed', { document_id: 1, comment_id: 2 });
  expect(changes).toEqual([
    { name: 'ready' },
    { name: 'comment.changed', document_id: 1, comment_id: 2 },
  ]);
});

test('D0.3.9 a refused connection is opened again after a pause', async () => {
  live.start();
  Source.all[0]?.refuse();
  expect(open()).toBe(0);
  await vi.advanceTimersByTimeAsync(5_000);
  expect(open()).toBe(1);
});

test('D0.3.9 without a session it is not opened again before the user signs in', async () => {
  live.start();
  isSignedIn = false;
  Source.all[0]?.refuse();
  await vi.advanceTimersByTimeAsync(60_000);
  expect(open()).toBe(0);
  live.start();
  expect(open()).toBe(1);
});

test('D0.3.9 only a page that is on the screen has a connection', async () => {
  // Over HTTP/1.1 a browser opens six connections to one address, for all its pages together.
  look('hidden');
  live.start();
  window.dispatchEvent(new Event('online'));
  expect(open()).toBe(0);
  look('visible');
  expect(open()).toBe(1);
  look('hidden');
  expect(open()).toBe(0);
  look('visible');
  expect(open()).toBe(1);

  Source.all.at(-1)?.refuse();
  look('hidden');
  await vi.advanceTimersByTimeAsync(60_000);
  expect(open()).toBe(0);
  live.stop();
  look('visible');
  expect(open()).toBe(0);
});

test('D0.3.9 the connection is made anew when the network returns', () => {
  live.start();
  window.dispatchEvent(new Event('online'));
  expect(Source.all).toHaveLength(2);
  expect(open()).toBe(1);
});

test('after signing out nothing opens the connection', async () => {
  live.start();
  Source.all[0]?.refuse();
  live.stop();
  window.dispatchEvent(new Event('online'));
  await vi.advanceTimersByTimeAsync(60_000);
  expect(open()).toBe(0);
});
