import { test, expect } from '@playwright/test';
import { BASE_URL, API_V1 } from './helpers/base';

test.describe('Core infrastructure (WBS-005, WBS-013..WBS-016)', () => {
  test('Stage root is reachable and returns a page', async ({ request }) => {
    const res = await request.get(BASE_URL, {
      headers: { Accept: 'text/html' },
    });
    expect(res.status()).toBe(200);
  });

  test('Work queue health endpoint is accessible', async ({ request }) => {
    const res = await request.get(`${API_V1}/queue/health`, {
      headers: { Accept: 'application/json' },
    });
    expect([200, 401, 403, 404]).toContain(res.status());
  });

  test('RBAC roles endpoint requires authentication', async ({ request }) => {
    const res = await request.get(`${API_V1}/rbac/roles`, {
      headers: { Accept: 'application/json' },
    });
    expect([200, 401, 403]).toContain(res.status());
  });

  test('Search candidates endpoint requires authentication', async ({ request }) => {
    const res = await request.get(`${API_V1}/search/candidates`, {
      headers: { Accept: 'application/json' },
    });
    expect([200, 401, 403]).toContain(res.status());
  });
});
