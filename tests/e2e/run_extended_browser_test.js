/**
 * HeatShield-AI Part 6 Extended Browser E2E Suite
 *
 * Uses Chrome DevTools Protocol (CDP) via native Node.js WebSocket.
 * No third-party test runners or packages required.
 *
 * Environment variables:
 *   FRONTEND_URL:    Running Vite frontend URL (default: http://127.0.0.1:5174)
 *   BACKEND_URL:     Running Django backend URL (default: http://127.0.0.1:8001)
 *   CDP_URL:         Chrome remote debugging URL (default: http://127.0.0.1:9223)
 *   P6_RUN_TAG:      Unique identifier tag matching part6_fixtures.py setup
 *   P6_TEST_PASSWORD: Password for dedicated Part 6 E2E accounts (never logged)
 */

const assert = require('assert');
const http = require('http');

const FRONTEND_URL = (process.env.FRONTEND_URL || 'http://127.0.0.1:5174').replace(/\/+$/, '');
const BACKEND_URL = (process.env.BACKEND_URL || 'http://127.0.0.1:8001').replace(/\/+$/, '');
const CDP_URL = (process.env.CDP_URL || 'http://127.0.0.1:9223').replace(/\/+$/, '');
const RUN_TAG = process.env.P6_RUN_TAG || `P6_${Date.now()}`;
const TEST_PASSWORD = process.env.P6_TEST_PASSWORD || 'HeatShield-P6-Synthetic-2026!';
const SOURCE_PREFIX = process.env.P6_EXPECTED_SOURCE_PREFIX || 'P6 Synthetic Weather Source';
const OBS_DATE = process.env.P6_OBS_DATE || '';

function httpPut(url) {
  return new Promise((resolve, reject) => {
    const req = http.request(url, { method: 'PUT' }, (res) => {
      let data = '';
      res.on('data', (chunk) => {
        data += chunk;
      });
      res.on('end', () => {
        try {
          resolve(JSON.parse(data));
        } catch (err) {
          resolve(data);
        }
      });
    });
    req.on('error', reject);
    req.end();
  });
}

function delay(ms) {
  return new Promise((resolve) => setTimeout(resolve, ms));
}

class ChromeClient {
  constructor(wsUrl) {
    this.ws = new WebSocket(wsUrl);
    this.id = 1;
    this.pending = new Map();
    this.ready = new Promise((resolve) => {
      this.ws.onopen = resolve;
    });
    this.ws.onmessage = (event) => {
      const msg = JSON.parse(event.data);
      if (msg.id && this.pending.has(msg.id)) {
        const { resolve, reject } = this.pending.get(msg.id);
        this.pending.delete(msg.id);
        if (msg.error) reject(new Error(msg.error.message));
        else resolve(msg.result);
      }
    };
  }

  send(method, params = {}) {
    return new Promise((resolve, reject) => {
      const msgId = this.id++;
      this.pending.set(msgId, { resolve, reject });
      this.ws.send(JSON.stringify({ id: msgId, method, params }));
    });
  }

  async eval(expr) {
    const res = await this.send('Runtime.evaluate', {
      expression: expr,
      returnByValue: true,
      awaitPromise: true,
    });
    if (res.exceptionDetails) {
      const desc = res.exceptionDetails.exception?.description || res.exceptionDetails.text;
      throw new Error(`Eval exception: ${desc}`);
    }
    return res.result ? res.result.value : undefined;
  }

  async waitFor(predicateExpr, timeoutMs = 15000, label = predicateExpr) {
    const deadline = Date.now() + timeoutMs;
    while (Date.now() < deadline) {
      try {
        const result = await this.eval(predicateExpr);
        if (result) return result;
      } catch (err) {
        const msg = err && err.message ? err.message : '';
        if (!msg.includes('Execution context was destroyed') && !msg.includes('Cannot find context')) {
          throw err;
        }
      }
      await delay(200);
    }
    throw new Error(`Timed out after ${timeoutMs}ms waiting for: ${label}`);
  }

  async navigate(url) {
    await this.send('Page.navigate', { url });
    await this.waitFor(`document.readyState === 'complete'`, 10000, `document ready (${url})`);
    await delay(250);
  }

  close() {
    this.ws.close();
  }
}

function browserSetInputScript(selectorLiteral, valueLiteral) {
  return `
    (() => {
      const el = ${selectorLiteral};
      if (!el) throw new Error('Input element not found');
      const proto = Object.getPrototypeOf(el);
      const setter = Object.getOwnPropertyDescriptor(proto, 'value')?.set;
      if (!setter) throw new Error('Value setter not found');
      setter.call(el, ${valueLiteral});
      el.dispatchEvent(new Event('input', { bubbles: true }));
      el.dispatchEvent(new Event('change', { bubbles: true }));
      return true;
    })()
  `;
}

async function logoutInBrowser(client) {
  await client.eval(`
    (async () => {
      const csrfRes = await fetch('/api/v1/auth/csrf/', { credentials: 'include' });
      if (!csrfRes.ok) return { loggedOut: false };
      const { csrfToken } = await csrfRes.json();
      await fetch('/api/v1/auth/logout/', {
        method: 'POST',
        credentials: 'include',
        headers: {
          'Content-Type': 'application/json',
          'X-CSRFToken': csrfToken,
        },
        body: '{}',
      });
      return { loggedOut: true };
    })()
  `);
}

async function loginInUi(client, username, password) {
  await client.navigate(`${FRONTEND_URL}/login`);
  await client.waitFor(
    `Boolean(document.querySelector('input[autocomplete="username"]') && document.querySelector('input[type="password"]'))`,
    10000,
    'login form inputs',
  );
  await client.eval(
    browserSetInputScript(`document.querySelector('input[autocomplete="username"]')`, JSON.stringify(username)),
  );
  await client.eval(
    browserSetInputScript(`document.querySelector('input[type="password"]')`, JSON.stringify(password)),
  );
  await client.eval(`document.querySelector('button[type="submit"]').click()`);
  await client.waitFor(`window.location.pathname.startsWith('/app')`, 12000, `redirect to /app after login (${username})`);
  await client.waitFor(
    `!document.body.innerText.includes('Restoring your secure session')`,
    10000,
    `session restoration (${username})`,
  );
}

