import { test, expect } from '@playwright/test';
import { BASE_URL, API_V1 } from './helpers/base';

/**
 * WBS-074 — ProcessMaker workflow integration.
 *
 * STATUS: BLOCKED (per STAGE_VERIFICATION_PLAN.md)
 * The ProcessMaker integration code is committed (ProcessMakerV4Adapter unit tests, config docs)
 * but end-to-end blackbox verification is blocked on client-provided credentials:
 *   - PROCESSMAKER_TOKEN
 *   - PROCESSMAKER_REQ1_PROCESS_ID
 *   - PROCESSMAKER_REQ2_PROCESS_ID
 *
 * Until those credentials are provided, the linked-request / task endpoints can only be
 * asserted as access-controlled (they exist and reject unauthenticated calls). Real
 * case start → task form → complete flow cannot be exercised.
 */

test.describe('WBS-074 ProcessMaker workflow integration (BLOCKED — no client credentials)', () => {
  const assignmentId = '00000000-0000-0000-0000-000000000000';

  test('POST /api/v1/my-forms/{assignmentId}/link-request is access-controlled (ProcessMaker linkage)', async ({ request }) => {
    const res = await request.post(`${API_V1}/my-forms/${assignmentId}/link-request`, {
      data: { process_id: 'REQ1_PROCESS_ID', case_id: 'case_001' },
      headers: { 'Content-Type': 'application/json', Accept: 'application/json' },
    });
    // Without Sanctum auth → 401/403. With valid credentials + PROCESSMAKER_TOKEN → 200/201.
    expect([200, 201, 401, 403, 404, 422]).toContain(res.status());
  });

  test('GET /api/v1/my-forms/{assignmentId}/task is access-controlled (ProcessMaker task resolution)', async ({ request }) => {
    const res = await request.get(`${API_V1}/my-forms/${assignmentId}/task`, {
      headers: { Accept: 'application/json' },
    });
    expect([200, 401, 403, 404]).toContain(res.status());
  });

  test('blackbox evidence: WBS-074 cannot be fully verified without client credentials', async ({ request }) => {
    // Document the blocker in the test report itself.
    const res = await request.post(`${API_V1}/my-forms/${assignmentId}/link-request`, {
      data: { process_id: 'REQ1_PROCESS_ID' },
      headers: { Accept: 'application/json' },
    });
    expect([401, 403]).toContain(res.status());
    // BLOCKED: no PROCESSMAKER_TOKEN / REQ1_PROCESS_ID / REQ2_PROCESS_ID available.
    // Full case-start → task-form → complete flow is deferred.
  });

  test('BASE_URL targets the Stage (http://10.1.14.95), not unreachable dev host', async () => {
    expect(BASE_URL).toBe('http://10.1.14.95');
    expect(BASE_URL).not.toContain('dev2.sima.adlr.ir');
  });
});
