import { readFileSync } from 'node:fs';
import path from 'node:path';

import { expect, test } from 'vitest';

import type { Comment } from '../src/api';
import {
  errorText,
  failureText,
  proposalText,
  statusText,
  tooManyAttemptsText,
} from '../src/texts';

const specification = path.resolve(import.meta.dirname, '../../specification/features');

test('every error code in ACCESS.md has its own text', () => {
  const file = readFileSync(path.join(specification, 'ACCESS.md'), 'utf8');
  const section = /### Errors\n(.*?)\n## /s.exec(file)?.[1] ?? '';
  const codes = [...section.matchAll(/\(`([a-z_]+)`\)/g)].map((match) => match[1] ?? '');
  expect(codes.length).toBeGreaterThanOrEqual(6);
  const unknown = errorText('a code that does not exist');
  for (const code of codes) expect(errorText(code), code).not.toBe(unknown);
});

test('D0.4.5 every reason why Tiro could not answer has its own text', () => {
  const file = readFileSync(path.join(specification, 'ACCESS.md'), 'utf8');
  const section = /### Why Tiro could not answer\n(.*?)\n## /s.exec(file)?.[1] ?? '';
  const codes = [...section.matchAll(/^\| `([a-z_]+)`/gm)].map((match) => match[1] ?? '');
  expect(codes).toHaveLength(7);
  expect(new Set(codes.map(failureText)).size).toBe(7);
  expect(failureText('unavailable')).toBe(failureText('a code that does not exist'));
});

test('the time of the next attempt is rounded up to a whole minute', () => {
  const at = (time: string) => tooManyAttemptsText(60, Date.parse(time), 'Europe/Kyiv');
  expect(at('2026-12-25T10:00:01Z')).toBe('Too many wrong passwords. You can try again at 12:02.');
  expect(at('2026-12-25T10:00:00Z')).toBe('Too many wrong passwords. You can try again at 12:01.');
});

test('the statuses of a comment', () => {
  const text = (more: Partial<Comment>) =>
    statusText({ replies: [], ...more } as unknown as Comment);
  expect(text({ status: 'open' })).toBe('Open');
  expect(text({ status: 'waiting' })).toBe('Waiting for Tiro');
  expect(text({ status: 'working' })).toBe('Tiro is working');
  expect(text({ status: 'failed', failure: 'too_long' })).toBe('Tiro could not answer');
  const notConnected = text({ status: 'failed', failure: 'not_connected' });
  expect(notConnected).toBe('Tiro is not connected to Claude');
  expect(text({ status: 'ready' })).toBe('Proposal ready');
  expect(text({ status: 'out_of_date' })).toBe('Proposal out of date');
  expect(text({ status: 'rejected' })).toBe('Proposal rejected');
  const replies = [{ author_name: null }, { author_name: 'Claude Code' }] as Comment['replies'];
  expect(text({ status: 'replied', replies })).toBe('Claude Code replied');
  expect(text({ status: 'closed', close_reason: 'accepted' })).toBe('Closed: accepted');
  expect(text({ status: 'closed', close_reason: 'by_user' })).toBe('Closed: by you');
  const deleted = text({ status: 'closed', close_reason: 'block_deleted' });
  expect(deleted).toBe('Closed: its block was deleted');
});

test('what became of a proposal', () => {
  expect(proposalText({ state: 'pending', reject_reason: null })).toBe('');
  expect(proposalText({ state: 'accepted', reject_reason: null })).toBe('Accepted.');
  expect(proposalText({ state: 'rejected', reject_reason: 'by_user' })).toBe('Rejected by you.');
});
