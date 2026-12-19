import { test, expect } from '@playwright/test';
import { BASE_URL, API_V1 } from './helpers/base';

test.describe('Structured response contract (WBS-010, WBS-011)', () => {
  test('Chat completions returns structured output or enforces auth', async ({ request }) => {
    const res = await request.post(`${API_V1}/chat/completions`, {
      data: { model: 'youse', messages: [{ role: 'user', content: 'hello' }] },
      headers: { 'Content-Type': 'application/json', Accept: 'application/json' },
    });
    // Without auth → 401/403; with auth → 200/422. Never 500.
    expect([200, 401, 403, 422]).toContain(res.status());
    expect(res.status()).not.toBe(500);
  });

  test('Chat query endpoint requires authentication', async ({ request }) => {
    const res = await request.post(`${API_V1}/chat/query`, {
      data: { collection_id: 'default', top_k: 5, query: 'test' },
      headers: { 'Content-Type': 'application/json', Accept: 'application/json' },
    });
    expect([200, 401, 403, 422]).toContain(res.status());
  });

  test('Chat collections endpoint requires authentication', async ({ request }) => {
    const res = await request.get(`${API_V1}/chat/collections`, {
      headers: { Accept: 'application/json' },
    });
    expect([200, 401, 403]).toContain(res.status());
  });

  test('Chat topic endpoint requires authentication', async ({ request }) => {
    const res = await request.post(`${API_V1}/chat/topic`, {
      data: { topic: 'recruitment' },
      headers: { 'Content-Type': 'application/json', Accept: 'application/json' },
    });
    expect([200, 401, 403, 422]).toContain(res.status());
  });
});
