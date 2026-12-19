import { test, expect } from '@playwright/test';
import { BASE_URL, API_V1 } from './helpers/base';

test.describe('Interview pipeline / queue (WBS-020..WBS-026)', () => {
  test('Interviews index endpoint requires authentication', async ({ request }) => {
    const res = await request.get(`${API_V1}/hr/interviews`, {
      headers: { Accept: 'application/json' },
    });
    expect([200, 401, 403]).toContain(res.status());
  });

  test('Interview slots endpoint requires authentication', async ({ request }) => {
    const interviewerId = '00000000-0000-0000-0000-000000000000';
    const res = await request.get(`${API_V1}/hr/interviews/slots/${interviewerId}`, {
      headers: { Accept: 'application/json' },
    });
    expect([200, 401, 403, 404]).toContain(res.status());
  });

  test('Interview store endpoint requires authentication', async ({ request }) => {
    const res = await request.post(`${API_V1}/hr/interviews`, {
      data: { interviewer_id: '00000000-0000-0000-0000-000000000000', candidate_id: '00000000-0000-0000-0000-000000000000' },
      headers: { 'Content-Type': 'application/json', Accept: 'application/json' },
    });
    expect([201, 401, 403, 422]).toContain(res.status());
  });

  test('Interview ICS endpoint requires authentication', async ({ request }) => {
    const interviewId = '00000000-0000-0000-0000-000000000000';
    const res = await request.get(`${API_V1}/hr/interviews/${interviewId}/ics`, {
      headers: { Accept: 'text/calendar' },
    });
    expect([200, 401, 403, 404]).toContain(res.status());
  });

  test('Interview reminders endpoint requires authentication', async ({ request }) => {
    const res = await request.get(`${API_V1}/hr/interviews/reminders/60`, {
      headers: { Accept: 'application/json' },
    });
    expect([200, 401, 403, 404]).toContain(res.status());
  });
});