async function verifyExports(client, runId, expectedTokens) {
  const csv = await client.eval(`
    (async () => {
      const res = await fetch('/api/v1/assessments/${runId}/export/?format=csv', { credentials: 'include' });
      const text = await res.text();
      return {
        status: res.status,
        contentType: res.headers.get('content-type') || '',
        disposition: res.headers.get('content-disposition') || '',
        body: text,
      };
    })()
  `);
  assert.strictEqual(csv.status, 200, `CSV export status should be 200, got ${csv.status}`);
  assert(csv.contentType.includes('text/csv'), `Unexpected CSV Content-Type: ${csv.contentType}`);
  assert(
    csv.disposition.includes(`heatshield-assessment-${runId}.csv`),
    `Unexpected CSV disposition: ${csv.disposition}`,
  );
  for (const token of expectedTokens) {
    assert(csv.body.includes(token), `CSV export missing expected token ${JSON.stringify(token)}`);
  }

  const html = await client.eval(`
    (async () => {
      const res = await fetch('/api/v1/assessments/${runId}/export/?format=html', { credentials: 'include' });
      const text = await res.text();
      return {
        status: res.status,
        contentType: res.headers.get('content-type') || '',
        hasPrintCSS: text.includes('@media print') || text.includes('window.print()'),
        hasTitle: text.includes('Assessment #${runId}'),
        text,
      };
    })()
  `);
  assert.strictEqual(html.status, 200, `HTML export status should be 200, got ${html.status}`);
  assert(html.contentType.includes('text/html'), `Unexpected HTML Content-Type: ${html.contentType}`);
  assert(html.hasPrintCSS, 'HTML printable export missing print styling/trigger');
  assert(html.hasTitle, `HTML printable export missing Assessment #${runId}`);

  return {
    csvStatus: csv.status,
    htmlStatus: html.status,
    csvDisposition: csv.disposition,
  };
}

async function runScenario1ScoredDemo(client) {
  console.log('\n=== SCENARIO 1: Scored Demo Assessment ===');
  await client.navigate(`${FRONTEND_URL}/app/assessments/new`);
  await client.waitFor(
    `Boolean(Array.from(document.querySelectorAll('h2')).find(h => h.innerText.includes('Choose a location')) && Array.from(document.querySelectorAll('select')).length >= 3)`,
    15000,
    'assessment create form ready',
  );

  // Open Provider data preview <details> and select hot_humid scenario (39C, 80% RH -> score 74.00, high)
  await client.eval(`
    (() => {
      const details = document.querySelector('details.provider-preview');
      if (details) details.open = true;
      const selects = Array.from(document.querySelectorAll('select'));
      const sourceSelect = selects.find(s => s.innerHTML.includes('Illustrative demo'));
      if (!sourceSelect) throw new Error('Input source select not found');
      sourceSelect.value = 'demo';
      sourceSelect.dispatchEvent(new Event('change', { bubbles: true }));
      return true;
    })()
  `);

  await client.waitFor(
    `Boolean(Array.from(document.querySelectorAll('select')).find(s => Array.from(s.options).some(o => o.value === 'hot_humid')))`,
    10000,
    'scenario selector visible',
  );
  await client.eval(`
    (() => {
      const scenarioSelect = Array.from(document.querySelectorAll('select')).find(s =>
        Array.from(s.options).some(o => o.value === 'hot_humid')
      );
      scenarioSelect.value = 'hot_humid';
      scenarioSelect.dispatchEvent(new Event('change', { bubbles: true }));
      return scenarioSelect.value;
    })()
  `);

  // Wait until submit button is enabled and hot_humid preview data is loaded
  await client.waitFor(
    `(() => {
      const btn = Array.from(document.querySelectorAll('button[type="submit"]')).find(b => b.innerText.includes('Create assessment'));
      return Boolean(btn && !btn.disabled && document.body.innerText.includes('39') && document.body.innerText.includes('80'));
    })()`,
    10000,
    'hot_humid preview loaded & submit enabled',
  );

  const beforeIds = await client.eval(`
    (async () => {
      const res = await fetch('/api/v1/assessments/?page_size=5', { credentials: 'include' });
      const data = await res.json();
      return (data.results || []).map(r => r.id);
    })()
  `);

  await client.eval(`
    Array.from(document.querySelectorAll('button[type="submit"]')).find(b => b.innerText.includes('Create assessment')).click()
  `);

  await client.waitFor(
    `document.body.innerText.includes('74') && document.body.innerText.includes('100%') && document.body.innerText.includes('illustrative')`,
    15000,
    'scored demo result rendered in UI',
  );

  const runData = await client.eval(`
    (async () => {
      const res = await fetch('/api/v1/assessments/?page_size=5', { credentials: 'include' });
      const data = await res.json();
      return data.results[0];
    })()
  `);
  assert(runData && !beforeIds.includes(runData.id), 'New demo assessment run was not persisted');
  assert.strictEqual(runData.status, 'SCORED', `Expected SCORED, got ${runData.status}`);
  assert.strictEqual(runData.score, '74.00', `Expected score 74.00, got ${runData.score}`);
  assert.strictEqual(runData.risk_category, 'illustrative_high', `Unexpected category: ${runData.risk_category}`);
  assert.strictEqual(runData.data_coverage, '100.00', `Unexpected coverage: ${runData.data_coverage}`);
  assert.strictEqual(runData.data_class, 'illustrative', `Unexpected data_class: ${runData.data_class}`);
  assert.strictEqual(runData.category_is_provisional, true);
  assert(Array.isArray(runData.recommendations) && runData.recommendations.length >= 2, 'Expected triggered recommendations for hot_humid demo');

  await client.navigate(`${FRONTEND_URL}/app/assessments/${runData.id}`);
  await client.waitFor(
    `document.body.innerText.includes('Assessment #${runData.id}') && document.body.innerText.includes('74')`,
    10000,
    'demo assessment detail page rendered',
  );
  const detailCheck = await client.eval(`
    (() => {
      const text = document.body.innerText;
      return {
        hasHeading: text.includes('Assessment #${runData.id}'),
        hasScore: text.includes('74'),
        hasCoverage: text.includes('100%'),
        hasRec: text.includes('Temperature awareness') || text.includes('Humidity awareness'),
        hasIllustrative: text.toLowerCase().includes('illustrative'),
      };
    })()
  `);
  assert(detailCheck.hasHeading && detailCheck.hasScore && detailCheck.hasCoverage && detailCheck.hasRec && detailCheck.hasIllustrative,
    `Demo detail check incomplete: ${JSON.stringify(detailCheck)}`);

  const exports = await verifyExports(client, runData.id, [
    `Assessment ID,${runData.id}`,
    'Vulnerability Score,74.00',
    'Risk Category,illustrative_high',
    'Status,SCORED',
    'Data Class,illustrative',
    'Data Coverage (%),100.00%',
  ]);
  console.log('Scenario 1 PASSED:', { runId: runData.id, status: runData.status, score: runData.score, recommendations: runData.recommendations.length, exports });
  return runData.id;
}

