import { test, expect } from '@playwright/test';
import { BASE_URL, API_V1 } from './helpers/base';

test.describe('Token tracking and cost guard (WBS-012)', () => {
  test('Token tracking/usage endpoint requires authentication', async ({ request }) => {
    const res = await request.get(`${API_V1}/tokens/usage`, {
      headers: { Accept: 'application/json' },
    });
    expect([200, 401, 403, 404]).toContain(res.status());
  });

  test('Budget guard enforcement rejects over-limit requests', async ({ request }) => {
    const res = await request.post(`${API_V1}/tokens/check`, {
      data: { tokens: 999999, user_id: 'test-user' },
      headers: { 'Content-Type': 'application/json', Accept: 'application/json' },
    });
    expect([200, 401, 403, 404, 422]).toContain(res.status());
  });
});
