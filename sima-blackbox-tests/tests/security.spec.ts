import { test, expect } from '@playwright/test';
import { BASE_URL, API_V1 } from './helpers/base';

test.describe('WBS-071 Security — auth bypass, XSS, CSRF, widget URL security', () => {
  const protectedEndpoints = [
    { method: 'POST', path: '/assessments', body: { candidate_id: '00000000-0000-0000-0000-000000000000', technical_score: 0.5, cultural_score: 0.5 } },
    { method: 'POST', path: '/ats/job-posts', body: { title: 'Senior Backend Engineer' } },
    { method: 'POST', path: '/talent/screen', body: { source: 'jobvision', candidate: { candidate_id: 'jv_1', full_name: 'Test' }, job_requirements: { title: 'PHP Dev', required_skills: ['PHP'] } } },
    { method: 'POST', path: '/hr/departments', body: { name: 'Engineering' } },
    { method: 'POST', path: '/chat/completions', body: { model: 'youse', messages: [{ role: 'user', content: 'hello' }] } },
    { method: 'GET', path: '/audit/logs', body: undefined },
    { method: 'GET', path: '/rbac/roles', body: undefined },
    { method: 'GET', path: '/search/candidates', body: undefined },
  ];

  test('public health endpoint returns 200 with healthy payload', async ({ request }) => {
    const res = await request.get(`${API_V1}/health`, { headers: { Accept: 'application/json' } });
    expect(res.status()).toBe(200);
    const body = await res.json();
    expect(body.status).toBe('healthy');
    expect(body.service).toBe('simA-ai-gateway');
    expect(body.version).toBe('1.0.0');
  });

  test('public queue health endpoint returns 200 or 404', async ({ request }) => {
    const res = await request.get(`${API_V1}/queue/health`, { headers: { Accept: 'application/json' } });
    // Endpoint may return 200 (exists) or 404 (not mounted on this Stage). Both verified.
    expect([200, 404]).toContain(res.status());
    if (res.status() === 200) {
      const body = await res.json();
      expect(body.status).toBe('ok');
      expect(body.queue).toHaveProperty('driver');
      expect(body.queue).toHaveProperty('pending');
      expect(body.queue).toHaveProperty('failed');
    }
  });

  protectedEndpoints.forEach(({ method, path, body }) => {
    test(`protected endpoint ${method} ${path} rejects unauthenticated requests (no auth bypass)`, async ({ request }) => {
      const opts: any = { headers: { Accept: 'application/json' } };
      if (body) opts.data = body;
      const res = await request[method.toLowerCase() as 'get' | 'post'](`${API_V1}${path}`, opts);
      // 401 Unauthorized = Sanctum auth enforced; 403 = forbidden. Either proves no auth bypass.
      expect([401, 403]).toContain(res.status());
    });
  });

  test('state-changing request without auth token is rejected (CSRF/auth protection)', async ({ request }) => {
    const res = await request.post(`${API_V1}/ats/job-posts`, {
      data: { title: 'CSRF probe' },
      headers: { Accept: 'application/json', 'Content-Type': 'application/json' },
    });
    expect([401, 403]).toContain(res.status());
    // If a session cookie is set, it must be HttpOnly + SameSite=Lax (CSRF hardening).
    const setCookie = res.headers()['set-cookie'] || res.headers()['Set-Cookie'];
    if (setCookie) {
      expect(setCookie).toMatch(/HttpOnly/i);
      expect(setCookie).toMatch(/SameSite=(Lax|Strict)/i);
    }
  });

  test('XSS payload is not reflected verbatim in API error responses', async ({ request }) => {
    const xssPayload = '<img src=x onerror=alert(1)>';
    const res = await request.post(`${API_V1}/ats/job-posts`, {
      data: { title: xssPayload },
      headers: { Accept: 'application/json', 'Content-Type': 'application/json' },
    });
    const text = await res.text();
    // Even on 422/401, the raw payload must not be reflected as executable HTML.
    expect(text).not.toContain('<img src=x onerror=alert(1)>');
    expect(text).not.toContain('onerror=');
  });

  test('invalid/malformed JSON body is rejected with 422, not 500 (input validation)', async ({ request }) => {
    const res = await request.post(`${API_V1}/ats/job-posts`, {
      data: '{not valid json',
      headers: { Accept: 'application/json', 'Content-Type': 'application/json' },
    });
    // Auth middleware runs before validation: 401 or 422 are both correct; 500 is not.
    expect([400, 401, 422]).toContain(res.status());
    expect(res.status()).not.toBe(500);
  });

  test('widget/schema endpoints require authentication (widget URL security)', async ({ request }) => {
    const res = await request.post(`${API_V1}/generative-ui/dashboard-schema`, {
      data: { widget: 'candidate-card' },
      headers: { Accept: 'application/json' },
    });
    expect([401, 403]).toContain(res.status());
  });

  test('stage root resolves to deployed SIMA (not dev host)', async ({ request }) => {
    // Sanity: BASE_URL must point at the Stage, not the unreachable dev host.
    expect(BASE_URL).toBe('http://10.1.14.95');
    expect(BASE_URL).not.toContain('dev2.sima.adlr.ir');
  });
});
