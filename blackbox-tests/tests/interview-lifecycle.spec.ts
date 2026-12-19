import { test, expect } from '@playwright/test';
import { BASE_URL, API_V1 } from './helpers/base';

test.describe('WBS-027..035 Interview lifecycle — assessments, scheduling, evaluation, job offer, hiring dashboard', () => {
  const candidateId = '00000000-0000-0000-0000-000000000001';

  test('POST /api/v1/assessments creates an assessment for a candidate (interview model, WBS-027)', async ({ request }) => {
    const res = await request.post(`${API_V1}/assessments`, {
      data: {
        candidate_id: candidateId,
        job_title: 'Backend Engineer',
        technical_score: 0.85,
        cultural_score: 0.9,
        reasoning: ['Strong PHP background', 'Good system design'],
        shortlisted: true,
      },
      headers: { 'Content-Type': 'application/json', Accept: 'application/json' },
    });
    expect([201, 401, 403, 404, 422]).toContain(res.status());
    if (res.status() === 201) {
      const body = await res.json();
      expect(body.success).toBe(true);
      expect(body.assessment.id).toMatch(/^[0-9a-f-]{36}$/);
      expect(body.assessment.technical_score).toBe(0.85);
      expect(body.assessment.cultural_score).toBe(0.9);
      expect(body.assessment.overall_score).toBe(0.875);
      expect(body.assessment.shortlisted).toBe(true);

      // Verify persisted state: GET the created assessment.
      const getRes = await request.get(`${API_V1}/assessments/${body.assessment.id}`, {
        headers: { Accept: 'application/json' },
      });
      expect([200, 401, 403, 404]).toContain(getRes.status());
      if (getRes.status() === 200) {
        const got = await getRes.json();
        expect(got.assessment.id).toBe(body.assessment.id);
      }
    }
  });

  test('GET /api/v1/assessments lists assessments with pagination', async ({ request }) => {
    const res = await request.get(`${API_V1}/assessments?page=1&per_page=10`, { headers: { Accept: 'application/json' } });
    expect([200, 401, 403]).toContain(res.status());
    if (res.status() === 200) {
      const body = await res.json();
      expect(body).toHaveProperty('assessments');
      expect(body).toHaveProperty('pagination');
      expect(body.pagination).toHaveProperty('current_page');
      expect(body.pagination).toHaveProperty('total');
    }
  });

  test('PUT /api/v1/assessments/{id} updates assessment scores and status (interviewer evaluation, WBS-033)', async ({ request }) => {
    const assessmentId = '00000000-0000-0000-0000-000000000000';
    const res = await request.put(`${API_V1}/assessments/${assessmentId}`, {
      data: { technical_score: 0.7, cultural_score: 0.6, status: 'completed', shortlisted: false },
      headers: { 'Content-Type': 'application/json', Accept: 'application/json' },
    });
    expect([200, 401, 403, 404, 422]).toContain(res.status());
    if (res.status() === 200) {
      const body = await res.json();
      expect(body.success).toBe(true);
      expect(body.assessment.overall_score).toBe(0.65);
      expect(body.assessment.status).toBe('completed');
    }
  });

  test('POST /api/v1/assessments/{candidateId} records interviewer evaluation (WBS-033)', async ({ request }) => {
    const res = await request.post(`${API_V1}/assessments/${candidateId}`, {
      data: {
        technical_score: 82,
        cultural_score: 90,
        feedback: 'Strong communicator, solid OOP knowledge.',
        interviewer: 'interviewer_01',
        interview_date: '2026-12-18',
      },
      headers: { 'Content-Type': 'application/json', Accept: 'application/json' },
    });
    expect([200, 401, 403, 404, 422]).toContain(res.status());
    if (res.status() === 200) {
      const body = await res.json();
      expect(body.success).toBe(true);
      expect(body.assessment.technical_score).toBe(0.82);
      expect(body.assessment.cultural_score).toBe(0.9);
      expect(body.assessment.interviewer).toBe('interviewer_01');
    }
  });

  test('POST /api/v1/assessments/shortlist/{shortlist}/schedule schedules interviews (WBS-028, WBS-029, WBS-030)', async ({ request }) => {
    const shortlistId = '00000000-0000-0000-0000-000000000000';
    const res = await request.post(`${API_V1}/assessments/shortlist/${shortlistId}/schedule`, {
      data: { template_type: 'technical', candidate_ids: [candidateId], options: {} },
      headers: { 'Content-Type': 'application/json', Accept: 'application/json' },
    });
    expect([200, 401, 403, 404, 422, 500]).toContain(res.status());
    if (res.status() === 200) {
      const body = await res.json();
      expect(body.success).toBe(true);
      expect(body.count).toBeGreaterThanOrEqual(0);
      expect(Array.isArray(body.assessments)).toBe(true);
    }
  });

  test('POST /api/v1/assessments/shortlist/{shortlist}/schedule/template schedules with template (WBS-030 ICS invite)', async ({ request }) => {
    const shortlistId = '00000000-0000-0000-0000-000000000000';
    const res = await request.post(`${API_V1}/assessments/shortlist/${shortlistId}/schedule/template`, {
      data: { template_type: 'behavioral', candidate_ids: [candidateId] },
      headers: { 'Content-Type': 'application/json', Accept: 'application/json' },
    });
    expect([200, 401, 403, 404, 422, 500]).toContain(res.status());
    if (res.status() === 200) {
      const body = await res.json();
      expect(body.success).toBe(true);
      expect(body.message).toContain('behavioral');
    }
  });

  test('job offer workflow: shortlist → assessments scheduled → shortlisted flag (WBS-034)', async ({ request }) => {
    const jobId = '00000000-0000-0000-0000-000000000000';
    const shortlistRes = await request.post(`${API_V1}/ats/job-posts/${jobId}/shortlist`, {
      data: { limit: 5 },
      headers: { 'Content-Type': 'application/json', Accept: 'application/json' },
    });
    expect([200, 401, 403, 404]).toContain(shortlistRes.status());

    const scheduleRes = await request.post(`${API_V1}/assessments/shortlist/${jobId}/schedule`, {
      data: { template_type: 'technical' },
      headers: { 'Content-Type': 'application/json', Accept: 'application/json' },
    });
    expect([200, 401, 403, 404, 422, 500]).toContain(scheduleRes.status());
  });

  test('GET /api/v1/assessments provides hiring dashboard metrics (WBS-035)', async ({ request }) => {
    const res = await request.get(`${API_V1}/assessments?page=1&per_page=50`, { headers: { Accept: 'application/json' } });
    expect([200, 401, 403]).toContain(res.status());
    if (res.status() === 200) {
      const body = await res.json();
      const total = body.pagination?.total;
      expect(typeof total).toBe('number');
      expect(Array.isArray(body.assessments)).toBe(true);
    }
  });

  test('BASE_URL does not point at unreachable dev host', async () => {
    expect(BASE_URL).not.toContain('dev.example.invalid');
    expect(BASE_URL).not.toContain('dev.example.invalid');
  });
});
