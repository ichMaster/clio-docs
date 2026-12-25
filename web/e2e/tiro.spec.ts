/** Tiro in the browser. The words of a comment say what the scripted agent does: tests/tiro.py. */
import type { Page } from '@playwright/test';

import type { DocumentText } from '../src/api';
import {
  Agent,
  ask,
  card,
  comment,
  editor,
  isPhone,
  open,
  read,
  reasons,
  review,
  status,
  type,
} from './document';
import { expect, test } from './server';

const TEXT = `# Plan

The first paragraph has some words in it.

The second one is about something else.

The end.
`;

const LONG_WORK = 'Think about it.'; // the scripted agent works until it is stopped

async function reply(page: Page, block: number, text: string): Promise<void> {
  await card(page, block).getByRole('textbox', { name: 'Reply' }).fill(text);
  await card(page, block).getByRole('button', { name: 'Reply' }).click();
}

test('D0.4.1 a comment gets a proposal while the user goes on writing', async ({ page }) => {
  const id = await open(page, TEXT);
  await comment(page, 3, LONG_WORK);
  await expect(card(page, 3)).toContainText('Tiro is working');
  await comment(page, 2, 'propose: The first paragraph.');
  await expect(card(page, 2)).toContainText('Waiting for Tiro');

  await type(page, 'The end.', ' Mine');
  await expect(status(page)).toHaveText('Saved');
  await card(page, 3).getByRole('button', { name: 'Close the comment' }).click();
  await expect(card(page, 2)).toContainText('Proposal ready');
  await expect(card(page, 2)).toContainText('Tiro: As you asked.');

  await review(page, 'Tiro');
  await page.getByRole('button', { name: 'Accept' }).click();
  await expect(page.getByText(/^(Accepted\.|Closed: accepted)$/).first()).toBeVisible();
  const text = TEXT.replace(' has some words in it', '').replace('The end.', 'The end. Mine');
  expect((await read(page, id)).text).toBe(text);
  expect((await reasons(page, id)).at(-1)).toBe('accepted');
});

test('UC-6 Tiro asks back, and answers the reply of the user', async ({ page }) => {
  await open(page, TEXT);
  await comment(page, 2, 'reply: Which word can go?');
  await expect(card(page, 2)).toContainText('Tiro replied');
  await expect(card(page, 2)).toContainText('Tiro: Which word can go?');
  await reply(page, 2, 'propose: The first paragraph.');
  await expect(card(page, 2)).toContainText('Proposal ready');
});

test('D0.4.5 a failed attempt shows the reason, and “Try again” starts a new one', async ({
  page,
}) => {
  await open(page, TEXT);
  await comment(page, 2, 'fail once: too_long');
  await expect(card(page, 2)).toContainText('Tiro could not answer');
  await expect(card(page, 2)).toContainText('stopped after 5 minutes');
  await card(page, 2).getByRole('button', { name: 'Try again' }).click();
  await expect(card(page, 2)).toContainText('Tiro: It works again.');
  await expect(card(page, 2)).toContainText('Tiro replied');
  await expect(card(page, 2).getByRole('button', { name: 'Try again' })).toHaveCount(0);
});

test('D0.4.6 without authorization the comments and the settings say so, and all else works', async ({
  page,
}) => {
  const id = await open(page, TEXT);
  const comment_id = await comment(page, 2, 'fail once: not_connected');
  await expect(card(page, 2)).toContainText('Tiro is not connected to Claude');

  await type(page, 'The end.', ' Mine');
  await expect(status(page)).toHaveText('Saved');
  const agent = await Agent.connect(page, 'Claude Code');
  await agent.propose(id, 3, 'The second one.');
  await expect(page.getByRole('region', { name: 'Proposal for block 3' })).toBeVisible();

  await card(page, 2).getByRole('link', { name: 'Open Settings' }).click();
  await expect(page.getByRole('heading', { name: 'Settings' })).toBeVisible();
  await expect(page.getByText('Not connected to Claude')).toBeVisible();
  await expect(page.getByText('claude setup-token')).toBeVisible();

  // The page learns that Claude answers again without being loaded anew.
  await ask(page, 'POST', `/api/comments/${comment_id}/retry`);
  await expect(page.getByText('Connected to your Claude subscription')).toBeVisible();
  await expect(page.getByText('claude setup-token')).toHaveCount(0);
});

test('UC-11 a reached usage limit is not a missing authorization', async ({ page }) => {
  await open(page, TEXT);
  await comment(page, 2, 'fail once: usage_limit');
  await expect(card(page, 2)).toContainText('Tiro could not answer');
  await expect(card(page, 2)).toContainText('The usage limit of your Claude subscription');
  await page.getByRole('link', { name: 'Settings' }).click();
  await expect(
    page.getByText('The usage limit of your Claude subscription is reached'),
  ).toBeVisible();
  await expect(page.getByText('claude setup-token')).toHaveCount(0);
});

test('UC-5 the user asks for a new proposal when one is out of date', async ({ page }) => {
  const id = await open(page, TEXT);
  await comment(page, 2, 'propose: The first paragraph.');
  await expect(card(page, 2)).toContainText('Proposal ready');
  await expect(page.getByRole('button', { name: 'Ask for a new proposal' })).toHaveCount(0);
  await type(page, 'The first paragraph has some words in it.', ' Mine');
  await expect(card(page, 2)).toContainText('Proposal out of date');
  if (isPhone(page)) await review(page, 'Tiro');
  await page.getByRole('button', { name: 'Ask for a new proposal' }).click();
  if (isPhone(page)) {
    await expect(page.getByText('Tiro is asked for a new proposal.')).toBeVisible();
    await expect(page.getByText('Not used: it was out of date.')).toBeVisible();
    await page.getByRole('link', { name: 'Open the whole document' }).click();
  }
  await expect(card(page, 2)).toContainText('Proposal ready');
  await review(page, 'Tiro');
  await page.getByRole('button', { name: 'Accept' }).click();
  await expect(page.getByText(/^(Accepted\.|Closed: accepted)$/).first()).toBeVisible();
  expect((await read(page, id)).text).toBe(TEXT.replace(' has some words in it', ''));
});

test('D0.4.4 after a restart in the middle of the work the comment gets one answer', async ({
  page,
  service,
}) => {
  const id = await open(page, TEXT);
  await comment(page, 3, LONG_WORK);
  await expect(card(page, 3)).toContainText('Tiro is working');
  const waiting = await ask<DocumentText>(page, 'GET', `/api/documents/${id}`);
  expect(waiting.text).toBe(TEXT);
  await comment(page, 2, 'propose: The first paragraph.');
  await service.restart();
  await expect(card(page, 3)).toContainText('Tiro is working');
  await expect(card(page, 2)).toContainText('Waiting for Tiro');
  await card(page, 3).getByRole('button', { name: 'Close the comment' }).click();
  await expect(card(page, 2)).toContainText('Proposal ready');
  await expect(card(page, 2).getByRole('button', { name: /^Review/ })).toHaveCount(1);
  await expect(editor(page)).toContainText('The first paragraph has some words in it.');
});