async function runScenario2PopulatedHistorical(client) {
  console.log('\n=== SCENARIO 2: Populated Historical Assessment ===');
  await client.navigate(`${FRONTEND_URL}/app/assessments/new`);
  await client.waitFor(
    `Boolean(Array.from(document.querySelectorAll('select')).find(s => s.innerHTML.includes('Stored observations')))`,
    15000,
    'assessment create form ready for historical mode',
  );

  await client.eval(`
    (() => {
      const sourceSelect = Array.from(document.querySelectorAll('select')).find(s => s.innerHTML.includes('Stored observations'));
      sourceSelect.value = 'observations';
      sourceSelect.dispatchEvent(new Event('change', { bubbles: true }));
    })()
  `);
  await client.waitFor(
    `Boolean(Array.from(document.querySelectorAll('select')).find(s => Array.from(s.options).some(o => o.value === 'historical')))`,
    10000,
    'historical window selector rendered',
  );
  await client.eval(`
    (() => {
      const modeSelect = Array.from(document.querySelectorAll('select')).find(s =>
        Array.from(s.options).some(o => o.value === 'historical')
      );
      modeSelect.value = 'historical';
      modeSelect.dispatchEvent(new Event('change', { bubbles: true }));
    })()
  `);

  const beforeIds = await client.eval(`
    (async () => {
      const res = await fetch('/api/v1/assessments/?page_size=5', { credentials: 'include' });
      const data = await res.json();
      return (data.results || []).map(r => r.id);
    })()
  `);

  await client.eval(`
    Array.from(document.querySelectorAll('button[type="submit"]')).find(b => b.innerText.includes('Create assessment')).click()
  `);

  await client.waitFor(
    `document.body.innerText.includes('65.25') && !document.body.innerText.includes('INSUFFICIENT_DATA') && !document.body.innerText.includes('Creating and saving assessment')`,
    15000,
    'historical assessment scored result rendered',
  );

  const runData = await client.eval(`
    (async () => {
      const res = await fetch('/api/v1/assessments/?page_size=5', { credentials: 'include' });
      const data = await res.json();
      return data.results[0];
    })()
  `);
  assert(runData && !beforeIds.includes(runData.id), 'New historical assessment run was not persisted');
  assert.notStrictEqual(runData.status, 'INSUFFICIENT_DATA', 'Historical assessment returned INSUFFICIENT_DATA');
  assert.strictEqual(runData.status, 'SCORED', `Expected SCORED, got ${runData.status}`);
  assert.strictEqual(runData.score, '65.25', `Expected score 65.25 (38.5C, 66% RH), got ${runData.score}`);
  assert.strictEqual(runData.risk_category, 'illustrative_moderate');
  assert.strictEqual(runData.data_coverage, '100.00');
  assert.strictEqual(runData.data_class, 'observed');
  assert(Array.isArray(runData.recommendations) && runData.recommendations.length >= 2, 'Expected recommendations for historical assessment');

  const provenanceMatched = runData.indicators.every(
    (ind) => ind.explanation.includes(SOURCE_PREFIX) && (!OBS_DATE || ind.explanation.includes(OBS_DATE)),
  );
  assert(provenanceMatched, `Indicator provenance missing synthetic source [${SOURCE_PREFIX}]: ${JSON.stringify(runData.indicators)}`);

  await client.navigate(`${FRONTEND_URL}/app/assessments/${runData.id}`);
  await client.waitFor(
    `document.body.innerText.includes('Assessment #${runData.id}') && document.body.innerText.includes('65.25')`,
    10000,
    'historical assessment detail page rendered',
  );
  const exports = await verifyExports(client, runData.id, [
    `Assessment ID,${runData.id}`,
    'Vulnerability Score,65.25',
    'Status,SCORED',
    'Data Class,observed',
    'Data Coverage (%),100.00%',
    SOURCE_PREFIX,
  ]);
  console.log('Scenario 2 PASSED:', {
    runId: runData.id,
    status: runData.status,
    score: runData.score,
    dataClass: runData.data_class,
    recommendations: runData.recommendations.length,
    exports,
  });
  return runData.id;
}

