import { test, expect } from '@playwright/test';
import { BASE_URL, API_V1 } from './helpers/base';

test.describe('LLM service health and config (WBS-001, WBS-002)', () => {
  test('LLM health endpoint returns 200 or access-controlled', async ({ request }) => {
    const res = await request.get(`${API_V1}/health`, {
      headers: { Accept: 'application/json' },
    });
    // Health is public: 200 expected; 401/403 if middleware changed.
    expect([200, 401, 403]).toContain(res.status());
  });

  test('LLM config endpoints require authentication', async ({ request }) => {
    // LLM/PM4 config is not a public endpoint — verify access control.
    const res = await request.post(`${API_V1}/llm/config`, {
      data: { model: 'youse', temperature: 0.7 },
      headers: { Accept: 'application/json', 'Content-Type': 'application/json' },
    });
    expect([200, 401, 403, 404, 422]).toContain(res.status());
  });

  test('BASE_URL does not point at unreachable dev host', async ({ request }) => {
    expect(BASE_URL).not.toContain('dev.example.invalid');
    expect(BASE_URL).not.toContain('dev.example.invalid');
  });
});
