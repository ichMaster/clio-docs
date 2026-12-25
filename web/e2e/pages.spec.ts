import { expect, test } from './server';

test('the page opens', async ({ page }) => {
  await page.goto('/');
  await expect(page).toHaveTitle('Clio Docs');
  await expect(page.getByRole('heading', { name: 'Clio Docs' })).toBeVisible();
});
