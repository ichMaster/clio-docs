import { formatTime } from './dates';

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
