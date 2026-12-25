import { expect, test } from 'vitest';

import { formatDateTime, formatTime } from '../src/dates';

const KYIV = 'Europe/Kyiv';
const now = Date.parse('2026-12-25T10:00:00Z');

test('D0.1.6 dates are written in English', () => {
  expect(formatDateTime('2026-12-22T23:05:00Z', now, KYIV)).toBe('23 Dec 2026, 01:05');
  expect(formatTime('2026-12-24T23:05:00Z', KYIV)).toBe('01:05');
});

test('today and yesterday are days of the calendar in the time zone of the browser', () => {
  expect(formatDateTime('2026-12-24T22:00:00Z', now, KYIV)).toBe('Today, 00:00');
  expect(formatDateTime('2026-12-24T21:59:00Z', now, KYIV)).toBe('Yesterday, 23:59');
  expect(formatDateTime('2026-12-23T21:59:00Z', now, KYIV)).toBe('23 Dec 2026, 23:59');
});

test('yesterday is right after a change of the clocks and at the start of a year', () => {
  // 28 March 2027 has 23 hours in Kyiv, so 24 hours before 00:30 on the 29th it is still the 27th.
  const afterChange = Date.parse('2027-03-28T21:30:00Z');
  expect(formatDateTime('2027-03-28T09:00:00Z', afterChange, KYIV)).toBe('Yesterday, 12:00');
  expect(formatDateTime('2027-03-27T21:30:00Z', afterChange, KYIV)).toBe('27 Mar 2027, 23:30');
  const newYear = Date.parse('2027-01-01T10:00:00Z');
  expect(formatDateTime('2026-12-31T10:00:00Z', newYear, KYIV)).toBe('Yesterday, 12:00');
});
