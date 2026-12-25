import type { Tree } from './api';
import type { Change } from './events';
import type { Savers } from './editor/saver';

/** What a page can ask of the application around it. */
export interface App {
  /** The folders and documents, as they were when the page was opened. */
  readonly tree: Tree;
  /** What saves the texts of the documents, also after their pages are closed. */
  readonly savers: Savers;
  go(path: string): void;
  /** Read the library again and show the current page with it. */
  refresh(): Promise<void>;
  /** Run a request; a failure is shown above the page. Says whether it succeeded. */
  attempt(action: () => Promise<void>): Promise<boolean>;
  /** Show a text above the page until the next action. */
  notify(text: string): void;
  signedOut(): void;
}

export interface Page {
  title: string;
  element: HTMLElement;
  /** The library was read again. Without this function the page is made anew. */
  refresh?(): void;
  /** Something changed on the server, perhaps from here. */
  changed?(change: Change): void;
  /** Put the focus where the user begins. Without this function it is the heading. */
  focus?(): void;
  /** The user goes to another page. */
  leave?(): void;
}