async function runScenario3Registration(client) {
  console.log('\n=== SCENARIO 3: Student Registration & Duplicate Check ===');
  await logoutInBrowser(client);
  const uniqueSuffix = `${Date.now().toString(36)}_${Math.floor(Math.random() * 1000)}`;
  const regUser = `p6reg_${uniqueSuffix}`;
  const regEmail = `${regUser}@e2e.invalid`;

  await client.navigate(`${FRONTEND_URL}/register`);
  await client.waitFor(
    `document.querySelector('h1')?.innerText.includes('Get started with HeatShield-AI') && Boolean(document.querySelector('input[type="email"]'))`,
    10000,
    'registration page ready',
  );

  // Fill valid registration form
  await client.eval(browserSetInputScript(`document.querySelector('input[autocomplete="username"]')`, JSON.stringify(regUser)));
  await client.eval(browserSetInputScript(`document.querySelector('input[type="email"]')`, JSON.stringify(regEmail)));
  await client.eval(browserSetInputScript(`document.querySelectorAll('input[type="password"]')[0]`, JSON.stringify(TEST_PASSWORD)));
  await client.eval(browserSetInputScript(`document.querySelectorAll('input[type="password"]')[1]`, JSON.stringify(TEST_PASSWORD)));
  await client.eval(`document.querySelector('button[type="submit"]').click()`);

  const successMsg = await client.waitFor(
    `document.querySelector('[role="status"]')?.innerText`,
    10000,
    'registration success confirmation',
  );
  assert(
    successMsg.includes('Account created. Sign in with your new account to continue.'),
    `Unexpected registration status text: ${successMsg}`,
  );

  // Attempt duplicate registration with same username & email
  await client.eval(browserSetInputScript(`document.querySelectorAll('input[type="password"]')[0]`, JSON.stringify(TEST_PASSWORD)));
  await client.eval(browserSetInputScript(`document.querySelectorAll('input[type="password"]')[1]`, JSON.stringify(TEST_PASSWORD)));
  await client.eval(`document.querySelector('button[type="submit"]').click()`);

  const dupError = await client.waitFor(
    `document.querySelector('[role="alert"]')?.innerText`,
    10000,
    'duplicate registration validation error',
  );
  assert(
    dupError.includes('already in use'),
    `Expected duplicate username/email validation error, got: ${dupError}`,
  );

  // Follow Sign in link and sign in as newly registered student
  await client.eval(`document.querySelector('a[href="/login"]').click()`);
  await client.waitFor(`window.location.pathname === '/login'`, 10000, 'navigation from /register to /login');

  await loginInUi(client, regUser, TEST_PASSWORD);
  await client.navigate(`${FRONTEND_URL}/app/profile`);
  await client.waitFor(
    `document.body.innerText.includes(${JSON.stringify(regUser)}) && document.body.innerText.includes('Student')`,
    10000,
    'newly registered student profile role verified',
  );

  // Verify normal student cannot access admin-only API routes or management controls
  const adminApiDenied = await client.eval(`
    (async () => {
      const endpoints = [
        '/api/v1/admin/data-sources/',
        '/api/v1/admin/datasets/',
        '/api/v1/admin/observations/',
        '/api/v1/admin/areas/',
      ];
      const statuses = {};
      for (const ep of endpoints) {
        statuses[ep] = (await fetch(ep, { credentials: 'include' })).status;
      }
      return statuses;
    })()
  `);
  for (const [ep, code] of Object.entries(adminApiDenied)) {
    assert.strictEqual(code, 403, `Student should get 403 on ${ep}, got ${code}`);
  }

  await client.navigate(`${FRONTEND_URL}/app/data-sources`);
  await client.waitFor(
    `document.body.innerText.toLowerCase().includes('data catalog') && document.body.innerText.includes('Data sources') && !document.body.innerText.includes('Add Data Source')`,
    10000,
    'student sees read-only Data Catalog without Add Data Source button',
  );

  console.log('Scenario 3 PASSED:', {
    registeredUsername: regUser,
    successStatusMessage: successMsg,
    duplicateError: dupError,
    adminEndpointStatuses: adminApiDenied,
  });
  return regUser;
}

async function runScenario4AdminAuthz(client) {
  console.log('\n=== SCENARIO 4: Admin Authentication & Authorization ===');
  await logoutInBrowser(client);

  // 1. Unauthenticated browser route redirect + unauthenticated admin API rejection
  await client.navigate(`${FRONTEND_URL}/app/data-sources`);
  await client.waitFor(
    `window.location.pathname === '/login' && window.location.search.includes('%2Fapp%2Fdata-sources')`,
    10000,
    'unauthenticated redirect to /login?next=/app/data-sources',
  );
  const anonStatus = await client.eval(`
    (async () => (await fetch('/api/v1/admin/data-sources/', { credentials: 'include' })).status)()
  `);
  assert([401, 403].includes(anonStatus), `Expected 401/403 for anonymous admin API, got ${anonStatus}`);

  // 2. Ordinary student denied admin UI controls and admin API writes/reads
  await loginInUi(client, 'p6_student_a', TEST_PASSWORD);
  await client.navigate(`${FRONTEND_URL}/app/datasets`);
  await client.waitFor(
    `document.body.innerText.toLowerCase().includes('data catalog') && document.body.innerText.includes('Datasets') && !document.body.innerText.includes('Add dataset')`,
    10000,
    'ordinary student restricted to read-only datasets catalog',
  );
  const studentAdminStatus = await client.eval(`
    (async () => {
      const getRes = await fetch('/api/v1/admin/datasets/', { credentials: 'include' });
      const { csrfToken } = await (await fetch('/api/v1/auth/csrf/', { credentials: 'include' })).json();
      const postRes = await fetch('/api/v1/admin/data-sources/', {
        method: 'POST',
        credentials: 'include',
        headers: { 'Content-Type': 'application/json', 'X-CSRFToken': csrfToken },
        body: JSON.stringify({ source_name: 'Blocked', owner_name: 'Student', approval_status: 'PENDING' }),
      });
      return { getStatus: getRes.status, postStatus: postRes.status };
    })()
  `);
  assert.strictEqual(studentAdminStatus.getStatus, 403);
  assert.strictEqual(studentAdminStatus.postStatus, 403);

  // 3. Dedicated E2E admin account succeeds
  await logoutInBrowser(client);
  await loginInUi(client, 'p6_admin', TEST_PASSWORD);
  await client.waitFor(
    `document.body.innerText.toLowerCase().includes('data management')`,
    10000,
    'admin sidebar Data Management visible',
  );
  await client.navigate(`${FRONTEND_URL}/app/profile`);
  await client.waitFor(
    `document.body.innerText.includes('p6_admin') && document.body.innerText.includes('Staff')`,
    10000,
    'admin profile role badge Staff',
  );

  const adminStatuses = await client.eval(`
    (async () => {
      const eps = ['/api/v1/admin/data-sources/', '/api/v1/admin/datasets/', '/api/v1/admin/observations/', '/api/v1/admin/areas/'];
      const out = {};
      for (const ep of eps) out[ep] = (await fetch(ep, { credentials: 'include' })).status;
      return out;
    })()
  `);
  for (const [ep, code] of Object.entries(adminStatuses)) {
    assert.strictEqual(code, 200, `Admin expected 200 on ${ep}, got ${code}`);
  }

  console.log('Scenario 4 PASSED:', {
    anonymousAdminApiStatus: anonStatus,
    studentAdminApiStatuses: studentAdminStatus,
    adminApiStatuses: adminStatuses,
  });
}

