import { readFile } from 'node:fs/promises';
import path from 'node:path';

import type { Page } from '@playwright/test';

import type { DocumentText, Version } from '../src/api';
import { expect, signIn, test } from './server';

const SAMPLES = path.resolve(import.meta.dirname, '../../samples');

/** Requests from the page itself, with its session. */
async function ask<Answer>(page: Page, method: string, address: string, body?: object) {
  return page.evaluate(
    async ([method, address, body]) => {
      const headers = { 'Content-Type': 'application/json' };
      const response = await fetch(address, { method, headers, body });
      return response.status === 204 ? undefined : ((await response.json()) as unknown);
    },
    [method, address, JSON.stringify(body)] as const,
  ) as Promise<Answer>;
}

const read = (page: Page, id: number) => ask<DocumentText>(page, 'GET', `/api/documents/${id}`);

async function reasons(page: Page, id: number): Promise<string[]> {
  const versions = await ask<Version[]>(page, 'GET', `/api/documents/${id}/versions`);
  return versions.map(({ reason }) => reason).reverse();
}

const editor = (page: Page) => page.locator('.ProseMirror');
const status = (page: Page) => page.locator('.document header').getByRole('status');

async function open(page: Page, text: string): Promise<number> {
  await page.goto('/');
  await signIn(page);
  await expect(page.getByRole('heading', { name: 'Library' })).toBeVisible();
  const body = { name: 'Concept', folder_id: null, text };
  const { id } = await ask<DocumentText>(page, 'POST', '/api/documents', body);
  await page.goto(`/d/${id}`);
  await expect(editor(page)).toBeVisible();
  return id;
}

/** Leave the document without loading the application again. */
async function leave(page: Page): Promise<void> {
  const navigation = page.getByRole('navigation');
  await navigation.getByRole('link', { name: 'Library', exact: true }).click();
  await expect(page.getByRole('heading', { name: 'Library' })).toBeVisible();
}

/** Put the cursor at the end of a block and type. */
async function type(page: Page, block: string, text: string): Promise<void> {
  await editor(page).getByText(block, { exact: true }).click();
  await page.keyboard.press('End');
  await page.keyboard.type(text);
}

test('UC-3 a new document is opened for typing, and formatting appears in the text', async ({
  page,
}) => {
  await page.goto('/');
  await signIn(page);
  await page.getByRole('main').getByRole('button', { name: 'New document' }).click();
  await page.getByLabel('Name', { exact: true }).fill('Concept');
  await page.keyboard.press('Enter');
  await expect(editor(page)).toBeFocused();
  await page.keyboard.type('# The plan\nWrite **this** down\n\n- one\ntwo');
  await expect(editor(page).getByRole('heading', { name: 'The plan' })).toBeVisible();
  await expect(editor(page).locator('strong')).toHaveText('this');
  await expect(status(page)).toHaveText('Saved');
  const id = Number(page.url().split('/').at(-1));
  expect((await read(page, id)).text).toBe('# The plan\n\nWrite **this** down\n\n- one\n- two\n');
});

test('D0.2.1 opening and closing every sample document saves nothing', async ({ page }) => {
  test.slow();
  await page.clock.install();
  await open(page, '');
  const writes: string[] = [];
  page.on('request', (request) => {
    if (request.method() !== 'GET') writes.push(`${request.method()} ${request.url()}`);
  });
  const { default: files } = (await import('../../samples/blocks.json', {
    with: { type: 'json' },
  })) as { default: Record<string, unknown> };
  for (const file of Object.keys(files)) {
    const text = await readFile(path.join(SAMPLES, file), 'utf8');
    const { id } = await ask<DocumentText>(page, 'POST', '/api/documents', { name: file, text });
    writes.length = 0;
    await page.goto(`/d/${id}`);
    await expect(page.locator('.document').getByRole('heading', { name: file })).toBeVisible();
    await editor(page).click();
    await page.clock.fastForward(10_000); // longer than the pause before an autosave
    await leave(page);
    expect(writes, file).toEqual([]);
    expect(await read(page, id)).toMatchObject({ text, draft_revision: 1 });
  }
});

test('D0.2.1 editing one block changes only that block', async ({ page }) => {
  const text = await readFile(path.join(SAMPLES, 'tables.md'), 'utf8');
  const id = await open(page, `First.\n\n${text}`);
  await type(page, 'First.', ' More.');
  await expect.poll(async () => (await read(page, id)).text).toBe(`First. More.\n\n${text}`);
});

