import { type api, ApiFailure, type DocumentText, type LastDraft } from '../api';
import { rememberLastRequest } from './lastRequest';

export type SaveState =
  | { kind: 'saved' | 'saving' }
  /** The server did not take the text. Except for `REFUSED`, it is sent again by itself. */
  | { kind: 'failed'; code: string }
  /** The text was changed on another device since it was read here. */
  | { kind: 'conflict'; mine: string; other: DocumentText };

type Requests = Pick<typeof api, 'saveDraft' | 'saveVersion'>;

const PAUSE = 1_000; // without typing, before the text is sent
const LONGEST_WAIT = 5_000; // while the user types without a pause
const RETRIES = [2_000, 4_000, 8_000, 15_000];
/** Sending the same text again would not help. */
const REFUSED = ['not_signed_in', 'not_found', 'invalid_request', 'wrong_origin'];
/** A browser sends at most 64 KB from a page that is being closed. */
const LAST_REQUEST = 60_000;

/**
 * Saves the text of one document. It lives longer than the page of the document, so that text typed
 * without a connection is still saved after the user has gone to another page.
 */
export class Saver {
  readonly id: number;
  readonly name: string;
  state: SaveState = { kind: 'saved' };
  /** Called when the state changes, while the document is open. */
  watch: (() => void) | undefined;

  /** The draft on the server, as far as it is known here. */
  private draft: { text: string; revision: number };
  /** Reads the open editor. */
  private read: (() => string) | undefined;
  /** The text while no editor is open. */
  private kept: string;
  /** Whether the draft was changed from here and is not in the history yet. */
  private needsVersion = false;
  private version: 'saved' | 'left' | undefined;
  private running: Promise<void> | undefined;
  /** The text in the request that is on its way. */
  private sending: string | undefined;
  private isAsked = false;
  private timer: ReturnType<typeof setTimeout> | undefined;
  private waitsSince: number | undefined;
  private failures = 0;

  constructor(
    document: DocumentText,
    private readonly requests: Requests,
    private readonly changed: (saver: Saver) => void,
  ) {
    this.id = document.id;
    this.name = document.name;
    this.draft = { text: document.text, revision: document.draft_revision };
    this.kept = document.text;
  }

  get revision(): number {
    return this.draft.revision;
  }

  text(): string {
    return this.read ? this.read() : this.kept;
  }

  /** Whether the text exists only here. */
  get isPending(): boolean {
    return this.state.kind !== 'saved' || this.running !== undefined;
  }

  open(read: () => string): void {
    this.read = read;
  }

  /** Close the editor. */
  close(): void {
    this.kept = this.text();
    this.read = undefined;
  }

  /** Take over the text of the server. */
  replace(document: DocumentText): void {
    this.close();
    this.kept = document.text;
    this.draft = { text: document.text, revision: document.draft_revision };
    this.needsVersion = false;
    this.show({ kind: 'saved' });
  }

  edited(): void {
    if (!this.read || this.state.kind === 'conflict') return;
    if (this.state.kind === 'saved') this.show({ kind: 'saving' });
    if (this.state.kind === 'failed' && this.timer !== undefined) return; // it is sent again anyway
    const now = Date.now();
    this.waitsSince ??= now;
    this.wait(Math.max(0, Math.min(PAUSE, this.waitsSince + LONGEST_WAIT - now)));
  }

  /**
   * Send the text now and, if asked for, make a version of it. Says whether everything is saved.
   * There is never more than one request on its way, because each needs the revision of the last.
   */
  async save(version?: 'saved' | 'left'): Promise<boolean> {
    this.version = version ?? this.version;
    this.isAsked = true;
    this.stopWaiting();
    this.running ??= this.work();
    await this.running;
    return this.state.kind === 'saved';
  }

  /**
   * The browser has a connection again. The first request can still fail, so the pauses between the
   * attempts begin with the shortest one.
   */
  reconnected(): void {
    this.failures = 0;
    if (this.state.kind === 'failed') void this.save();
  }

  /** The user goes to another page. */
  leave(): void {
    this.close();
    if (this.state.kind === 'conflict') return this.changed(this); // it waits for a decision
    if (this.needsVersion || this.kept !== this.draft.text) void this.save('left');
    else this.stopWaiting();
  }

  /** The browser closes or reloads the page: one last request, which the browser still finishes. */
  closing(): void {
    const draft = this.lastDraft();
    if (this.state.kind === 'conflict' || (!draft && !this.needsVersion)) return;
    const sent = draft && fits(draft) ? draft : undefined;
    if (sent) rememberLastRequest(this.id, sent.draft_revision);
    this.requests.saveVersion(this.id, 'left', sent, { keepalive: true }).then(
      // The page can come back when the user presses "Back".
      (answer) => {
        if (sent) this.draft = { text: sent.text, revision: answer.draft_revision };
      },
      () => {},
    );
  }