async function runScenario5AdminCrud(client) {
  console.log('\n=== SCENARIO 5: Admin CRUD Workflows & Validation ===');
  const crudResults = {};

  // --- 5A: DataSource CRUD via React Admin UI (/app/data-sources) ---
  const crudSourceName = `P6 CRUD Source [${RUN_TAG}]`;
  const crudSourceOwnerUpdated = `P6 CRUD Owner Edited [${RUN_TAG}]`;

  await client.navigate(`${FRONTEND_URL}/app/data-sources`);
  await client.waitFor(
    `Boolean(Array.from(document.querySelectorAll('button')).find(b => b.innerText.includes('Add Data Source')))`,
    10000,
    'Admin DataSources page Add button',
  );
  await client.eval(`Array.from(document.querySelectorAll('button')).find(b => b.innerText.includes('Add Data Source')).click()`);
  await client.waitFor(`Boolean(document.querySelector('[role="dialog"]'))`, 5000, 'Add DataSource modal');

  // Test invalid URL rejection (backend URLValidator expects http/https)
  await client.eval(`
    (() => {
      const dlg = document.querySelector('[role="dialog"]');
      const inputs = dlg.querySelectorAll('input');
      const urlInput = dlg.querySelector('input[type="url"]');
      urlInput.type = 'text';
      const setVal = (el, val) => {
        const setter = Object.getOwnPropertyDescriptor(Object.getPrototypeOf(el), 'value').set;
        setter.call(el, val);
        el.dispatchEvent(new Event('input', { bubbles: true }));
        el.dispatchEvent(new Event('change', { bubbles: true }));
      };
      setVal(inputs[0], ${JSON.stringify(crudSourceName)});
      setVal(inputs[1], 'P6 CRUD Owner');
      setVal(urlInput, 'ftp://invalid-scheme.example');
      dlg.querySelector('button[type="submit"]').click();
    })()
  `);
  const dsValidationErr = await client.waitFor(
    `document.querySelector('[role="dialog"] [role="alert"]')?.innerText`,
    10000,
    'DataSource invalid URL validation alert',
  );

  // Fix URL and create PENDING source
  await client.eval(`
    (() => {
      const dlg = document.querySelector('[role="dialog"]');
      const inputs = dlg.querySelectorAll('input');
      const setVal = (el, val) => {
        const setter = Object.getOwnPropertyDescriptor(Object.getPrototypeOf(el), 'value').set;
        setter.call(el, val);
        el.dispatchEvent(new Event('input', { bubbles: true }));
        el.dispatchEvent(new Event('change', { bubbles: true }));
      };
      setVal(inputs[2], 'https://example.invalid/p6-crud-source');
      dlg.querySelector('button[type="submit"]').click();
    })()
  `);
  await client.waitFor(
    `!document.querySelector('[role="dialog"]') && document.body.innerText.includes(${JSON.stringify(crudSourceName)})`,
    10000,
    'Created CRUD DataSource visible in UI',
  );

  // Before approving source, verify API enforces dataset-source approval rule
  const createdSourceObj = await client.eval(`
    (async () => {
      const res = await fetch('/api/v1/admin/data-sources/?search=' + encodeURIComponent(${JSON.stringify(crudSourceName)}), { credentials: 'include' });
      const data = await res.json();
      return data.results.find(s => s.source_name === ${JSON.stringify(crudSourceName)});
    })()
  `);
  assert(createdSourceObj && createdSourceObj.approval_status === 'PENDING');

  const unapprovedActiveDatasetStatus = await client.eval(`
    (async () => {
      const { csrfToken } = await (await fetch('/api/v1/auth/csrf/', { credentials: 'include' })).json();
      const res = await fetch('/api/v1/admin/datasets/', {
        method: 'POST',
        credentials: 'include',
        headers: { 'Content-Type': 'application/json', 'X-CSRFToken': csrfToken },
        body: JSON.stringify({
          source: ${createdSourceObj.id},
          dataset_name: 'Rejected Unapproved Source Dataset',
          data_class: 'observed',
          spatial_resolution: 'city',
          retrieved_at: new Date().toISOString(),
          is_active: true,
        }),
      });
      return { status: res.status, text: await res.text() };
    })()
  `);
  assert.strictEqual(unapprovedActiveDatasetStatus.status, 400);
  assert(unapprovedActiveDatasetStatus.text.includes('approved data source'));

  // Edit DataSource via UI: change owner and approve
  await client.eval(`
    (() => {
      const h3 = Array.from(document.querySelectorAll('h3')).find(h => h.innerText === ${JSON.stringify(crudSourceName)});
      const cardContainer = h3?.parentElement?.parentElement;
      if (!cardContainer) throw new Error('Card container for CRUD DataSource not found');
      const editBtn = Array.from(cardContainer.querySelectorAll('button')).find(b => b.innerText.includes('View / edit'));
      if (!editBtn) throw new Error('Edit button for CRUD DataSource not found');
      editBtn.click();
    })()
  `);
  await client.waitFor(`Boolean(document.querySelector('[role="dialog"]'))`, 5000, 'Edit DataSource modal');
  await client.eval(`
    (() => {
      const dlg = document.querySelector('[role="dialog"]');
      const inputs = dlg.querySelectorAll('input');
      const setVal = (el, val) => {
        const setter = Object.getOwnPropertyDescriptor(Object.getPrototypeOf(el), 'value').set;
        setter.call(el, val);
        el.dispatchEvent(new Event('input', { bubbles: true }));
        el.dispatchEvent(new Event('change', { bubbles: true }));
      };
      setVal(inputs[1], ${JSON.stringify(crudSourceOwnerUpdated)});
      const sel = dlg.querySelector('select');
      sel.value = 'APPROVED';
      sel.dispatchEvent(new Event('change', { bubbles: true }));
      dlg.querySelector('button[type="submit"]').click();
    })()
  `);
  await client.waitFor(
    `!document.querySelector('[role="dialog"]') && document.body.innerText.includes(${JSON.stringify(crudSourceOwnerUpdated)}) && document.body.innerText.includes('APPROVED')`,
    10000,
    'Edited CRUD DataSource reflected in UI',
  );

  // Confirm DELETE is unsupported by REST API (405)
  const dsDeleteStatus = await client.eval(`
    (async () => {
      const { csrfToken } = await (await fetch('/api/v1/auth/csrf/', { credentials: 'include' })).json();
      const res = await fetch('/api/v1/admin/data-sources/${createdSourceObj.id}/', {
        method: 'DELETE',
        credentials: 'include',
        headers: { 'X-CSRFToken': csrfToken },
      });
      return res.status;
    })()
  `);
  assert.strictEqual(dsDeleteStatus, 405, `Expected 405 for unsupported DataSource DELETE, got ${dsDeleteStatus}`);
  crudResults.dataSource = {
    createdId: createdSourceObj.id,
    validationRejected: dsValidationErr,
    unapprovedActiveDatasetRejected: unapprovedActiveDatasetStatus.status,
    editedOwner: crudSourceOwnerUpdated,
    restDeleteStatus: dsDeleteStatus,
  };

  // --- 5B: Dataset CRUD via React Admin UI (/app/datasets) ---
  const crudDatasetName = `P6 CRUD Dataset [${RUN_TAG}]`;
  const crudDatasetEdited = `P6 CRUD Dataset Edited [${RUN_TAG}]`;

  await client.navigate(`${FRONTEND_URL}/app/datasets`);
  await client.waitFor(
    `Boolean(Array.from(document.querySelectorAll('button')).find(b => b.innerText.includes('Add dataset') && !b.disabled))`,
    10000,
    'Admin Datasets Add button enabled',
  );
  await client.eval(`Array.from(document.querySelectorAll('button')).find(b => b.innerText.includes('Add dataset')).click()`);
  await client.waitFor(`Boolean(document.querySelector('[role="dialog"]'))`, 5000, 'Add Dataset modal');

  // Validation test: coverage_end before coverage_start
  await client.eval(`
    (() => {
      const dlg = document.querySelector('[role="dialog"]');
      const setVal = (el, val) => {
        const setter = Object.getOwnPropertyDescriptor(Object.getPrototypeOf(el), 'value').set;
        setter.call(el, val);
        el.dispatchEvent(new Event('input', { bubbles: true }));
        el.dispatchEvent(new Event('change', { bubbles: true }));
      };
      const sourceSel = dlg.querySelectorAll('select')[0];
      sourceSel.value = '${createdSourceObj.id}';
      sourceSel.dispatchEvent(new Event('change', { bubbles: true }));

      const textInputs = Array.from(dlg.querySelectorAll('input'));
      // 0=Dataset name, 1=Spatial resolution, 2=Pub date, 3=Retrieved at, 4=Coverage start, 5=Coverage end, 6=File hash, 7=Active checkbox
      setVal(textInputs[0], ${JSON.stringify(crudDatasetName)});
      setVal(textInputs[1], 'city');
      setVal(textInputs[3], '2026-11-26T10:00');
      setVal(textInputs[4], '2026-11-25');
      setVal(textInputs[5], '2026-11-20');
      dlg.querySelector('button[type="submit"]').click();
    })()
  `);
  const datasetValidationErr = await client.waitFor(
    `document.querySelector('[role="dialog"] [role="alert"]')?.innerText`,
    5000,
    'Dataset coverage date validation alert',
  );
  assert(datasetValidationErr.includes('Coverage end cannot precede coverage start'));

  // Fix coverage_end and set active
  await client.eval(`
    (() => {
      const dlg = document.querySelector('[role="dialog"]');
      const setVal = (el, val) => {
        const setter = Object.getOwnPropertyDescriptor(Object.getPrototypeOf(el), 'value').set;
        setter.call(el, val);
        el.dispatchEvent(new Event('input', { bubbles: true }));
        el.dispatchEvent(new Event('change', { bubbles: true }));
      };
      const textInputs = Array.from(dlg.querySelectorAll('input'));
      setVal(textInputs[5], '2026-11-26');
      if (!textInputs[7].checked) textInputs[7].click();
      dlg.querySelector('button[type="submit"]').click();
    })()
  `);
  await client.waitFor(
    `!document.querySelector('[role="dialog"]') && document.body.innerText.includes(${JSON.stringify(crudDatasetName)})`,
    10000,
    'Created CRUD Dataset visible in UI',
  );

  // Edit Dataset name
  await client.eval(`
    (() => {
      const h3 = Array.from(document.querySelectorAll('h3')).find(h => h.innerText === ${JSON.stringify(crudDatasetName)});
      const card = h3?.parentElement?.parentElement;
      Array.from(card.querySelectorAll('button')).find(b => b.innerText.includes('View / edit')).click();
    })()
  `);
  await client.waitFor(`Boolean(document.querySelector('[role="dialog"]'))`, 5000, 'Edit Dataset modal');
  await client.eval(`
    (() => {
      const dlg = document.querySelector('[role="dialog"]');
      const nameInput = dlg.querySelectorAll('input')[0];
      const setter = Object.getOwnPropertyDescriptor(Object.getPrototypeOf(nameInput), 'value').set;
      setter.call(nameInput, ${JSON.stringify(crudDatasetEdited)});
      nameInput.dispatchEvent(new Event('input', { bubbles: true }));
      nameInput.dispatchEvent(new Event('change', { bubbles: true }));
      dlg.querySelector('button[type="submit"]').click();
    })()
  `);
  await client.waitFor(
    `!document.querySelector('[role="dialog"]') && document.body.innerText.includes(${JSON.stringify(crudDatasetEdited)})`,
    10000,
    'Edited CRUD Dataset visible in UI',
  );

  const createdDatasetObj = await client.eval(`
    (async () => {
      const res = await fetch('/api/v1/admin/datasets/?search=' + encodeURIComponent(${JSON.stringify(crudDatasetEdited)}), { credentials: 'include' });
      const data = await res.json();
      return data.results.find(d => d.dataset_name === ${JSON.stringify(crudDatasetEdited)});
    })()
  `);
  assert(createdDatasetObj && createdDatasetObj.is_active === true);
  crudResults.dataset = {
    createdId: createdDatasetObj.id,
    validationRejected: datasetValidationErr,
    editedName: crudDatasetEdited,
  };

  // --- 5C: IndicatorObservation CRUD via React Admin UI (/app/observations) ---
  await client.navigate(`${FRONTEND_URL}/app/observations`);
  await client.waitFor(
    `Boolean(Array.from(document.querySelectorAll('button')).find(b => b.innerText.includes('Add observation') && !b.disabled))`,
    10000,
    'Admin Observations Add button enabled',
  );
  await client.eval(`Array.from(document.querySelectorAll('button')).find(b => b.innerText.includes('Add observation')).click()`);
  await client.waitFor(`Boolean(document.querySelector('[role="dialog"]'))`, 5000, 'Add Observation modal');

  // Test invalid period (period_end < period_start)
  await client.eval(`
    (() => {
      const dlg = document.querySelector('[role="dialog"]');
      const setVal = (el, val) => {
        const setter = Object.getOwnPropertyDescriptor(Object.getPrototypeOf(el), 'value').set;
        setter.call(el, val);
        el.dispatchEvent(new Event('input', { bubbles: true }));
        el.dispatchEvent(new Event('change', { bubbles: true }));
      };
      const sels = dlg.querySelectorAll('select');
      // 0=Area, 1=Dataset, 2=Indicator, 3=Quality, 4=Unit
      sels[0].value = sels[0].options[1].value;
      sels[0].dispatchEvent(new Event('change', { bubbles: true }));
      sels[1].value = '${createdDatasetObj.id}';
      sels[1].dispatchEvent(new Event('change', { bubbles: true }));
      sels[2].value = 'RAINFALL_24H';
      sels[2].dispatchEvent(new Event('change', { bubbles: true }));
      sels[3].value = 'VALID';
      sels[3].dispatchEvent(new Event('change', { bubbles: true }));

      const inputs = dlg.querySelectorAll('input');
      // 0=period_start, 1=period_end, 2=raw_value_numeric, 3=raw_value_text
      setVal(inputs[0], '2026-11-25');
      setVal(inputs[1], '2026-11-20');
      setVal(inputs[2], '12.5');
      dlg.querySelector('button[type="submit"]').click();
    })()
  `);
  const obsValidationErr = await client.waitFor(
    `document.querySelector('[role="dialog"] [role="alert"]')?.innerText`,
    5000,
    'Observation invalid period validation alert',
  );
  assert(obsValidationErr.includes('Period end cannot precede period start'));

  // Fix period and save RAINFALL_24H observation
  await client.eval(`
    (() => {
      const dlg = document.querySelector('[role="dialog"]');
      const inputs = dlg.querySelectorAll('input');
      const setter = Object.getOwnPropertyDescriptor(Object.getPrototypeOf(inputs[1]), 'value').set;
      setter.call(inputs[1], '2026-11-25');
      inputs[1].dispatchEvent(new Event('input', { bubbles: true }));
      inputs[1].dispatchEvent(new Event('change', { bubbles: true }));
      dlg.querySelector('button[type="submit"]').click();
    })()
  `);
  await client.waitFor(
    `!document.querySelector('[role="dialog"]') && document.body.innerText.includes(${JSON.stringify(crudDatasetEdited)}) && document.body.innerText.includes('12.500000')`,
    10000,
    'Created CRUD Observation visible in UI',
  );

  // Edit observation value from 12.5 to 18.75
  await client.eval(`
    (() => {
      const p = Array.from(document.querySelectorAll('p')).find(el => el.innerText.includes(${JSON.stringify(crudDatasetEdited)}) && el.innerText.includes('12.500000'));
      const card = p?.parentElement?.parentElement;
      Array.from(card.querySelectorAll('button')).find(b => b.innerText.includes('View / edit')).click();
    })()
  `);
  await client.waitFor(`Boolean(document.querySelector('[role="dialog"]'))`, 5000, 'Edit Observation modal');
  await client.eval(`
    (() => {
      const dlg = document.querySelector('[role="dialog"]');
      const numInput = dlg.querySelectorAll('input')[2];
      const setter = Object.getOwnPropertyDescriptor(Object.getPrototypeOf(numInput), 'value').set;
      setter.call(numInput, '18.75');
      numInput.dispatchEvent(new Event('input', { bubbles: true }));
      numInput.dispatchEvent(new Event('change', { bubbles: true }));
      dlg.querySelector('button[type="submit"]').click();
    })()
  `);
  await client.waitFor(
    `!document.querySelector('[role="dialog"]') && document.body.innerText.includes('18.750000')`,
    10000,
    'Edited CRUD Observation value visible in UI',
  );
  crudResults.observation = {
    datasetId: createdDatasetObj.id,
    validationRejected: obsValidationErr,
    editedValue: '18.750000',
  };

  // --- 5D: Django Admin (/admin/) RecommendationRule Full CRUD + Delete ---
  const crudRuleCode = `P6_CRUD_${RUN_TAG.replace(/[^A-Za-z0-9_]/g, '_')}`;
  const crudRuleTitleInitial = `P6 CRUD Synthetic Rule ${RUN_TAG}`;
  const crudRuleTitleEdited = `P6 CRUD Synthetic Rule Edited ${RUN_TAG}`;

  await client.navigate(`${BACKEND_URL}/admin/assessments/recommendationrule/add/`);
  await client.waitFor(
    `Boolean(document.querySelector('#id_rule_code') && document.querySelector('#id_condition_config'))`,
    10000,
    'Django admin RecommendationRule add form',
  );

  // Test invalid condition_config validation in Django Admin
  await client.eval(`
    (() => {
      document.querySelector('#id_rule_code').value = ${JSON.stringify(crudRuleCode)};
      document.querySelector('#id_title').value = ${JSON.stringify(crudRuleTitleInitial)};
      document.querySelector('#id_condition_config').value = '{"invalid": []}';
      document.querySelector('#id_recommendation_text').value = 'Synthetic E2E rule guidance.';
      document.querySelector('#id_priority').value = 'low';
      document.querySelector('#id_version').value = '1.0.0-e2e';
      document.querySelector('#id_is_active').checked = false;
      document.querySelector('input[name="_save"]').click();
    })()
  `);
  const ruleValidationErr = await client.waitFor(
    `document.querySelector('.errornote, .errorlist')?.innerText`,
    10000,
    'Django admin invalid RecommendationRule validation error',
  );

  // Fix condition_config to valid structure and save
  await client.eval(`
    (() => {
      document.querySelector('#id_condition_config').value = JSON.stringify({
        all: [{ field: 'status', operator: 'eq', value: 'SCORED' }]
      });
      document.querySelector('input[name="_save"]').click();
    })()
  `);
  await client.waitFor(
    `document.readyState === 'complete' && window.location.pathname === '/admin/assessments/recommendationrule/' && Boolean(document.body && document.body.innerText.includes(${JSON.stringify(crudRuleCode)}))`,
    10000,
    'Created synthetic RecommendationRule visible in Django Admin list',
  );

  // Open created rule to edit
  await client.eval(`
    (() => {
      const link = Array.from(document.querySelectorAll('#result_list a')).find(a => a.innerText.includes(${JSON.stringify(crudRuleCode)}));
      if (!link) throw new Error('Created rule link not found');
      link.click();
    })()
  `);
  await client.waitFor(`document.readyState === 'complete' && Boolean(document.querySelector('#id_title'))`, 10000, 'Edit synthetic RecommendationRule form');
  await client.eval(`
    (() => {
      document.querySelector('#id_title').value = ${JSON.stringify(crudRuleTitleEdited)};
      document.querySelector('input[name="_save"]').click();
    })()
  `);
  await client.waitFor(
    `document.readyState === 'complete' && window.location.pathname === '/admin/assessments/recommendationrule/' && Boolean(document.body && document.body.innerText.includes(${JSON.stringify(crudRuleTitleEdited)}))`,
    10000,
    'Edited synthetic RecommendationRule visible in list',
  );

  // Delete synthetic rule via Django Admin UI (confirmation page -> Yes, I'm sure)
  await client.eval(`
    (() => {
      const link = Array.from(document.querySelectorAll('#result_list a')).find(a => a.innerText.includes(${JSON.stringify(crudRuleCode)}));
      link.click();
    })()
  `);
  await client.waitFor(`document.readyState === 'complete' && Boolean(document.querySelector('a.deletelink'))`, 10000, 'Delete link on synthetic RecommendationRule');
  await client.eval(`document.querySelector('a.deletelink').click()`);
  await client.waitFor(
    `document.readyState === 'complete' && Boolean(document.querySelector('input[type="submit"][value*="Yes"]'))`,
    10000,
    'Django Admin delete confirmation button',
  );
  await client.eval(`document.querySelector('input[type="submit"][value*="Yes"]').click()`);
  await client.waitFor(
    `document.readyState === 'complete' && window.location.pathname === '/admin/assessments/recommendationrule/' && Boolean(document.querySelector('.messagelist'))`,
    10000,
    'Django Admin delete confirmation banner',
  );
  await client.navigate(`${BACKEND_URL}/admin/assessments/recommendationrule/`);
  await client.waitFor(
    `document.readyState === 'complete' && Boolean(document.body && !document.body.innerText.includes(${JSON.stringify(crudRuleCode)}))`,
    10000,
    'Deleted synthetic RecommendationRule no longer visible after reload',
  );

  // Log out from backend admin origin too
  await client.navigate(`${FRONTEND_URL}/login`);
  await logoutInBrowser(client);

  crudResults.recommendationRule = {
    ruleCode: crudRuleCode,
    validationRejected: ruleValidationErr,
    editedTitle: crudRuleTitleEdited,
    deletedAndVerifiedRemoved: true,
  };
  console.log('Scenario 5 PASSED:', JSON.stringify(crudResults, null, 2));
  return crudResults;
}

