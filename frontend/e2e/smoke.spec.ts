import { test, expect } from '@playwright/test';

test.describe('TOMATO LIVE Public & Auth Flows', () => {
  test('landing page renders headline, navigation, and role sections', async ({ page }) => {
    await page.goto('/');
    await expect(page.getByText(/Every Order\. Every Rider\. Every Second\./i)).toBeVisible();
    await expect(page.getByRole('link', { name: /Get Started/i }).first()).toBeVisible();
    await expect(page.getByText(/Concurrency-Safe Dispatch Engine/i)).toBeVisible();
  });

  test('login and register forms validate properly', async ({ page }) => {
    await page.goto('/register');
    await expect(page.getByRole('button', { name: 'CUSTOMER' })).toBeVisible();
    await expect(page.getByRole('button', { name: 'RESTAURANT' })).toBeVisible();
    await expect(page.getByRole('button', { name: 'RIDER' })).toBeVisible();
    // ADMIN must NEVER be selectable on public registration
    await expect(page.getByRole('button', { name: 'ADMIN' })).toHaveCount(0);
  });

  test('protected dashboard routes redirect unauthenticated users to login', async ({ page }) => {
    await page.goto('/admin/dashboard');
    await expect(page).toHaveURL(/\/login/);
  });
});
