// @vitest-environment jsdom
import { afterEach, beforeEach, describe, expect, test, vi } from 'vitest';

import { ApiFailure, type DocumentText, type Draft, type LastDraft } from '../src/api';
import { Saver, Savers } from '../src/editor/saver';

const opened: DocumentText = {
  id: 1,
  name: 'Concept',
  folder_id: null,
  text: 'one',
  draft_revision: 1,
  current_version_id: 1,
};

/** The server's rules for drafts, with a connection that can be cut. */
class Server {
  text = opened.text;
  revision = opened.draft_revision;
  versions = [{ text: opened.text, reason: 'created' }];
  requests = 0;
  failure: string | undefined;
  /** Requests wait here until they are let through. */
  gate: Promise<void> | undefined;
  /** Answers wait here: the server has read the request, and the browser does not know it yet. */
  answers: Promise<void> | undefined;

  readonly saveDraft = async (_id: number, draft: Draft) => {
    await this.receive();
    this.change(draft);
    return this.state();
  };

  readonly saveVersion = async (_id: number, reason: string, draft?: LastDraft) => {
    await this.receive();
    if (draft) this.change(draft);
    if (this.versions.at(-1)?.text !== this.text) this.versions.push({ text: this.text, reason });
    return this.state();
  };

  get document(): DocumentText {
    return { ...opened, text: this.text, draft_revision: this.revision };
  }

  private async receive() {
    this.requests++;
    await this.gate;
    if (this.failure) throw new ApiFailure(this.failure);
  }

  change({ text, draft_revision, previous_text }: LastDraft) {
    if (text === this.text) return;
    if (draft_revision !== this.revision && previous_text !== this.text) {
      throw new ApiFailure('document_changed', { document: this.document });
    }
    this.text = text;
    this.revision++;
  }

  private async state() {
    const state = { draft_revision: this.revision, current_version_id: this.versions.length };
    await this.answers;
    return state;
  }
}

let server: Server;
let saver: Saver;
let text: string;

function type(newText: string) {
  text = newText;
  saver.edited();
}

beforeEach(() => {
  vi.useFakeTimers();
  server = new Server();
  saver = new Saver(opened, server, () => {});
  text = opened.text;
  saver.open(() => text);
});
afterEach(() => {
  vi.useRealTimers();
});

describe('autosave', () => {
  test('sends the text after a pause in typing', async () => {
    type('one t');
    await vi.advanceTimersByTimeAsync(900);
    type('one two');
    expect(saver.state.kind).toBe('saving');
    await vi.advanceTimersByTimeAsync(900);
    expect(server.requests).toBe(0);
    await vi.advanceTimersByTimeAsync(200);
    expect(server.text).toBe('one two');
    expect(server.requests).toBe(1);
    expect(saver.state.kind).toBe('saved');
  });

  test('does not wait for a pause longer than five seconds', async () => {
    for (let i = 0; i < 12; i++) {
      type(`one ${i}`);
      await vi.advanceTimersByTimeAsync(500);
    }
    expect(server.requests).toBe(1);
  });

  test('D0.2.1 sends nothing when the text did not change', async () => {
    type('two');
    type('one');
    await vi.advanceTimersByTimeAsync(2_000);
    saver.leave();
    await vi.runAllTimersAsync();
    expect(server.requests).toBe(0);
    expect(saver.state.kind).toBe('saved');
  });

  test('has one request on its way, and the next one sends what was typed meanwhile', async () => {
    let open = () => {};
    server.gate = new Promise((resolve) => (open = resolve));
    type('two');
    await vi.advanceTimersByTimeAsync(1_000);
    type('three');
    await vi.advanceTimersByTimeAsync(3_000);
    expect(server.requests).toBe(1);
    open();
    await vi.advanceTimersByTimeAsync(0);
    expect(server.text).toBe('three');
    expect(server.requests).toBe(2);
    expect(saver.state.kind).toBe('saved');
  });
});

describe('without a connection', () => {
  beforeEach(() => {
    server.failure = 'no_answer';
    type('two');
  });

  test('D0.2.4 a returning connection that is not ready yet is tried again soon', async () => {
    await vi.advanceTimersByTimeAsync(60_000);
    saver.reconnected(); // the browser says so a moment before requests work again
    await vi.advanceTimersByTimeAsync(500);
    expect(saver.state.kind).toBe('failed');
    server.failure = undefined;
    await vi.advanceTimersByTimeAsync(2_000);
    expect(saver.state.kind).toBe('saved');
    expect(server.text).toBe('two');
  });

  test('D0.2.4 the text is sent again until the server takes it', async () => {
    await vi.advanceTimersByTimeAsync(1_000);
    expect(saver.state).toEqual({ kind: 'failed', code: 'no_answer' });
    type('three');
    await vi.advanceTimersByTimeAsync(60_000);
    expect(server.requests).toBeGreaterThan(4);
    expect(server.requests).toBeLessThan(9);
    server.failure = undefined;
    await vi.advanceTimersByTimeAsync(15_000);
    expect(server.text).toBe('three');
    expect(saver.state.kind).toBe('saved');
  });

  test('D0.2.4 text typed before the document was left is saved later', async () => {
    saver.leave();
    text = 'another document';
    await vi.advanceTimersByTimeAsync(5_000);
    expect(saver.isPending).toBe(true);
    server.failure = undefined;
    await vi.runAllTimersAsync();
    expect(server.versions).toEqual([
      { text: 'one', reason: 'created' },
      { text: 'two', reason: 'left' },
    ]);
  });

  test('a request that was refused is not repeated, but the text is kept', async () => {
    server.failure = 'not_found';
    await vi.advanceTimersByTimeAsync(60_000);
    expect(server.requests).toBe(1);
    expect(saver.isAtRisk).toBe(true);
    expect(saver.text()).toBe('two');
  });
});

