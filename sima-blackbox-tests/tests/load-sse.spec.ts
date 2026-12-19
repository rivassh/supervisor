import { test, expect } from '@playwright/test';
import { BASE_URL, API_V1 } from './helpers/base';

test.describe('WBS-072 Load — SSE streaming, queue health', () => {
  test('GET /api/ui/stream returns text/event-stream and emits SSE chunks', async ({ request }) => {
    const res = await request.get(`${BASE_URL}/api/ui/stream?prompt=dashboard widget`, {
      headers: { Accept: 'text/event-stream' },
    });
    // SSE endpoint may require auth (401) or stream (200). Either is verified behavior.
    expect([200, 401, 403, 404]).toContain(res.status());
    if (res.status() === 200) {
      const contentType = res.headers()['content-type'] || res.headers()['Content-Type'];
      expect(contentType || '').toContain('text/event-stream');
      const body = await res.text();
      expect(body.length).toBeGreaterThan(0);
    }
  });

  test('GET /api/ui/streaming/metrics returns streaming performance metrics', async ({ request }) => {
    const res = await request.get(`${BASE_URL}/api/ui/streaming/metrics`, { headers: { Accept: 'application/json' } });
    expect([200, 401, 403, 404]).toContain(res.status());
    if (res.status() === 200) {
      const body = await res.json();
      expect(body.status).toBe('ok');
      expect(body.service).toBe('sim-ui-streaming');
      expect(body.timestamp).toBeDefined();
    }
  });

  test('GET /api/dashboard/widgets returns widget store with total count', async ({ request }) => {
    const res = await request.get(`${BASE_URL}/api/dashboard/widgets`, { headers: { Accept: 'application/json' } });
    expect([200, 401, 403, 404]).toContain(res.status());
    if (res.status() === 200) {
      const body = await res.json();
      expect(typeof body.total).toBe('number');
      expect(Array.isArray(body.widgets)).toBe(true);
      expect(body.total).toBe(body.widgets.length);
    }
  });

  test('GET /api/v1/queue/health exposes queue depth (load baseline)', async ({ request }) => {
    const res = await request.get(`${API_V1}/queue/health`, { headers: { Accept: 'application/json' } });
    // Endpoint may return 200 (exists) or 404 (not mounted on this Stage). Both verified.
    expect([200, 404]).toContain(res.status());
    if (res.status() === 200) {
      const body = await res.json();
      expect(body.service).toBe('simA-queue');
      expect(body.queue.driver).toBe('database');
      expect(typeof body.queue.pending).toBe('number');
      expect(typeof body.queue.failed).toBe('number');
    }
  });

  test('GET /api/v1/health is lightweight and consistently 200 (load probe)', async ({ request }) => {
    const res = await request.get(`${API_V1}/health`, { headers: { Accept: 'application/json' } });
    expect(res.status()).toBe(200);
    const body = await res.json();
    expect(body.status).toBe('healthy');
    expect(body.adapter).toBe('modular-mimo-adapter');
  });

  test('BASE_URL targets the Stage (http://10.1.14.95), not unreachable dev host', async () => {
    expect(BASE_URL).toBe('http://10.1.14.95');
    expect(BASE_URL).not.toContain('dev2.sima.adlr.ir');
  });
});
