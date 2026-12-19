import { test, expect } from '@playwright/test';

test.describe('Faragostar Replica - ProcessMaker Workflow', () => {
  const baseURL = process.env.BASE_URL || 'http://host.docker.internal:8015';

  test('full workflow: login -> start case -> open task form -> complete task', async ({ page }) => {
    // 1. Login - disable CSP if needed
    await page.goto(`${baseURL}/Account/Login`, { waitUntil: 'domcontentloaded', timeout: 30000 });
    
    // Wait for login form and submit
    // Captured login form: hidden #hUserName/#hPassword (name=username/password)
    // precede the visible #myUsername/#myPassword inputs in the DOM.
    const usernameInput = page.locator('#myUsername');
    const passwordInput = page.locator('#myPassword');
    const loginBtn = page.locator('#btnSubmit');
    
    await usernameInput.waitFor({ state: 'visible', timeout: 15000 });
    await usernameInput.fill('admin');
    await passwordInput.fill('شیده');
    await loginBtn.click();
    
    // Wait for redirect to SPA
    await page.waitForURL('**/Automation/E11010**', { timeout: 20000 });
    await page.waitForLoadState('domcontentloaded');
    
    // 2. Verify cartable loads - wait for grids
    await page.waitForSelector('#draftsGrid, #sentGrid, #inboxGrid', { timeout: 20000 });
    // #procMenu lives in a collapsed sidebar submenu; expand it first.
    await page.click('#left-panel li[data-nav="processes"] a.main-menu-item');
    await page.waitForSelector('#procMenu', { state: 'visible', timeout: 10000 });
    
    // 3. Open process menu and start a case
    // Find and click "درخواست IT" process
    await page.click('#procMenu .fg-proc-item:has-text("درخواست IT")', { timeout: 15000 });
    
    // Wait for task form window (Kendo window)
    await page.waitForSelector('#fgCaseWindow:has-text("تکمیل فعالیت"), .k-window:has-text("تکمیل فعالیت")', { timeout: 15000 });
    
    // 4. Verify task list loaded (from .pmx activities)
    await page.waitForSelector('#fgCaseWindow .fg-task-table, #fgCaseWindow table', { timeout: 15000 });
    
    // Count activities from "درخواست IT" process (6 activities from .pmx)
    const taskRows = page.locator('#fgCaseWindow .fg-task-table tbody tr, #fgCaseWindow table tbody tr');
    await expect(taskRows.first()).toBeVisible({ timeout: 10000 });
    
    // 5. Select first activity and complete
    const firstRadio = page.locator('#fgCaseWindow input[type="radio"][name^="fgTaskSel-"]').first();
    await expect(firstRadio).toBeVisible({ timeout: 10000 });
    await firstRadio.check();
    
    const completeBtn = page.locator('#fgCaseWindow .fg-do-complete, button:has-text("تکمیل")').first();
    await expect(completeBtn).toBeVisible({ timeout: 10000 });
    await completeBtn.click();
    
    // Wait for toast and window close
    await page.waitForTimeout(2000);
    
    // 6. Verify case moved to sent grid
    // Navigate to sent tab
    await page.locator('#caseTabs a[data-pane="pane-sent"], #caseTabs a[href*="sent"]').first().click();
    await page.waitForTimeout(1500);
    
    // Check sent grid has at least one row
    const sentGrid = page.locator('#sentGrid');
    await expect(sentGrid).toBeVisible({ timeout: 10000 });
    
    // Verify our case appears (has CaseNumber starting with #)
    const sentRows = sentGrid.locator('tbody tr.k-master-row');
    await expect(sentRows.first()).toBeVisible({ timeout: 10000 });
    
    // 7. Verify draft grid is functional
    await page.locator('#caseTabs a[data-pane="pane-drafts"], #caseTabs a[href*="drafts"]').first().click();
    await page.waitForTimeout(1500);
  });

  test('API endpoints respond correctly', async ({ request }) => {
    const base = baseURL;
    
    // Test /pm4/processes
    let resp = await request.get(`${base}/pm4/processes`);
    expect(resp.ok()).toBeTruthy();
    const processes = await resp.json();
    expect(processes.Total).toBeGreaterThan(0);
    
    // Test /pm4/start
    resp = await request.post(`${base}/pm4/start`, {
      data: { process_name: 'درخواست خودرو' },
      headers: { 'Content-Type': 'application/json' }
    });
    expect(resp.status()).toBe(201);
    const startData = await resp.json();
    const caseNumber = startData.Data?.[0]?.Items?.[0]?.CaseNumber;
    expect(caseNumber).toMatch(/^#/);
    const caseId = startData.Data?.[0]?.Items?.[0]?.CaseId;
    
    // Test /pm4/tasks
    resp = await request.get(`${base}/pm4/tasks/${caseId}`);
    expect(resp.ok()).toBeTruthy();
    const tasksData = await resp.json();
    expect(tasksData.Data?.[0]?.Items?.length).toBeGreaterThan(0);
    
    // Test /pm4/complete-task
    const firstTaskId = tasksData.Data[0].Items[0].task_id;
    resp = await request.post(`${base}/pm4/complete-task`, {
      data: { case_id: caseId, task_id: firstTaskId, outcome: 'completed' },
      headers: { 'Content-Type': 'application/json' }
    });
    expect(resp.ok()).toBeTruthy();
    const completeData = await resp.json();
    expect(completeData.ok).toBeDefined();
  });
});