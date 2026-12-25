import { expect, PASSWORD, signIn, test } from './server';

test('D0.1.3 the right password opens the library', async ({ page }) => {
  await page.goto('/');
  await expect(page).toHaveTitle('Sign in — Clio Docs');
  await expect(page.getByLabel('Password')).toBeFocused();
  await page.keyboard.type(PASSWORD);
  await page.keyboard.press('Enter');
  await expect(page.getByRole('heading', { name: 'Library' })).toBeVisible();
  await page.reload();
  await expect(page.getByRole('heading', { name: 'Library' })).toBeVisible();
});

test('D0.1.3 after five wrong passwords this address waits and another can sign in', async ({
  page,
  browser,
  baseURL,
}) => {
  await page.goto('/');
  const error = page.getByRole('alert');
  for (let attempt = 1; attempt <= 5; attempt += 1) {
    const answer = page.waitForResponse('**/api/login');
    await signIn(page, `wrong ${attempt}`);
    expect((await answer).status()).toBe(401);
    await expect(error).toHaveText('Wrong password. Please try again.');
    await expect(page.getByLabel('Password')).toBeFocused();
    await expect(page.getByLabel('Password')).toHaveValue('');
  }
  await signIn(page);
  await expect(error).toHaveText(/^Too many wrong passwords\. You can try again at \d\d:\d\d\.$/);

  const other = await browser.newContext({
    baseURL,
    extraHTTPHeaders: { 'X-Forwarded-For': '100.64.0.2' },
  });
  const otherPage = await other.newPage();
  await otherPage.goto('/');
  await signIn(otherPage);
  await expect(otherPage.getByRole('heading', { name: 'Library' })).toBeVisible();
  await other.close();
});

test('an empty password is not sent', async ({ page }) => {
  await page.goto('/');
  await page.getByRole('button', { name: 'Sign in' }).click();
  await expect(page.getByRole('alert')).toHaveText('Enter the password.');
  await expect(page.getByLabel('Password')).toBeFocused();
});

test('a lost connection keeps the password, and it can be sent again', async ({
  page,
  service,
}) => {
  await page.goto('/');
  await expect(page.getByLabel('Password')).toBeVisible();
  await service.stop();
  await signIn(page);
  await expect(page.getByRole('alert')).toContainText('does not answer');
  await expect(page.getByLabel('Password')).toHaveValue(PASSWORD);
  await service.run();
  await page.getByRole('button', { name: 'Sign in' }).click();
  await expect(page.getByRole('heading', { name: 'Library' })).toBeVisible();
});

test('the address is kept through the sign-in', async ({ page }) => {
  await page.goto('/settings');
  await signIn(page);
  await expect(page.getByRole('heading', { name: 'Settings' })).toBeVisible();
  await expect(page).toHaveURL(/\/settings$/);
});