test('D0.2.4 text typed without a connection is saved after it returns', async ({
  page,
  service,
}) => {
  const id = await open(page, 'one\n\ntwo\n');
  await service.stop();
  await type(page, 'one', ' A');
  await expect(status(page)).toHaveText('Not saved: no connection');
  await type(page, 'two', ' B');
  await service.run();
  await expect(status(page)).toHaveText('Saved', { timeout: 20_000 });
  expect((await read(page, id)).text).toBe('one A\n\ntwo B\n');
});

test('D0.2.4 unsaved text is kept while another page is open', async ({ page, context }) => {
  const id = await open(page, 'one\n');
  await page.route('**/api/documents/*/{draft,versions}', (route) => route.abort());
  await type(page, 'one', ' A');
  await expect(status(page)).toHaveText('Not saved: no connection');
  await leave(page);
  const notice = page.getByText('Not saved yet: Concept');
  await expect(notice).toBeVisible();
  await notice.getByRole('link').click();
  await expect(editor(page)).toHaveText('one A');
  await page.unroute('**/api/documents/*/{draft,versions}');
  await context.setOffline(true);
  await context.setOffline(false);
  await expect(status(page)).toHaveText('Saved');
  await leave(page);
  await expect(notice).toHaveCount(0);
  expect((await read(page, id)).text).toBe('one A\n');
});

test('a document with unsaved text is not moved to the trash', async ({ page }) => {
  const id = await open(page, 'one\n');
  const inFolder = await ask<{ id: number }>(page, 'POST', '/api/folders', {
    name: 'Notes',
    parent_id: null,
  });
  await ask(page, 'PATCH', `/api/documents/${id}`, { folder_id: inFolder.id });
  await page.goto(`/d/${id}`);
  const requests = '**/api/documents/*/{draft,versions}';
  await page.route(requests, (route) => route.abort());
  await type(page, 'one', ' UNSAVED');
  await expect(status(page)).toHaveText('Not saved: no connection');
  const refusal = page.getByText('“Concept” has text that is not saved yet, so');
  const toTrash = async (name: string) => {
    await page.getByLabel(`Actions: ${name}`).click();
    await page.getByRole('main').getByRole('button', { name: 'Move to trash' }).click();
  };
  await toTrash('Concept');
  await expect(refusal).toBeVisible();
  await expect(editor(page)).toHaveText('one UNSAVED');

  await leave(page);
  await toTrash('Notes');
  await page.getByRole('dialog').getByRole('button', { name: 'Move to trash' }).click();
  await expect(refusal).toBeVisible();

  await page.unroute(requests);
  await toTrash('Notes');
  await page.getByRole('dialog').getByRole('button', { name: 'Move to trash' }).click();
  await expect(page.getByText('No documents yet.')).toBeVisible();
  await expect(page.getByText('Not saved yet')).toHaveCount(0);
  await ask(page, 'POST', `/api/trash/folder/${inFolder.id}/recover`);
  expect((await read(page, id)).text).toBe('one UNSAVED\n');
});

test('D0.2.5 after a change on another device the user chooses the text', async ({ page }) => {
  const id = await open(page, 'one two three\n\nrest\n');
  const change = async (text: string) => {
    const { draft_revision } = await read(page, id);
    await ask(page, 'PUT', `/api/documents/${id}/draft`, { text, draft_revision });
  };
  await change('one two four\n\nrest\n');
  await type(page, 'rest', ' mine');
  await expect(
    page.getByRole('heading', { name: 'This document was changed on another device' }),
  ).toBeFocused();
  await expect(status(page)).toHaveText('Not saved: changed on another device');
  const difference = page.locator('.diff .markdown');
  await expect(difference.locator('p').first()).toHaveText('one two fourthree');
  await expect(difference.locator('p').last()).toHaveText('rest mine');
  expect((await read(page, id)).text).toBe('one two four\n\nrest\n');

  await page.getByRole('button', { name: 'Keep my text' }).click();
  await expect(editor(page)).toContainText('rest mine');
  await expect(status(page)).toHaveText('Saved');
  expect((await read(page, id)).text).toBe('one two three\n\nrest mine\n');
  expect(await reasons(page, id)).toEqual(['imported', 'conflict']);

  await change('other\n');
  await type(page, 'rest mine', ' too');
  await expect(page.getByRole('button', { name: 'Keep the other text' })).toBeVisible();
  await leave(page);
  const notice = page.getByText('Not saved yet: Concept');
  await notice.getByRole('link').click();
  await page.getByRole('button', { name: 'Keep the other text' }).click();
  await expect(editor(page)).toHaveText('other');
  await expect(status(page)).toHaveText('Saved');
});