  /** Whether text would be lost if the page were closed now. */
  get isAtRisk(): boolean {
    const draft = this.lastDraft();
    if (this.state.kind === 'saving') return draft !== undefined && !fits(draft);
    return this.state.kind !== 'saved';
  }

  /**
   * What the last request has to carry. Nobody can say whether the server has read the request that
   * is on its way, so its text goes with this one: the server then knows it as this page's own.
   */
  private lastDraft(): LastDraft | undefined {
    const text = this.text();
    const { sending } = this;
    if (sending === undefined && text === this.draft.text) return undefined;
    const draft = { text, draft_revision: this.draft.revision };
    return sending === undefined || sending === text ? draft : { ...draft, previous_text: sending };
  }

  /** After a conflict: keep the text of this device. The other one goes into the history first. */
  async keepMine(): Promise<void> {
    if (this.state.kind !== 'conflict') return;
    const { mine, other } = this.state;
    await this.requests.saveVersion(this.id, 'conflict');
    this.kept = mine;
    this.draft = { text: other.text, revision: other.draft_revision };
    this.show({ kind: 'saving' });
    await this.save();
  }

  /** After a conflict: keep the text of the other device. */
  keepOther(): void {
    if (this.state.kind === 'conflict') this.replace(this.state.other);
  }

  private async work(): Promise<void> {
    await Promise.resolve(); // `running` is set first
    try {
      await this.send();
    } finally {
      this.running = undefined;
    }
    this.changed(this);
  }

  private async send(): Promise<void> {
    while (this.isAsked) {
      this.isAsked = false;
      const text = this.text();
      const isNew = text !== this.draft.text;
      const reason = this.version;
      if (!isNew && !reason) break;
      if (this.state.kind === 'saved') this.show({ kind: 'saving' });
      const draft = { text, draft_revision: this.draft.revision };
      if (isNew) this.sending = text;
      try {
        const answer = reason
          ? await this.requests.saveVersion(this.id, reason, isNew ? draft : undefined)
          : await this.requests.saveDraft(this.id, draft);
        this.draft = { text, revision: answer.draft_revision };
        this.needsVersion = !reason;
        if (this.version === reason) this.version = undefined;
        this.failures = 0;
      } catch (failure) {
        if (!(failure instanceof ApiFailure)) throw failure;
        this.failed(failure);
        return;
      } finally {
        this.sending = undefined;
      }
    }
    // Something was typed in the meantime if the next request is already planned.
    this.show({ kind: this.timer === undefined ? 'saved' : 'saving' });
  }

  private failed({ code, fields }: ApiFailure): void {
    this.isAsked = false;
    if (code === 'document_changed') {
      this.close(); // with what was typed since the request was sent
      this.stopWaiting();
      this.show({ kind: 'conflict', mine: this.kept, other: fields.document as DocumentText });
      return;
    }
    if (!REFUSED.includes(code)) {
      this.wait(RETRIES[Math.min(this.failures++, RETRIES.length - 1)] ?? 0);
    }
    this.show({ kind: 'failed', code });
  }

  private wait(time: number): void {
    clearTimeout(this.timer);
    this.timer = setTimeout(() => void this.save(), time);
  }

  private stopWaiting(): void {
    clearTimeout(this.timer);
    this.timer = undefined;
    this.waitsSince = undefined;
  }

  private show(state: SaveState): void {
    this.state = state;
    this.watch?.();
    this.changed(this);
  }
}

function fits(draft: LastDraft): boolean {
  return new TextEncoder().encode(JSON.stringify(draft)).length <= LAST_REQUEST;
}

/** The savers of all documents that were opened since the application was loaded. */
export class Savers {
  private readonly byId = new Map<number, Saver>();

  constructor(
    private readonly requests: Requests,
    private readonly changed: (saver: Saver) => void,
  ) {}

  /** Wait for the requests that are on their way, so that the server is asked after them. */
  async settled(id: number): Promise<void> {
    const saver = this.byId.get(id);
    if (saver?.isPending && saver.state.kind !== 'conflict') await saver.save();
  }

  /** The saver for a document that is being opened. Text that is not saved yet comes first. */
  open(document: DocumentText): Saver {
    const known = this.byId.get(document.id);
    if (known?.isPending) return known;
    const saver = new Saver(document, this.requests, this.changed);
    this.byId.set(document.id, saver);
    return saver;
  }

  forget(id: number): void {
    this.byId.delete(id);
  }

  get all(): Saver[] {
    return [...this.byId.values()];
  }
}