async function runScenario6CrossUserIsolation(client, studentARunId) {
  console.log(`\n=== SCENARIO 6: Cross-User Isolation (Target Run #${studentARunId}) ===`);
  await logoutInBrowser(client);
  await loginInUi(client, 'p6_student_b', TEST_PASSWORD);

  // Browser attempt to navigate to student A's detail page
  await client.navigate(`${FRONTEND_URL}/app/assessments/${studentARunId}`);
  const detailUiError = await client.waitFor(
    `document.querySelector('[role="alert"]')?.innerText || (document.body.innerText.includes('not found') ? 'not found' : '')`,
    10000,
    'cross-user assessment detail error alert',
  );

  // Direct API assertions
  const isolation = await client.eval(`
    (async () => {
      const detail = await fetch('/api/v1/assessments/${studentARunId}/', { credentials: 'include' });
      const csv = await fetch('/api/v1/assessments/${studentARunId}/export/?format=csv', { credentials: 'include' });
      const html = await fetch('/api/v1/assessments/${studentARunId}/export/?format=html', { credentials: 'include' });
      const listRes = await fetch('/api/v1/assessments/?page_size=50', { credentials: 'include' });
      const listData = await listRes.json();
      const visibleIds = (listData.results || []).map(r => r.id);
      return {
        detailStatus: detail.status,
        csvStatus: csv.status,
        htmlStatus: html.status,
        listCount: listData.count,
        runVisibleInStudentBHistory: visibleIds.includes(${studentARunId}),
      };
    })()
  `);
  assert.strictEqual(isolation.detailStatus, 404, `Expected 404 on cross-user detail, got ${isolation.detailStatus}`);
  assert.strictEqual(isolation.csvStatus, 404, `Expected 404 on cross-user CSV export, got ${isolation.csvStatus}`);
  assert.strictEqual(isolation.htmlStatus, 404, `Expected 404 on cross-user HTML export, got ${isolation.htmlStatus}`);
  assert.strictEqual(isolation.runVisibleInStudentBHistory, false, 'Student A run leaked into Student B history');

  console.log('Scenario 6 PASSED:', { studentARunId, detailUiError, ...isolation });
  return isolation;
}

