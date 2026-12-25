// The locale is fixed: the interface is in English whatever the browser's language is (A11).
const LOCALE = 'en-GB';

/** A date and time in the browser's time zone, for example "25 Dec 2026, 01:05". */
export function formatDateTime(iso: string, timeZone?: string): string {
  return new Intl.DateTimeFormat(LOCALE, {
    day: 'numeric',
    month: 'short',
    year: 'numeric',
    hour: '2-digit',
    minute: '2-digit',
    timeZone,
  }).format(new Date(iso));
}
