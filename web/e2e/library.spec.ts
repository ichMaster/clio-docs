import { readFile } from 'node:fs/promises';
import path from 'node:path';

import type { Page } from '@playwright/test';

import { expect, signIn, test } from './server';

const SAMPLES = path.resolve(import.meta.dirname, '../../samples');

test.beforeEach(async ({ page }) => {
  await page.goto('/');
  await signIn(page);
  await expect(page.getByRole('heading', { name: 'Library' })).toBeVisible();
});

const row = (page: Page, name: string) =>
  page.getByRole('main').getByRole('row').filter({ hasText: name });

// Every helper waits for its result: until then the page is about to be replaced by the next one.

async function create(page: Page, kind: 'folder' | 'document', name: string): Promise<void> {
  await page.getByRole('button', { name: `New ${kind}` }).click();
  await page.getByLabel('Name', { exact: true }).fill(name);
  await page.keyboard.press('Enter');
  if (kind === 'folder') await expect(row(page, name)).toBeVisible();
  else await expect(page).toHaveURL(/\/d\/\d+$/);
}

async function openFolder(page: Page, name: string): Promise<void> {
  await row(page, name).getByRole('link').click();
  await expect(page.getByRole('heading', { name })).toBeFocused();
}

async function openTrash(page: Page): Promise<void> {
  await page.getByRole('link', { name: 'Trash' }).click();
  await expect(page.getByRole('heading', { name: 'Trash' })).toBeVisible();
}

async function act(page: Page, name: string, action: string): Promise<void> {
  await page.getByLabel(`Actions: ${name}`).click();
  await row(page, name).getByRole('button', { name: action }).click();
}

async function importFile(page: Page, name: string, buffer: Buffer): Promise<void> {
  await page.getByRole('button', { name: 'Import Markdown' }).click();
  const file = { name, mimeType: 'text/markdown', buffer };
  await page.getByLabel('Choose one or more .md files').setInputFiles(file);
  await page.getByRole('button', { name: 'Import', exact: true }).click();
}

test('UC-2 folders and documents are created, renamed, moved and deleted', async ({ page }) => {
  await create(page, 'folder', 'Notes');
  await create(page, 'folder', 'Plans');
  await openFolder(page, 'Notes');
  await create(page, 'document', 'First');
  await page.goBack();
  await expect(row(page, 'First')).toBeVisible();

  await act(page, 'First', 'Rename');
  await page.getByLabel('New name for First').fill('Renamed');
  await page.keyboard.press('Enter');
  await expect(row(page, 'Renamed')).toBeVisible();

  await act(page, 'Renamed', 'Move to…');
  await page.getByLabel('Folder', { exact: true }).selectOption({ label: '\u2003Plans' });
  await page.getByRole('button', { name: 'Move', exact: true }).click();
  await expect(page.getByText('This folder is empty.')).toBeVisible();

  await page.getByRole('main').getByRole('link', { name: 'Library' }).click();
  await expect(row(page, 'Plans')).toContainText('1 document');
  await act(page, 'Plans', 'Move to trash');
  await expect(page.getByRole('dialog')).toContainText('The folder contains 1 document.');
  await page.getByRole('button', { name: 'Cancel' }).click();
  await expect(row(page, 'Plans')).toBeVisible();
  await act(page, 'Plans', 'Move to trash');
  await page.getByRole('dialog').getByRole('button', { name: 'Move to trash' }).click();
  await expect(row(page, 'Plans')).toHaveCount(0);

  await openTrash(page);
  await expect(row(page, 'Plans')).toContainText('folder, 1 document');
  await expect(row(page, 'Plans')).toContainText('in 30 days');
  await page.getByRole('button', { name: 'Restore: Plans' }).click();
  await expect(page.getByText('The trash is empty.')).toBeVisible();
  await page.goto('/');
  await openFolder(page, 'Plans');
  await expect(row(page, 'Renamed')).toBeVisible();
});

test('UC-2 Escape leaves a name as it was', async ({ page }) => {
  await create(page, 'folder', 'Notes');
  await act(page, 'Notes', 'Rename');
  await page.getByLabel('New name for Notes').fill('Other');
  await page.keyboard.press('Escape');
  await expect(row(page, 'Notes')).toBeVisible();
  await page.reload();
  await expect(row(page, 'Notes')).toBeVisible();
});

test('UC-2 an item is removed for good only after a question', async ({ page }) => {
  await create(page, 'folder', 'One');
  await create(page, 'folder', 'Two');
  for (const name of ['One', 'Two']) {
    await act(page, name, 'Move to trash');
    await page.getByRole('dialog').getByRole('button', { name: 'Move to trash' }).click();
    await expect(row(page, name)).toHaveCount(0);
  }
  await openTrash(page);
  await page.getByRole('button', { name: 'Delete: One' }).click();
  await expect(page.getByRole('dialog')).toContainText('This cannot be undone.');
  await page.getByRole('button', { name: 'Delete permanently' }).click();
  await expect(row(page, 'One')).toHaveCount(0);
  await page.getByRole('button', { name: 'Empty the trash' }).click();
  await expect(page.getByRole('dialog')).toContainText('1 folder and 0 documents');
  await page.getByRole('button', { name: 'Delete permanently' }).click();
  await expect(page.getByText('The trash is empty.')).toBeVisible();
});

