import type { Tree } from './api';

/** What a page can ask of the application around it. */
export interface App {
  /** The folders and documents, as they were when the page was opened. */
  readonly tree: Tree;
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
  /** The user goes to another page. */
  leave?(): void;
}
