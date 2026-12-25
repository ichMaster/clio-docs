import type { Browser, Page } from '@playwright/test';

import { expect, signIn, test } from './server';

const PHONE = 'Mozilla/5.0 (iPhone; CPU iPhone OS 19_2 like Mac OS X) Version/19.2 Safari/604.1';

/** A second device: its own cookies and its own name in the list. */
async function openPhone(browser: Browser, baseURL: string | undefined): Promise<Page> {
  const context = await browser.newContext({ baseURL, userAgent: PHONE });
  const page = await context.newPage();
  await page.goto('/');
  await signIn(page);
  await expect(page.getByRole('heading', { name: 'Library' })).toBeVisible();
  return page;
}

async function openSettings(page: Page): Promise<void> {
  await page.goto('/');
  await signIn(page);
  await page.getByRole('link', { name: 'Settings' }).click();
  await expect(page.getByRole('heading', { name: 'Settings' })).toBeFocused();
}

test('D0.1.4 the session survives a restart of the service', async ({ page, service }) => {
  await openSettings(page);
  await service.restart();
  await page.reload();
  await expect(page.getByRole('row', { name: 'This device' })).toBeVisible();
});

test('D0.1.4 a device signed out from another one has to enter the password again', async ({
  page,
  browser,
  baseURL,
}) => {
  const phone = await openPhone(browser, baseURL);
  await openSettings(page);
  await page.getByRole('button', { name: 'Sign out: iPhone, Safari' }).click();
  await expect(page.getByRole('status')).toHaveText('iPhone, Safari is signed out.');
  await expect(page.getByRole('button', { name: /^Sign out: / })).toHaveCount(1);

  await phone.getByRole('link', { name: 'Settings' }).click();
  await expect(phone.getByLabel('Password')).toBeVisible();
  await phone.reload();
  await expect(phone.getByLabel('Password')).toBeVisible();
  await phone.context().close();
});

test('a double click signs out one device, not also the next in the list', async ({
  page,
  browser,
  baseURL,
}) => {
  const first = await openPhone(browser, baseURL);
  const second = await openPhone(browser, baseURL);
  await openSettings(page);
  const buttons = page.getByRole('button', { name: 'Sign out: iPhone, Safari' });
  await expect(buttons).toHaveCount(2);
  await buttons.first().scrollIntoViewIfNeeded();
  const box = await buttons.first().boundingBox();
  if (!box) throw new Error('the button is not on the screen');
  const place = [box.x + box.width / 2, box.y + box.height / 2] as const;
  await page.mouse.click(...place);
  await expect(page.getByRole('status')).toHaveText('iPhone, Safari is signed out.');
  await page.mouse.click(...place);

  await page.reload();
  await expect(buttons).toHaveCount(1);
  // The list starts with the device used last, so the first button belonged to the second phone.
  await second.reload();
  await expect(second.getByLabel('Password')).toBeVisible();
  await first.reload();
  await expect(first.getByRole('heading', { name: 'Library' })).toBeVisible();
  await first.context().close();
  await second.context().close();
});

test('signing out on this device', async ({ page }) => {
  await openSettings(page);
  await page.getByRole('button', { name: /^Sign out: .*This device$/ }).click();
  await expect(page.getByLabel('Password')).toBeFocused();
  await page.goBack();
  await expect(page.getByLabel('Password')).toBeVisible();
});

test('signing out on all devices', async ({ page, browser, baseURL }) => {
  const phone = await openPhone(browser, baseURL);
  await openSettings(page);
  await page.getByRole('button', { name: 'Sign out on all devices' }).click();
  await expect(page.getByLabel('Password')).toBeVisible();
  await phone.reload();
  await expect(phone.getByLabel('Password')).toBeVisible();
  await phone.context().close();
});

test('a failed request says so, and the list stays', async ({ page, service }) => {
  await openSettings(page);
  await expect(page.getByRole('row', { name: 'This device' })).toBeVisible();
  await service.stop();
  await page.getByRole('button', { name: 'Sign out on all devices' }).click();
  await expect(page.getByRole('alert')).toContainText('does not answer');
  await expect(page.getByRole('row', { name: 'This device' })).toBeVisible();
  await page.getByRole('link', { name: 'Library', exact: true }).click();
  await service.run();
  await page.getByRole('button', { name: 'Try again' }).click();
  await expect(page.getByRole('heading', { name: 'Library' })).toBeVisible();
});

