// The locale is fixed: the interface is in English whatever the browser's language is (A11).
const LOCALE = 'en-GB';

type Time = string | number;

function format(time: Time, options: Intl.DateTimeFormatOptions, timeZone?: string): string {
  return new Intl.DateTimeFormat(LOCALE, { ...options, timeZone }).format(new Date(time));
}

function formatDay(time: Time, timeZone?: string): string {
  return format(time, { day: 'numeric', month: 'short', year: 'numeric' }, timeZone);
}

/** For example "01:05". */
export function formatTime(time: Time, timeZone?: string): string {
  return format(time, { hour: '2-digit', minute: '2-digit' }, timeZone);
}

/** For example "Today, 01:05", "Yesterday, 23:40" or "24 Dec 2026, 18:13". */
export function formatDateTime(time: Time, now: number, timeZone?: string): string {
  const day = formatDay(time, timeZone);
  const names = new Map([
    // Noon of the previous day is found from today's date, because a day can have 23 or 25 hours.
    [previousDay(now, timeZone), 'Yesterday'],
    [formatDay(now, timeZone), 'Today'],
  ]);
  return `${names.get(day) ?? day}, ${formatTime(time, timeZone)}`;
}

function previousDay(now: number, timeZone?: string): string {
  const [year, month, day] = new Intl.DateTimeFormat('en-CA', { timeZone })
    .format(now)
    .split('-')
    .map(Number);
  return formatDay(Date.UTC(year ?? 0, (month ?? 1) - 1, (day ?? 1) - 1, 12), 'UTC');
}

/** When an item leaves the trash, for example "in 29 days". */
export function removalText(time: string, now: number): string {
  const days = Math.ceil((Date.parse(time) - now) / 86_400_000);
  return days <= 1 ? 'within a day' : `in ${days} days`;
}
