import { readFileSync } from 'node:fs';
import path from 'node:path';

import { expect, test } from 'vitest';

import { errorText, tooManyAttemptsText } from '../src/texts';

test('every error code in ACCESS.md has its own text', () => {
  const file = path.resolve(import.meta.dirname, '../../specification/features/ACCESS.md');
  const section = /### Errors\n(.*?)\n## /s.exec(readFileSync(file, 'utf8'))?.[1] ?? '';
  const codes = [...section.matchAll(/\(`([a-z_]+)`\)/g)].map((match) => match[1] ?? '');
  expect(codes.length).toBeGreaterThanOrEqual(6);
  const unknown = errorText('a code that does not exist');
  for (const code of codes) expect(errorText(code), code).not.toBe(unknown);
});

test('the time of the next attempt is rounded up to a whole minute', () => {
  const at = (time: string) => tooManyAttemptsText(60, Date.parse(time), 'Europe/Kyiv');
  expect(at('2026-12-25T10:00:01Z')).toBe('Too many wrong passwords. You can try again at 12:02.');
  expect(at('2026-12-25T10:00:00Z')).toBe('Too many wrong passwords. You can try again at 12:01.');
});
