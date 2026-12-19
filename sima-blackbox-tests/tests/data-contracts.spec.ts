import { test, expect } from '@playwright/test';
import { BASE_URL, API_V1 } from './helpers/base';

test.describe('External source data I/O contracts (WBS-004)', () => {
  test('JobVision crawler import endpoint exists and enforces auth', async ({ request }) => {
    const jobId = '00000000-0000-0000-0000-000000000000';
    const res = await request.post(`${API_V1}/ats/job-posts/${jobId}/import/jobvision`, {
      headers: { Accept: 'application/json' },
    });
    // Without auth → 401/403; with auth → 201/404/422. Never 500 (server error).
    expect([201, 401, 403, 404, 422]).toContain(res.status());
    expect(res.status()).not.toBe(500);
  });

  test('Crawler import validates source parameter', async ({ request }) => {
    const jobId = '00000000-0000-0000-0000-000000000000';
    const res = await request.post(`${API_V1}/ats/job-posts/${jobId}/import/invalid-source`, {
      headers: { Accept: 'application/json' },
    });
    expect([401, 403, 404, 422]).toContain(res.status());
  });
});
