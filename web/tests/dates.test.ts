import { expect, test } from 'vitest';

import { formatDateTime } from '../src/dates';

test('D0.1.6 a date is written in English', () => {
  expect(formatDateTime('2026-12-24T23:05:00Z', 'Europe/Kyiv')).toBe('25 Dec 2026, 01:05');
});