test('UC-2 an item is moved by dragging it', async ({ page, isMobile }) => {
  test.skip(isMobile, 'on a phone there is no sidebar to drag to');
  await create(page, 'folder', 'Inner');
  await create(page, 'folder', 'Outer');
  const sidebar = page.getByRole('navigation');
  await row(page, 'Inner')
    .getByRole('link')
    .dragTo(sidebar.getByRole('link', { name: 'Outer' }));
  await expect(row(page, 'Inner')).toHaveCount(0);
  await sidebar.getByRole('link', { name: 'Outer' }).click();
  await expect(row(page, 'Inner')).toBeVisible();

  const inner = sidebar.getByRole('link', { name: 'Inner' });
  await sidebar.getByRole('link', { name: 'Outer' }).dragTo(inner);
  await expect(page.getByRole('alert')).toContainText('cannot be moved into itself');
  await inner.dragTo(sidebar.getByRole('link', { name: 'Library' }));
  await expect(page.getByText('This folder is empty.')).toBeVisible();
});

test('D0.2.3 an imported file is downloaded without a change', async ({ page }) => {
  const original = await readFile(path.join(SAMPLES, 'windows.md'));
  await importFile(page, 'windows.md', original);
  await expect(page.getByRole('alert')).toHaveText('1 document imported.');
  await page.getByLabel('Actions: windows').click();
  const download = page.waitForEvent('download');
  await page.getByRole('link', { name: 'Download .md' }).click();
  const file = await download;
  expect(file.suggestedFilename()).toBe('windows.md');
  expect(await readFile(await file.path())).toEqual(original);
});

test('UC-12 several files and pasted text go to the open folder', async ({ page }) => {
  await create(page, 'folder', 'Notes');
  await openFolder(page, 'Notes');
  await page.getByRole('button', { name: 'Import Markdown' }).click();
  await page
    .getByLabel('Choose one or more .md files')
    .setInputFiles([path.join(SAMPLES, 'lists.md'), path.join(SAMPLES, 'tables.md')]);
  await page.getByLabel('Or paste Markdown text').fill('A line\n\n## The plan ##\n');
  await page.getByRole('button', { name: 'Import', exact: true }).click();
  await expect(page.getByRole('alert')).toHaveText('3 documents imported.');
  for (const name of ['lists', 'tables', 'The plan']) await expect(row(page, name)).toBeVisible();
});

test('UC-12 an import that breaks off says what is missing and keeps the pasted text', async ({
  page,
}) => {
  await page.getByRole('button', { name: 'Import Markdown' }).click();
  await page
    .getByLabel('Choose one or more .md files')
    .setInputFiles(['lists.md', 'tables.md', 'code.md'].map((name) => path.join(SAMPLES, name)));
  await page.getByLabel('Or paste Markdown text').fill('# The plan\n');
  let requests = 0;
  await page.route('**/api/documents', (route) =>
    ++requests === 1 ? route.continue() : route.abort(),
  );
  await page.getByRole('button', { name: 'Import', exact: true }).click();
  await expect(page.getByRole('alert')).toHaveText(
    '1 document imported. Not imported: “tables.md”, “code.md”, the pasted text. ' +
      'Clio Docs does not answer. Check the connection and try again.',
  );
  await expect(row(page, 'lists')).toBeVisible();
  await expect(page.getByLabel('Or paste Markdown text')).toHaveValue('# The plan\n');
  await page.unroute('**/api/documents');
  await page.getByRole('button', { name: 'Import', exact: true }).click();
  await expect(page.getByRole('alert')).toHaveText('1 document imported.');
  await expect(row(page, 'The plan')).toBeVisible();
  await expect(page.getByLabel('Or paste Markdown text')).toBeHidden();
});

test('UC-12 a file that is not UTF-8 is refused by name', async ({ page }) => {
  await importFile(page, 'old.md', Buffer.from([0xcf, 0xf0, 0xe8]));
  await expect(page.getByRole('alert')).toContainText(
    '“old.md” was not imported: it is not a UTF-8 text file.',
  );
  await page.reload();
  await expect(page.getByText('No documents yet.')).toBeVisible();
});

test('UC-12 the library is downloaded from Settings', async ({ page }) => {
  await page.getByRole('link', { name: 'Settings' }).click();
  const download = page.waitForEvent('download');
  await page.getByRole('link', { name: 'Download the library' }).click();
  expect((await download).suggestedFilename()).toMatch(/^clio-docs-\d{4}-\d\d-\d\d\.zip$/);
});

test('a late answer does not replace a newer page', async ({ page }) => {
  await create(page, 'folder', 'Notes');
  let allow = () => {};
  const isAllowed = new Promise<void>((resolve) => (allow = resolve));
  await page.route('**/api/trash', async (route) => {
    await isAllowed;
    await route.continue();
  });
  const request = page.waitForRequest('**/api/trash');
  const answer = page.waitForResponse('**/api/trash');
  await page.getByRole('link', { name: 'Trash' }).click();
  await request;
  await page.goBack();
  await expect(page).toHaveURL(/\/$/);
  allow();
  await answer;
  await expect(row(page, 'Notes')).toBeVisible();
  await expect(page.getByRole('heading', { name: 'Library' })).toBeVisible();
});