test('nothing is wider than the screen, and controls on a phone are large enough', async ({
  page,
  isMobile,
}) => {
  await page.goto('/');
  const checkSizes = async () => {
    const overflow = await page.evaluate(
      () => document.documentElement.scrollWidth - document.documentElement.clientWidth,
    );
    expect(overflow).toBe(0);
    if (!isMobile) return;
    for (const control of await page.locator(':is(button, input, a, summary):visible').all()) {
      const box = await control.boundingBox();
      expect(Math.min(box?.width ?? 0, box?.height ?? 0)).toBeGreaterThanOrEqual(44);
    }
  };
  await expect(page.getByLabel('Password')).toBeVisible();
  await checkSizes();
  await signIn(page);
  for (const name of ['Outer', 'A long name of a folder that needs more than one line']) {
    await page.getByRole('button', { name: 'New folder' }).click();
    await page.getByLabel('Name', { exact: true }).fill(name);
    await checkSizes();
    await page.keyboard.press('Enter');
    await page.getByLabel(`Actions: ${name}`).click();
    await checkSizes();
    await page.getByRole('main').getByRole('link', { name }).click();
    await expect(page.getByRole('heading', { name })).toBeVisible();
    await checkSizes();
  }
  await page.getByRole('main').getByRole('button', { name: 'New document' }).click();
  await page.getByLabel('Name', { exact: true }).fill('A document with a long name '.repeat(5));
  await page.keyboard.press('Enter');
  await page.locator('.ProseMirror').fill(`${'word '.repeat(50)}${'long'.repeat(50)}`);
  await checkSizes();
  await page.getByRole('link', { name: 'History' }).click();
  await page.getByRole('button', { name: /^Version 2/ }).click();
  await expect(page.locator('.diff')).toBeVisible();
  await checkSizes();
  await page.getByRole('link', { name: 'Settings' }).click();
  await expect(page.getByRole('row', { name: 'This device' })).toBeVisible();
  await checkSizes();
});

test('UC-9 a token is shown once, works for an agent and can be revoked', async ({ page }) => {
  await page.goto('/settings');
  await signIn(page);
  await page.getByRole('button', { name: 'Create token' }).click();
  await expect(page.getByText('Enter a name', { exact: false })).toBeVisible();
  await page.getByLabel('Name of the new token').fill('Claude Code on my laptop');
  await page.getByRole('button', { name: 'Create token' }).click();
  await expect(page.getByText('it will not be shown again', { exact: false })).toBeVisible();
  const token = await page
    .locator('code')
    .filter({ hasText: /^clio_/ })
    .innerText();
  const address = await page
    .locator('code')
    .filter({ hasText: /\/mcp$/ })
    .innerText();
  await expect(page.locator('code').last()).toContainText(`Bearer ${token}`);
  // The tests use an address without HTTPS on purpose: there the browser has no clipboard object.
  await page.evaluate(() => Object.defineProperty(navigator, 'clipboard', { value: undefined }));
  await page.getByRole('button', { name: 'Copy: Token' }).click();
  await expect(page.getByRole('button', { name: 'Copy: Token' })).toHaveText('Copied');
  await page.getByLabel('Name of the new token').press('ControlOrMeta+V');
  await expect(page.getByLabel('Name of the new token')).toHaveValue(token);

  const list = async () => {
    const headers = {
      Authorization: `Bearer ${token}`,
      'Content-Type': 'application/json',
      Accept: 'application/json, text/event-stream',
    };
    const body = JSON.stringify({ jsonrpc: '2.0', id: 1, method: 'tools/list' });
    return (await fetch(address, { method: 'POST', headers, body })).status;
  };
  expect(await list()).toBe(200);

  await page.getByLabel('Name of the new token').fill('Claude Code on my laptop');
  await page.getByRole('button', { name: 'Create token' }).click();
  await expect(
    page.getByText('There is already a token with this name', { exact: false }),
  ).toBeVisible();

  await page.reload();
  const row = page.getByRole('row', { name: /Claude Code on my laptop/ });
  await expect(row).toContainText('Today');
  await expect(page.getByText(token)).toHaveCount(0);
  await row.getByRole('button', { name: 'Revoke' }).click();
  await page.getByRole('dialog').getByRole('button', { name: 'Revoke' }).click();
  await expect(row).toHaveCount(0);
  expect(await list()).toBe(401);
});

test('UC-9 an agent gets the public address, whatever address the user has opened', async ({
  page,
}) => {
  await page.goto('/settings');
  await signIn(page);
  await page.route('**/api/agent-tokens', async (route) => {
    if (route.request().method() !== 'POST') return route.continue();
    const response = await route.fetch();
    const token = (await response.json()) as object;
    const mcp_address = 'https://docs.example.com/mcp';
    await route.fulfill({ response, json: { ...token, mcp_address } });
  });
  await page.getByLabel('Name of the new token').fill('Claude Code');
  await page.getByRole('button', { name: 'Create token' }).click();
  await expect(page.locator('.created code')).toHaveText([
    /^clio_/,
    'https://docs.example.com/mcp',
    /clio-docs https:\/\/docs\.example\.com\/mcp --header/,
  ]);
});
