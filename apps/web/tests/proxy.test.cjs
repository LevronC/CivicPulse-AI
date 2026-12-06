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
  assert.equal((await POST(req({}), { params: { path: ['ingest'] } })).status, 401);
  assert.equal((await POST(req({ 'x-api-key': 'caller-key' }), { params: { path: ['ingest'] } })).status, 200);
  assert.deepEqual(seen, [null, 'caller-key']);
});
