import type { Connection } from './api';

/** Something that changed on the server (ACCESS.md §Events). It never carries a text. */
export type Change =
  /** The connection has begun: what changed before it is not known. */
  | { name: 'ready' }
  | { name: 'tree.changed' }
  | { name: 'document.changed'; document_id: number; draft_revision: number }
  | { name: 'comment.changed'; document_id: number; comment_id: number }
  | { name: 'proposal.changed'; document_id: number; proposal_id: number }
  | { name: 'agent.status'; state: Connection };

const NAMES: Change['name'][] = [
  'ready',
  'tree.changed',
  'document.changed',
  'comment.changed',
  'proposal.changed',
  'agent.status',
];
const PAUSE = 5_000; // before the next attempt after the server refused the connection

/**
 * The event stream of the server. It is opened again after every loss.
 *
 * Only a page on the screen has it. Without HTTPS a browser opens at most six connections to one
 * address, so the streams of six hidden pages would leave none for any request. `ready` makes the
 * page read everything again when it is shown.
 */
export class LiveUpdates {
  private isWanted = false;
  private source: EventSource | undefined;
  private timer: ReturnType<typeof setTimeout> | undefined;

  /**
   * `isSignedIn` is asked when the server refuses the connection. It says whether to try again, and
   * shows the sign-in page itself.
   */
  constructor(
    private readonly changed: (change: Change) => void,
    private readonly isSignedIn: () => Promise<boolean>,
  ) {
    // The connection can have been lost without a sign.
    window.addEventListener('online', () => {
      this.close();
      this.open();
    });
    document.addEventListener('visibilitychange', () => {
      if (document.visibilityState === 'visible') this.open();
      else this.close();
    });
  }

  start(): void {
    this.isWanted = true;
    this.open();
  }

  stop(): void {
    this.isWanted = false;
    this.close();
  }

  private open(): void {
    const isShown = document.visibilityState === 'visible';
    if (!this.isWanted || !isShown || this.source || this.timer) return;
    const source = new EventSource('/api/events');
    this.source = source;
    for (const name of NAMES) {
      source.addEventListener(name, ({ data }: MessageEvent<string>) => {
        this.changed({ ...(JSON.parse(data) as object), name } as Change);
      });
    }
    source.addEventListener('error', () => {
      // After a lost connection the browser tries again by itself.
      if (source.readyState !== EventSource.CLOSED || this.source !== source) return;
      this.source = undefined;
      this.timer = setTimeout(() => void this.again(), PAUSE);
    });
  }

  private close(): void {
    clearTimeout(this.timer);
    this.timer = undefined;
    this.source?.close();
    this.source = undefined;
  }

  private async again(): Promise<void> {
    const { timer } = this;
    const isSignedIn = await this.isSignedIn();
    if (this.timer !== timer) return; // closed or opened anew in the meantime
    this.timer = undefined;
    if (isSignedIn) this.open();
  }
}