describe('versions', () => {
  test('D0.2.6 Cmd+S creates a version at once', async () => {
    type('two');
    await saver.save('saved');
    await saver.save('saved');
    expect(server.versions.map(({ reason }) => reason)).toEqual(['created', 'saved']);
  });

  test('D0.2.6 leaving creates a version of what was saved before', async () => {
    type('two');
    await vi.advanceTimersByTimeAsync(1_000);
    expect(server.versions).toHaveLength(1);
    saver.leave();
    await vi.runAllTimersAsync();
    expect(server.versions.at(-1)).toEqual({ text: 'two', reason: 'left' });
  });

  test('D0.2.6 closing the browser sends the last text in one request', async () => {
    type('two');
    saver.closing();
    await vi.advanceTimersByTimeAsync(0);
    expect(server.versions.at(-1)).toEqual({ text: 'two', reason: 'left' });
    expect(server.requests).toBe(1);
  });

  describe('when the browser is closed during a request', () => {
    /** The server reads the running request before the last one, after it, or never. */
    async function close(last: string, running: 'before' | 'after' | 'never') {
      let arrive = () => {};
      const wait = new Promise<void>((resolve) => (arrive = resolve));
      if (running === 'before') server.answers = wait;
      else server.gate = wait;
      void saver.save(saver.isPending ? undefined : 'saved');
      await vi.advanceTimersByTimeAsync(0);
      [server.gate, server.answers] = [undefined, undefined];
      type(last);
      saver.closing();
      if (running === 'after') arrive();
      await vi.advanceTimersByTimeAsync(0);
    }

    test.each(['before', 'after', 'never'] as const)(
      'the last words are saved if the server reads that request %s the last one',
      async (running) => {
        type('two');
        await close('two LAST', running);
        expect(server.text).toBe('two LAST');
        expect(server.versions.at(-1)).toEqual({ text: 'two LAST', reason: 'left' });
      },
    );

    test('also if that request carried no text', async () => {
      type('two');
      await vi.advanceTimersByTimeAsync(1_000);
      await close('two LAST', 'never');
      expect(server.text).toBe('two LAST');
    });

    test('also if the user went back to the text before', async () => {
      type('two');
      await close('one', 'before');
      expect(server.text).toBe('one');
    });

    test('the text of another device is not overwritten', async () => {
      type('two');
      server.change({ text: 'other', draft_revision: 1 });
      await close('two LAST', 'never');
      expect(server.text).toBe('other');
    });
  });

  test('the user is warned only when the text is too long for the last request', () => {
    type('two');
    expect(saver.isAtRisk).toBe(false);
    type('й'.repeat(40_000));
    expect(saver.isAtRisk).toBe(true);
  });

  test('a request on its way makes the last one longer', async () => {
    server.gate = new Promise(() => {});
    type('a'.repeat(40_000));
    await vi.advanceTimersByTimeAsync(1_000);
    expect(saver.isAtRisk).toBe(false);
    type('b'.repeat(40_000));
    expect(saver.isAtRisk).toBe(true);
  });
});

describe('D0.2.5 after a change on another device', () => {
  beforeEach(async () => {
    server.change({ text: 'other', draft_revision: 1 });
    type('mine');
    await vi.advanceTimersByTimeAsync(1_000);
  });

  test('the newer text stays and both are offered', () => {
    expect(server.text).toBe('other');
    expect(saver.state).toMatchObject({ kind: 'conflict', mine: 'mine', other: { text: 'other' } });
  });

  test('keeping my text puts the other one into the history', async () => {
    await saver.keepMine();
    expect(server.text).toBe('mine');
    expect(server.versions.at(-1)).toEqual({ text: 'other', reason: 'conflict' });
    expect(saver.state.kind).toBe('saved');
  });

  test('what was typed while the request was on its way belongs to my text', async () => {
    saver.keepOther();
    saver.open(() => text);
    server.change({ text: 'other again', draft_revision: server.revision });
    let answer = () => {};
    server.gate = new Promise((resolve) => (answer = resolve));
    type('first');
    await vi.advanceTimersByTimeAsync(1_000);
    type('first SECOND');
    answer();
    await vi.advanceTimersByTimeAsync(0);
    expect(saver.state).toMatchObject({ kind: 'conflict', mine: 'first SECOND' });
    await saver.keepMine();
    expect(server.text).toBe('first SECOND');
  });

  test('a third text leads to the question again', async () => {
    server.change({ text: 'third', draft_revision: 2 });
    await saver.keepMine();
    expect(server.text).toBe('third');
    expect(saver.state).toMatchObject({ kind: 'conflict', mine: 'mine', other: { text: 'third' } });
  });

  test('keeping the other text sends nothing', async () => {
    const { requests } = server;
    saver.keepOther();
    expect(saver.text()).toBe('other');
    saver.leave();
    await vi.runAllTimersAsync();
    expect(server.requests).toBe(requests);
  });

  test('without a connection the question stays', async () => {
    server.failure = 'no_answer';
    await expect(saver.keepMine()).rejects.toThrow('no_answer');
    expect(saver.state.kind).toBe('conflict');
    expect(saver.isAtRisk).toBe(true);
  });
});

test('D0.2.4 a document that is opened again shows the text that is not saved yet', async () => {
  const savers = new Savers(server, () => {});
  saver = savers.open(opened);
  saver.open(() => text);
  server.failure = 'no_answer';
  type('two');
  saver.leave();
  await savers.settled(1);
  expect(savers.open(server.document).text()).toBe('two');
  server.failure = undefined;
  await savers.settled(1);
  expect(savers.open(server.document).text()).toBe('two');
  expect(server.text).toBe('two');
});