test('a window in the background shows the newer text when the user returns', async ({ page }) => {
  const id = await open(page, 'one\n');
  await ask(page, 'PUT', `/api/documents/${id}/draft`, { text: 'two\n', draft_revision: 1 });
  await page.evaluate(() => window.dispatchEvent(new Event('focus')));
  await expect(editor(page)).toHaveText('two');
  await type(page, 'two', ' three');
  await expect.poll(async () => (await read(page, id)).text).toBe('two three\n');
});

test('a late answer about the text does not replace what was typed meanwhile', async ({ page }) => {
  const id = await open(page, 'one\n');
  let answer = () => {};
  const waiting = new Promise<void>((resolve) => (answer = resolve));
  await page.route(`**/api/documents/${id}`, async (route) => {
    const response = await route.fetch();
    await waiting;
    await route.fulfill({ response });
  });
  const asked = page.waitForRequest(`**/api/documents/${id}`);
  await page.evaluate(() => window.dispatchEvent(new Event('focus')));
  await asked;
  const saved = page.waitForResponse('**/draft');
  await type(page, 'one', ' A');
  await saved;
  await expect(status(page)).toHaveText('Saved');
  const answered = page.waitForResponse(`**/api/documents/${id}`);
  answer();
  await answered;
  await type(page, 'one A', ' B');
  await expect(editor(page)).toHaveText('one A B');
  await page.unroute(`**/api/documents/${id}`);
  await expect.poll(async () => (await read(page, id)).text).toBe('one A B\n');
});

test('D0.2.6 Cmd+S or Ctrl+S, leaving and closing create one version each', async ({ page }) => {
  const id = await open(page, 'one\n');
  const save = async () => {
    const answer = page.waitForResponse('**/versions');
    await page.keyboard.press('ControlOrMeta+s');
    await answer;
  };
  await type(page, 'one', ' A');
  await save();
  await save();
  expect(await reasons(page, id)).toEqual(['imported', 'saved']);

  await type(page, 'one A', ' B');
  await expect(status(page)).toHaveText('Saved');
  await page.getByRole('link', { name: 'History' }).click();
  await expect(page.getByRole('heading', { name: 'History: Concept' })).toBeVisible();
  await expect(page.getByRole('button', { name: /^Version 3 .*After leaving/ })).toBeVisible();
  await page.goBack();
  await expect(editor(page)).toHaveText('one A B');
  await page.goBack();
  expect(await reasons(page, id)).toEqual(['imported', 'saved', 'left']);

  await page.goto(`/d/${id}`);
  await type(page, 'one A B', ' C');
  await page.reload();
  await expect(editor(page)).toHaveText('one A B C');
  await expect.poll(() => reasons(page, id)).toEqual(['imported', 'saved', 'left', 'left']);
});

test('D0.2.6 a reloaded page shows the last words, also when they arrive late', async ({
  page,
}) => {
  const id = await open(page, 'one\n');
  // The server answers the new page before it has read the last request of the old one.
  const json = await read(page, id);
  await page.route(`**/api/documents/${id}`, (route) => route.fulfill({ json }), { times: 1 });
  await type(page, 'one', ' A');
  await page.reload();
  await expect(editor(page)).toHaveText('one A');
});

test('D0.2.6 the last words are saved when a page is closed during a slow request', async ({
  page,
}) => {
  const id = await open(page, 'one\n');
  const saving = page.waitForRequest('**/draft');
  await page.route('**/draft', () => {}); // it never arrives
  await type(page, 'one', ' A');
  await saving;
  await page.keyboard.type(' B');
  await page.reload();
  await expect(editor(page)).toBeVisible();
  await expect.poll(async () => (await read(page, id)).text).toBe('one A B\n');
});

test('UC-8 versions are compared, and an old one is restored', async ({ page, isMobile }) => {
  const id = await open(page, 'The first text.\n\nSame.\n');
  for (const text of ['The second text.\n\nSame.\n', 'The third text.\n\nSame.\n']) {
    const { draft_revision } = await read(page, id);
    const body = { reason: 'saved', draft: { text, draft_revision } };
    await ask(page, 'POST', `/api/documents/${id}/versions`, body);
  }
  await page.getByRole('link', { name: 'History' }).click();
  const version = page.getByRole('region', { name: 'The version' });
  const difference = version.locator('.diff .markdown > :first-child');
  if (isMobile) {
    await expect(version).toBeHidden();
    await page.getByRole('button', { name: /^Version 3/ }).click();
  }
  await expect(difference).toHaveText('The secondthird text.');
  await expect(version.getByText('The current text', { exact: true })).toBeVisible();

  await page.getByRole('button', { name: /^Version 1/ }).click();
  await expect(version.getByRole('heading', { name: 'Version 1' })).toBeVisible();
  await version.getByLabel('compared with').selectOption('the current text');
  await expect(difference).toHaveText('The firstthird text.');
  await version.getByLabel('compared with').selectOption('version 2');
  await expect(difference).toHaveText('The firstsecond text.');

  await version.getByRole('button', { name: 'Restore this version' }).click();
  await expect(version.getByRole('status')).toHaveText(
    'Version 4 was created with the text of version 1. All other versions are kept.',
  );
  await expect(page.getByRole('button', { name: /^Version 4 .*Restored version 1/ })).toBeVisible();
  await page.getByRole('link', { name: 'Back to the document' }).click();
  await expect(editor(page)).toContainText('The first text.');
});

