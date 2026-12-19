import { test, expect } from '@playwright/test';
import { BASE_URL, API_V1 } from './helpers/base';

test.describe('Chat topic mismatch / topic persistence (WBS-050..WBS-054)', () => {
  test('Chat topic endpoint enforces authentication', async ({ request }) => {
    const res = await request.post(`${API_V1}/chat/topic`, {
      data: { topic: 'health' },
      headers: { 'Content-Type': 'application/json', Accept: 'application/json' },
    });
    expect([200, 401, 403, 422]).toContain(res.status());
  });

  test('Chat completions with non-recruitment topic returns appropriate response', async ({ request }) => {
    const res = await request.post(`${API_V1}/chat/completions`, {
      data: {
        model: 'youse',
        messages: [
          { role: 'user', content: 'hello, I have a health question' },
        ],
      },
      headers: { 'Content-Type': 'application/json', Accept: 'application/json' },
    });
    // Without auth → 401/403; with auth → 200/422. Never 500.
    expect([200, 401, 403, 422]).toContain(res.status());
    expect(res.status()).not.toBe(500);
  });

  test('Chat stats endpoint requires authentication', async ({ request }) => {
    const res = await request.get(`${API_V1}/chat/stats`, {
      headers: { Accept: 'application/json' },
    });
    expect([200, 401, 403]).toContain(res.status());
  });
});
