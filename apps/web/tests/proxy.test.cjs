const test = require('node:test');
const assert = require('node:assert/strict');
const load = require('./load-ts.cjs');

test('proxy never grants its server key to anonymous mutations; forwards caller credentials', async (t) => {
  const oldKey = process.env.API_KEY;
  process.env.API_KEY = 'server-secret';
  t.after(() => { if (oldKey === undefined) delete process.env.API_KEY; else process.env.API_KEY = oldKey; });
  const seen = [];
  t.mock.method(global, 'fetch', async (_, init) => {
    seen.push(init.headers.get('x-api-key'));
    return new Response('{}', { status: init.headers.has('x-api-key') ? 200 : 401 });
  });
  const { POST } = load('app/api/[...path]/route.ts');
  const req = (headers) => ({ method: 'POST', headers: new Headers(headers), body: null, nextUrl: new URL('https://web.example/api/ingest') });
  assert.equal((await POST(req({}), { params: Promise.resolve({ path: ['ingest'] }) })).status, 401);
  assert.equal((await POST(req({ 'x-api-key': 'caller-key' }), { params: Promise.resolve({ path: ['ingest'] }) })).status, 200);
  assert.deepEqual(seen, [null, 'caller-key']);
});

for (const method of ['PUT', 'PATCH', 'DELETE']) {
  test(`${method} awaits async route params and does not inject a server key`, async (t) => {
    const oldKey = process.env.API_KEY;
    process.env.API_KEY = 'server-secret';
    t.after(() => { if (oldKey === undefined) delete process.env.API_KEY; else process.env.API_KEY = oldKey; });
    t.mock.method(global, 'fetch', async (url, init) => {
      assert.match(url, /\/events\/example\?topic=politics$/);
      assert.equal(init.method, method);
      assert.equal(init.headers.has('x-api-key'), false);
      return new Response('{}', { status: 401 });
    });
    const route = load('app/api/[...path]/route.ts');
    const req = { method, headers: new Headers(), body: null, nextUrl: new URL('https://web.example/api/events/example?topic=politics') };
    const response = await route[method](req, { params: Promise.resolve({ path: ['events', 'example'] }) });
    assert.equal(response.status, 401);
  });
}

test('GET proxy remains dynamic and bypasses upstream caching for repeated requests', async (t) => {
  let calls = 0;
  t.mock.method(global, 'fetch', async (_, init) => {
    assert.equal(init.cache, 'no-store');
    assert.equal(init.headers.has('x-api-key'), false);
    return Response.json({ total: ++calls });
  });
  const route = load('app/api/[...path]/route.ts');
  assert.equal(route.dynamic, 'force-dynamic');
  const req = { method: 'GET', headers: new Headers(), nextUrl: new URL('https://web.example/api/events') };
  for (let expected = 1; expected <= 2; expected++) {
    const response = await route.GET(req, { params: Promise.resolve({ path: ['events'] }) });
    assert.equal(response.headers.get('cache-control'), 'no-cache');
    assert.equal((await response.json()).total, expected);
  }
});

test('event and intelligence clients explicitly request fresh data', async (t) => {
  const paths = [];
  t.mock.method(global, 'fetch', async (url, init) => {
    paths.push(url);
    assert.equal(init.cache, 'no-store');
    return Response.json({ items: [], total: 0 });
  });
  const { api } = load('lib/api-client.ts', { './api-base': { getApiBase: () => '/api' } });
  await api.events.list();
  await api.intelligence.pulse();
  await api.intelligence.breaking();
  await api.intelligence.narrativeMap();
  await api.intelligence.topEntities();
  assert.equal(paths.length, 5);
});
