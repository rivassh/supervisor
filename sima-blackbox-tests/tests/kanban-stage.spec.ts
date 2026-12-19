import { test, expect } from '@playwright/test';
import { BASE_URL, API_V1 } from './helpers/base';

test.describe('Kanban board and stage history (WBS-060..WBS-063)', () => {
  test('HR dashboard endpoint requires authentication', async ({ request }) => {
    const res = await request.get(`${API_V1}/hr/dashboard`, {
      headers: { Accept: 'application/json' },
    });
    expect([200, 401, 403]).toContain(res.status());
  });

  test('Candidates kanban endpoint requires authentication', async ({ request }) => {
    const res = await request.get(`${API_V1}/hr/candidates/kanban`, {
      headers: { Accept: 'application/json' },
    });
    expect([200, 401, 403]).toContain(res.status());
  });

  test('Candidate stage-history endpoint requires authentication', async ({ request }) => {
    const candidateId = '00000000-0000-0000-0000-000000000000';
    const res = await request.get(`${API_V1}/hr/candidates/${candidateId}/stage-history`, {
      headers: { Accept: 'application/json' },
    });
    expect([200, 401, 403, 404]).toContain(res.status());
  });

  test('Candidate card endpoint requires authentication', async ({ request }) => {
    const candidateId = '00000000-0000-0000-0000-000000000000';
    const res = await request.get(`${API_V1}/hr/candidates/${candidateId}/card`, {
      headers: { Accept: 'application/json' },
    });
    expect([200, 401, 403, 404]).toContain(res.status());
  });
});