test('UC-3 links, images, tasks and HTML in the text', async ({ page, context, isMobile }) => {
  const outside: string[] = [];
  await context.route(/example\.com/, (route) => {
    outside.push(route.request().url());
    return route.fulfill({ body: 'outside' });
  });
  const id = await open(
    page,
    '[site](https://example.com/a) and ![a cat](https://example.com/cat.png)\n\n' +
      '[inside](/settings) [[Another document]]\n\n- [ ] task\n\n<img src=x onerror=alert(1)>\n',
  );
  await expect(editor(page).locator('.image')).toHaveText(
    'Image: a cat (https://example.com/cat.png)',
  );
  await expect(editor(page).locator('img:not(.ProseMirror-separator)')).toHaveCount(0);
  await editor(page).getByRole('link', { name: 'inside' }).click();
  await expect(page).toHaveURL(new RegExp(`/d/${id}$`));

  if (!isMobile) {
    const popup = page.waitForEvent('popup');
    await editor(page)
      .getByRole('link', { name: 'site' })
      .click({ modifiers: ['ControlOrMeta'] });
    await expect((await popup).locator('body')).toHaveText('outside');
    expect(outside).toEqual(['https://example.com/a']);
  }
  await editor(page)
    .locator('li')
    .click({ position: { x: -14, y: 12 }, force: true });
  await expect.poll(async () => (await read(page, id)).text).toContain('- [x] task\n');
});

test('UC-2 an open document is renamed, moved and deleted', async ({ page }) => {
  await open(page, 'one\n');
  await ask(page, 'POST', '/api/folders', { name: 'Notes', parent_id: null });
  await page.reload();
  const act = async (name: string, action: string) => {
    await page.getByLabel(`Actions: ${name}`).click();
    await page.getByRole('main').getByRole('button', { name: action }).click();
  };
  await type(page, 'one', ' A');
  await act('Concept', 'Rename');
  await page.getByLabel('New name for Concept').fill('Idea');
  await page.keyboard.press('Enter');
  await expect(page.getByRole('heading', { name: 'Idea' })).toBeVisible();
  await expect(page).toHaveTitle('Idea — Clio Docs');
  await expect(editor(page)).toHaveText('one A');

  await act('Concept', 'Move to…');
  await page.getByLabel('Folder', { exact: true }).selectOption({ label: '\u2003Notes' });
  await page.getByRole('button', { name: 'Move', exact: true }).click();
  await expect(page.locator('.document .folder')).toHaveText('Notes');
  await act('Concept', 'Move to trash');
  await expect(page.getByRole('heading', { name: 'Notes' })).toBeVisible();
  await expect(page.getByText('This folder is empty.')).toBeVisible();
  await page.goBack();
  await expect(page.getByRole('heading', { name: 'Document not found' })).toBeVisible();
});

test('the menu is inside the screen of a narrow phone', async ({ page }) => {
  await open(page, 'one\n');
  await page.getByText('one').click();
  for (const width of [320, 360, 390]) {
    await page.setViewportSize({ width, height: 700 });
    const summary = page.getByLabel('Actions: Concept');
    await summary.click();
    const items = page.locator('.document .menu-items');
    await expect(items.getByRole('button', { name: 'Rename' })).toBeInViewport({ ratio: 1 });
    await expect(items.getByRole('button', { name: 'Move to trash' })).toBeInViewport({ ratio: 1 });
    await summary.click();
    await expect(items).toBeHidden();
  }
});

test('D0.2.3 the exported file has the last words', async ({ page }) => {
  await open(page, 'one\r\n\r\ntwo');
  await type(page, 'one', ' A');
  const download = page.waitForEvent('download');
  await page.getByRole('button', { name: 'Download .md' }).click();
  expect(await readFile(await (await download).path(), 'utf8')).toBe('one A\r\n\r\ntwo');
});
