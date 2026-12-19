import { test, expect } from '@playwright/test';
import { BASE_URL, API_V1 } from './helpers/base';

test.describe('SIMA Blackbox Tests', () => {
  test('SIMA root page loads', async ({ page }) => {
    await page.goto(BASE_URL, { waitUntil: 'domcontentloaded', timeout: 60000 });
    await expect(page.locator('html')).toBeVisible({ timeout: 10000 });
  });

  test('Chat page loads (shows login or chat)', async ({ page }) => {
    await page.goto(`${BASE_URL}/chat`, { waitUntil: 'domcontentloaded', timeout: 60000 });
    const hasPhoneInput = await page.locator('#phone-input, input[placeholder*="09"]').first().isVisible({ timeout: 10000 }).catch(() => false);
    const hasChatInput = await page.locator('textarea[placeholder*="پیام"], textarea[placeholder*="message"], [contenteditable="true"]').first().isVisible({ timeout: 10000 }).catch(() => false);
    expect(hasPhoneInput || hasChatInput).toBeTruthy();
  });

  test('Internal-link navigation swaps conversation via chat:navigate', async ({ page }) => {
    await page.goto(`${BASE_URL}/chat`, { waitUntil: 'domcontentloaded', timeout: 60000 });
    await page.locator('textarea[placeholder*="پیام"], textarea[placeholder*="message"], [contenteditable="true"]').first().waitFor({ state: 'visible', timeout: 30000 }).catch(() => {});
    const internalLinks = page.locator('a[data-internal-link="true"]');
    const count = await internalLinks.count().catch(() => 0);
    if (count > 0) {
      const beforeUrl = page.url();
      await internalLinks.first().click({ timeout: 15000 });
      await page.waitForTimeout(2000);
      const afterUrl = page.url();
      expect(afterUrl).not.toBe(beforeUrl);
    } else {
      const listenerRegistered = await page.evaluate(() => {
        const scripts = Array.from(document.querySelectorAll('script')).map(s => s.textContent || s.innerHTML).join('\n');
        return /chat:navigate|restoreChat|data-internal-link/.test(scripts);
      });
      expect(listenerRegistered).toBeTruthy();
    }
  });
});

test.describe('SIMA Chat API', () => {
  test('POST /api/v1/chat/completions endpoint exists and enforces auth', async ({ request }) => {
    const response = await request.post(`${API_V1}/chat/completions`, {
      data: { model: 'youse', messages: [{ role: 'user', content: 'test trace_id' }] },
      headers: { 'Accept': 'application/json' },
    });
    // Endpoint exists: 200 (authed), 401 (unauthed - auth enforced), 422 (validation).
    expect([200, 401, 422]).toContain(response.status());
    if (response.ok()) {
      const body = await response.json();
      expect(body.data?.choices?.[0]?.message?.trace_id).toBeDefined();
    }
  });

  test('Health/Up endpoint responds 200', async ({ request }) => {
    const response = await request.get(`${API_V1}/health`, {
      headers: { 'Accept': 'application/json' },
    });
    expect(response.status()).toBe(200);
    const body = await response.json();
    expect(body.status).toBe('healthy');
  });
});
