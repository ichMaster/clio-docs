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
