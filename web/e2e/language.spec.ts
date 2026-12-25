import type { Page } from '@playwright/test';

import { expect, signIn, test } from './server';

test.use({ locale: 'uk-UA', timezoneId: 'Europe/Kyiv' });

/** Everything a user can see or hear on the page: text, labels, titles, the browser's messages. */
async function allTexts(page: Page): Promise<string> {
  return page.evaluate(() => {
    const elements = [...document.querySelectorAll<HTMLElement>('*')];
    const attributes = elements.flatMap((element) =>
      ['aria-label', 'title', 'placeholder', 'alt'].map((name) => element.getAttribute(name) ?? ''),
    );
    return [document.title, document.body.innerText, ...attributes].join('\n');
  });
}

test('D0.1.6 texts and dates are in English in a browser set to Ukrainian', async ({
  page,
  browser,
  baseURL,
}) => {
  const seen: string[] = [];
  await page.goto('/');
  expect(await page.evaluate(() => navigator.language)).toBe('uk-UA');
  await expect(page.locator('html')).toHaveAttribute('lang', 'en');

  await page.getByRole('button', { name: 'Sign in' }).click();
  await expect(page.getByRole('alert')).toHaveText('Enter the password.');
  await expect(page.locator('form')).toHaveJSProperty('noValidate', true);
  seen.push(await allTexts(page));
  await signIn(page, 'wrong');
  await expect(page.getByRole('alert')).toContainText('Wrong password');
  seen.push(await allTexts(page));
  await signIn(page);
  await expect(page.getByRole('heading', { name: 'Library' })).toBeVisible();
  seen.push(await allTexts(page));

  const other = await browser.newContext({ baseURL });
  const otherPage = await other.newPage();
  await otherPage.goto('/');
  await signIn(otherPage);
  await expect(otherPage.getByRole('heading', { name: 'Library' })).toBeVisible();
  await other.close();

  // Ten days later the other device has a date instead of "Today".
  await page.clock.setFixedTime(Date.now() + 10 * 24 * 60 * 60 * 1000);
  await page.getByRole('link', { name: 'Settings' }).click();
  await expect(
    page.getByRole('cell', { name: /^\d{1,2} [A-Z][a-z]{2,3} \d{4}, \d\d:\d\d$/ }),
  ).toHaveCount(1);
  seen.push(await allTexts(page));

  for (const text of seen) {
    expect(text.length).toBeGreaterThan(20);
    expect(text).not.toMatch(/[\u0400-\u04ff]/);
  }
});