async function runExtendedSuite() {
  console.log('=== STARTING PART 6 EXTENDED BROWSER E2E SUITE ===');
  console.log(`Frontend URL: ${FRONTEND_URL}`);
  console.log(`Backend URL:  ${BACKEND_URL}`);
  console.log(`Chrome CDP:   ${CDP_URL}`);
  console.log(`Run Tag:      ${RUN_TAG}`);

  const target = await httpPut(`${CDP_URL}/json/new?${FRONTEND_URL}/login`);
  const client = new ChromeClient(target.webSocketDebuggerUrl);
  await client.ready;
  await client.send('Page.enable');
  await client.send('Runtime.enable');
  await delay(600);

  try {
    await logoutInBrowser(client);
    await loginInUi(client, 'p6_student_a', TEST_PASSWORD);

    const demoRunId = await runScenario1ScoredDemo(client);
    const histRunId = await runScenario2PopulatedHistorical(client);
    const registeredUser = await runScenario3Registration(client);
    await runScenario4AdminAuthz(client);
    const crudResults = await runScenario5AdminCrud(client);
    await runScenario6CrossUserIsolation(client, histRunId);
    await logoutInBrowser(client);

    console.log('\n=== ALL 6 PART 6 E2E SCENARIOS PASSED SUCCESSFULLY ===');
    console.log(
      JSON.stringify(
        {
          demoRunId,
          historicalRunId: histRunId,
          registeredStudentUsername: registeredUser,
          crudCreatedSourceId: crudResults.dataSource.createdId,
          crudCreatedDatasetId: crudResults.dataset.createdId,
        },
        null,
        2,
      ),
    );
  } finally {
    client.close();
  }
}

runExtendedSuite().catch((err) => {
  console.error('\n*** PART 6 BROWSER E2E FAILURE ***:', err);
  process.exit(1);
});
