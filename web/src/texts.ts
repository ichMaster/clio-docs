import type { Comment, CommentProposal, Version } from './api';
import { formatTime } from './dates';
import type { SaveState } from './editor/saver';

// The server sends codes; the texts for the user are only here.
const ERRORS: Record<string, string> = {
  no_answer: 'Clio Docs does not answer. Check the connection and try again.',
  not_signed_in: 'This device is signed out. Sign in again.',
  wrong_password: 'Wrong password. Please try again.',
  wrong_origin: 'The request was refused. Open Clio Docs at its usual address and try again.',
  not_found: 'This no longer exists. It may have been deleted on another device.',
  invalid_request: 'The request was not understood. Reload the page and try again.',
  folder_into_itself: 'A folder cannot be moved into itself or into a folder inside it.',
  too_many_attempts: 'Too many wrong passwords. Please try again later.',
  document_changed: 'The text was changed in the meantime. Check it and try again.',
  no_such_block: 'This block is not in the saved text. Choose the block again.',
  comment_closed: 'This comment was closed in the meantime. Reopen it to continue.',
  block_deleted: 'The block of this comment was deleted. Choose another one.',
  proposal_out_of_date: 'This proposal is out of date. It cannot be accepted any more.',
  proposal_decided: 'This proposal was already accepted or rejected.',
  proposal_without_comment: 'This proposal has no comment, so Tiro cannot make a new one for it.',
  name_taken: 'There is already a token with this name. Choose another name.',
};

export function errorText(code: string): string {
  return ERRORS[code] ?? 'Something went wrong. Please try again.';
}

export function tooManyAttemptsText(retryAfter: number, now: number, timeZone?: string): string {
  // Rounded up to a whole minute, so that an attempt at the time shown is accepted.
  const minute = 60_000;
  const next = Math.ceil((now + retryAfter * 1000) / minute) * minute;
  return `Too many wrong passwords. You can try again at ${formatTime(next, timeZone)}.`;
}

const NOT_SAVED: Record<string, string> = {
  no_answer: 'no connection',
  not_signed_in: 'this device is signed out',
  not_found: 'the document was deleted',
  invalid_request: 'the text is too long',
};

/** The state of a document's text, for its header. */
export function saveText(state: SaveState): string {
  switch (state.kind) {
    case 'saved':
      return 'Saved';
    case 'saving':
      return 'Saving…';
    case 'conflict':
      return 'Not saved: changed on another device';
    case 'failed':
      return `Not saved: ${NOT_SAVED[state.code] ?? 'Clio Docs has a problem'}`;
  }
}

const REASONS: Record<string, string> = {
  created: 'Document created',
  imported: 'Imported',
  saved: 'Saved by hand',
  left: 'After leaving the document',
  idle: 'After five minutes without typing',
  conflict: 'Kept when the document was changed on two devices',
  before_restore: 'Before another version was restored',
  before_comment: 'Before a comment',
  before_reading: 'Before an agent read the document',
  before_acceptance: 'Before a proposal was accepted',
};

/** Why a version was created. */
export function reasonText({ reason, restored_number, comment_text }: Version): string {
  if (reason === 'restored') return `Restored version ${restored_number}`;
  if (reason === 'accepted') return comment_text ? 'Edit for a comment' : 'Edit without a comment';
  return REASONS[reason] ?? reason;
}

const CLOSED: Record<string, string> = {
  accepted: 'accepted',
  by_user: 'by you',
  block_deleted: 'its block was deleted',
};

/** The status of a comment (UX.md §States). */
export function statusText({ status, failure, close_reason, replies }: Comment): string {
  switch (status) {
    case 'open':
      return 'Open';
    case 'waiting':
      return 'Waiting for Tiro';
    case 'working':
      return 'Tiro is working';
    case 'failed':
      return failure === 'not_connected'
        ? 'Tiro is not connected to Claude'
        : 'Tiro could not answer';
    case 'ready':
      return 'Proposal ready';
    case 'out_of_date':
      return 'Proposal out of date';
    case 'replied':
      return `${replies.at(-1)?.author_name ?? 'An agent'} replied`;
    case 'rejected':
      return 'Proposal rejected';
    case 'closed':
      return `Closed: ${CLOSED[close_reason ?? ''] ?? close_reason}`;
  }
}

const FAILURES: Record<string, string> = {
  not_connected: 'Settings shows how to connect Tiro. Then try again.',
  usage_limit: 'The usage limit of your Claude subscription is reached. Try again later.',
  too_long: 'Tiro was stopped after 5 minutes without an answer.',
  too_many_turns: 'Tiro was stopped after 20 steps without an answer.',
  no_answer: 'Tiro ended without an answer.',
  interrupted: 'Clio Docs stopped several times while Tiro was working.',
};

/** Why Tiro could not answer a comment. */
export function failureText(failure: string): string {
  return FAILURES[failure] ?? 'Claude does not answer now. Try again in a few minutes.';
}

const REJECTED: Record<string, string> = {
  by_user: 'Rejected by you.',
  replaced: 'Replaced by a newer proposal.',
  another_accepted: 'Not used: another proposal was accepted.',
  comment_closed: 'Not used: the comment was closed.',
  out_of_date: 'Not used: it was out of date.',
};

/** What became of a proposal; nothing for one that can still be accepted. */
export function proposalText(
  proposal: Pick<CommentProposal, 'state' | 'reject_reason'> & { is_out_of_date?: boolean },
): string {
  if (proposal.state === 'accepted') return 'Accepted.';
  if (proposal.state === 'rejected') return REJECTED[proposal.reject_reason ?? ''] ?? 'Rejected.';
  return proposal.is_out_of_date ? 'Out of date: the same part of the text was changed later.' : '';
}
