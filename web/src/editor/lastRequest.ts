/**
 * The last request of a page that is being closed can reach the server after the first one of the
 * page that is loaded in its place, which would then show the text without the last words. The
 * browser keeps the revision that the last request started from until the document is opened again.
 */
const PAUSES = [100, 200, 400, 800, 1_600];

const key = (id: number) => `clio.last-request.${id}`;

export function rememberLastRequest(id: number, revision: number): void {
  sessionStorage.setItem(key(id), String(revision));
}

/** Read a document, and read it again while the last request is still on its way. */
export async function afterLastRequest<T extends { draft_revision: number }>(
  id: number,
  read: () => Promise<T>,
): Promise<T> {
  const revision = Number(sessionStorage.getItem(key(id)) ?? -1);
  sessionStorage.removeItem(key(id));
  let document = await read();
  for (const pause of PAUSES) {
    if (document.draft_revision > revision) break;
    await new Promise((resolve) => setTimeout(resolve, pause));
    document = await read();
  }
  return document;
}
