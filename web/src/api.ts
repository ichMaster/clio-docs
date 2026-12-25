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
  open_comments: number;
  waiting_proposals: number;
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
  /** The accepted proposal that made this version, and the comment it answered. */
  proposal_id: number | null;
  comment_text: string | null;
}

export interface VersionText extends Version {
  document_id: number;
  text: string;
}

/** A comment or a reply. */
export interface Entry {
  id: number;
  /** The name of the agent; empty for the user. */
  author_name: string | null;
  text: string;
  created_at: string;
}

export interface CommentProposal {
  id: number;
  agent_name: string;
  note: string | null;
  state: 'pending' | 'accepted' | 'rejected';
  reject_reason: string | null;
  created_at: string;
  is_out_of_date: boolean;
}

export interface Comment extends Entry {
  state: 'open' | 'closed';
  status:
    | 'open'
    | 'waiting'
    | 'working'
    | 'ready'
    | 'out_of_date'
    | 'replied'
    | 'failed'
    | 'rejected'
    | 'closed';
  /** Why Tiro could not answer, when its last attempt failed. */
  failure: string | null;
  close_reason: string | null;
  /** The number of the block in the text of the list; empty when the block was deleted. */
  block_index: number | null;
  block_text: string;
  replies: Entry[];
  proposals: CommentProposal[];
}

export interface CommentList {
  draft_revision: number;
  comments: Comment[];
}

/** A block of the text that has this revision. */
export interface BlockPlace {
  draft_revision: number;
  block_index: number;
  block_text: string;
}

export interface WaitingProposal {
  id: number;
  document_id: number;
  document_name: string;
  comment_id: number | null;
  comment_text: string | null;
  agent_name: string;
  note: string | null;
  created_at: string;
  is_out_of_date: boolean;
}

/** A place that was changed both in the document and by a proposal. */
export interface Conflict {
  /** The number of the block in the current text where it is, or after which it was. */
  block: number;
  current: string;
  proposed: string;
}

/** A proposal against the current text of its document. */
export interface Review extends Omit<WaitingProposal, 'is_out_of_date'> {
  state: 'pending' | 'accepted' | 'rejected';
  reject_reason: string | null;
  decided_at: string | null;
  draft_revision: number;
  current: string;
  /** The text after acceptance; empty when the proposal is out of date or already decided. */
  merged: string | null;
  conflicts: Conflict[];
}

/** Whether Claude answers Tiro, as far as its last attempt shows. */
export type Connection = 'connected' | 'not_connected' | 'usage_limit';

/** A valid token of an external agent, without the token itself. */
export interface AgentToken {
  id: number;
  name: string;
  created_at: string;
  last_used_at: string | null;
}

/** The only answer with the token itself. */
export interface NewToken extends AgentToken {
  token: string;
  mcp_address: string;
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
  session: () => request('GET', '/api/session') as Promise<{ tiro: Connection }>,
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

  comments: (document: number, state: 'open' | 'all') =>
    request('GET', `/api/documents/${document}/comments?state=${state}`) as Promise<CommentList>,
  createComment: (document: number, place: BlockPlace, text: string) =>
    request('POST', `/api/documents/${document}/comments`, { ...place, text }),
  reply: (comment: number, text: string) =>
    request('POST', `/api/comments/${comment}/replies`, { text }),
  /** Ask Tiro again after it could not answer. */
  retry: (id: number) => request('POST', `/api/comments/${id}/retry`),
  closeComment: (id: number) => request('POST', `/api/comments/${id}/close`),
  reopenComment: (id: number, place?: BlockPlace) =>
    request('POST', `/api/comments/${id}/reopen`, { place }),
  waitingProposals: () => request('GET', '/api/proposals') as Promise<WaitingProposal[]>,
  proposal: (id: number) => request('GET', `/api/proposals/${id}`) as Promise<Review>,
  /** Accept the text that was made for this revision of the draft. */
  accept: (id: number, revision: number) =>
    request('POST', `/api/proposals/${id}/accept`, {
      draft_revision: revision,
    }) as Promise<DocumentText>,
  reject: (id: number) => request('POST', `/api/proposals/${id}/reject`),
  /** Ask Tiro for a proposal in place of one that is out of date. */
  redo: (id: number) => request('POST', `/api/proposals/${id}/redo`),

  tokens: () => request('GET', '/api/agent-tokens') as Promise<AgentToken[]>,
  createToken: (name: string) =>
    request('POST', '/api/agent-tokens', { name }) as Promise<NewToken>,
  revokeToken: (id: number) => request('DELETE', `/api/agent-tokens/${id}`),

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
