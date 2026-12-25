/** What an address of the interface shows (ACCESS.md §Web pages). */
export type Address =
  | { page: 'library'; folder: number | null }
  | { page: 'document' | 'history'; document: number }
  | { page: 'proposal'; proposal: number }
  | { page: 'proposals' | 'trash' | 'settings' };

/** An unknown address shows the library, like the first page. */
export function readAddress(path: string): Address {
  if (path === '/trash') return { page: 'trash' };
  if (path === '/settings') return { page: 'settings' };
  if (path === '/proposals') return { page: 'proposals' };
  const [, proposal] = /^\/proposals\/(\d+)$/.exec(path) ?? [];
  if (proposal) return { page: 'proposal', proposal: Number(proposal) };
  const [, kind, id, rest] = /^\/([df])\/(\d+)(\/history)?$/.exec(path) ?? [];
  if (kind === 'd') return { page: rest ? 'history' : 'document', document: Number(id) };
  return { page: 'library', folder: kind === 'f' && !rest ? Number(id) : null };
}

export const pathOf = {
  folder: (id: number | null) => (id === null ? '/' : `/f/${id}`),
  document: (id: number) => `/d/${id}`,
  history: (id: number) => `/d/${id}/history`,
  proposal: (id: number) => `/proposals/${id}`,
};
