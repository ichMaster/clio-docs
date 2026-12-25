/** A request that did not succeed. `code` is from ACCESS.md §Errors, or `no_answer`. */
export class ApiFailure extends Error {
  constructor(
    readonly code: string,
    /** The other fields of the answer, for example `retry_after`. */
    readonly fields: Record<string, unknown> = {},
  ) {
    super(code);
  }
}

export interface Device {
  id: number;
  device_name: string;
  created_at: string;
  last_used_at: string;
  current: boolean;
}

export interface Folder {
  id: number;
  name: string;
  parent_id: number | null;
}

export interface DocumentItem {
  id: number;
  name: string;
  folder_id: number | null;
  version_created_at: string;
  /** The name of the agent; empty for the user. */
  version_author: string | null;
}

export interface Tree {
  folders: Folder[];
  documents: DocumentItem[];
}

export interface DraftState {
  draft_revision: number;
  current_version_id: number;
}

export interface DocumentText extends DraftState {
  id: number;
  name: string;
  folder_id: number | null;
  text: string;
}

export interface Draft {
  text: string;
  draft_revision: number;
}

/** The draft in the last request of a page that is being closed. */
export interface LastDraft extends Draft {
  /** The text of a request that may have been read before this one. */
  previous_text?: string;
}

export interface Version {
  id: number;
  number: number;
  author_type: 'user' | 'agent';
  author_name: string | null;
  reason: string;
  restored_number: number | null;
  created_at: string;
}

export interface VersionText extends Version {
  document_id: number;
  text: string;
}

export type Kind = 'folder' | 'document';

export interface TrashItem {
  kind: Kind;
  id: number;
  name: string;
  was_in: string | null;
  documents: number;
  deleted_at: string;
  removed_at: string;
}

interface Options {
  /** Let the request finish when the page is closed. The browser allows 64 KB for it. */
  keepalive?: boolean;
}

async function request(
  method: string,
  path: string,
  body?: unknown,
  options: Options = {},
): Promise<unknown> {
  let response: Response;
  let answer: unknown;
  try {
    response = await fetch(path, {
      method,
      headers: body === undefined ? {} : { 'Content-Type': 'application/json' },
      body: body === undefined ? null : JSON.stringify(body),
      ...options,
    });
    answer = response.status === 204 ? undefined : await response.json();
  } catch {
    // No connection, or the reverse proxy answered instead of the service.
    throw new ApiFailure('no_answer');
  }
  if (response.ok) return answer;
  const { code, ...fields } = answer as { code?: string };
  throw new ApiFailure(code ?? 'no_answer', fields);
}

const PATHS = { folder: '/api/folders', document: '/api/documents' };

export const api = {
  signIn: (password: string) => request('POST', '/api/login', { password }),
  signOutEverywhere: () => request('POST', '/api/logout-all'),
  devices: () => request('GET', '/api/sessions') as Promise<Device[]>,
  signOutDevice: (id: number) => request('DELETE', `/api/sessions/${id}`),

  tree: () => request('GET', '/api/tree') as Promise<Tree>,
  createFolder: (name: string, parent: number | null) =>
    request('POST', '/api/folders', { name, parent_id: parent }) as Promise<Folder>,
  createDocument: (name: string, folder: number | null, text?: string) =>
    request('POST', '/api/documents', { name, folder_id: folder, text }) as Promise<DocumentText>,
  rename: (kind: Kind, id: number, name: string) =>
    request('PATCH', `${PATHS[kind]}/${id}`, { name }),
  move: (kind: Kind, id: number, to: number | null) =>
    request(
      'PATCH',
      `${PATHS[kind]}/${id}`,
      kind === 'folder' ? { parent_id: to } : { folder_id: to },
    ),
  delete: (kind: Kind, id: number) => request('DELETE', `${PATHS[kind]}/${id}`),

  trash: () => request('GET', '/api/trash') as Promise<TrashItem[]>,
  recover: (kind: Kind, id: number) => request('POST', `/api/trash/${kind}/${id}/recover`),
  remove: (kind: Kind, id: number) => request('DELETE', `/api/trash/${kind}/${id}`),
  emptyTrash: () => request('DELETE', '/api/trash'),

  document: (id: number) => request('GET', `/api/documents/${id}`) as Promise<DocumentText>,
  saveDraft: (id: number, draft: Draft) =>
    request('PUT', `/api/documents/${id}/draft`, draft) as Promise<DraftState>,
  saveVersion: (
    id: number,
    reason: 'saved' | 'left' | 'conflict',
    draft?: LastDraft,
    options?: Options,
  ) =>
    request(
      'POST',
      `/api/documents/${id}/versions`,
      { reason, draft },
      options,
    ) as Promise<DraftState>,
  versions: (id: number) => request('GET', `/api/documents/${id}/versions`) as Promise<Version[]>,
  version: (id: number) => request('GET', `/api/versions/${id}`) as Promise<VersionText>,
  restore: (id: number, version: number) =>
    request('POST', `/api/documents/${id}/restore`, {
      version_id: version,
    }) as Promise<DocumentText>,
};

export const exportAddress = {
  document: (id: number) => `/api/documents/${id}/export`,
  library: '/api/export',
};
