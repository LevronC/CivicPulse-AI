const test = require('node:test');
const assert = require('node:assert/strict');
const React = require('react');
const { renderToStaticMarkup } = require('react-dom/server');
const renderer = require('react-test-renderer');
const load = require('./load-ts.cjs');
const { act } = React;
globalThis.IS_REACT_ACT_ENVIRONMENT = true;
const { FeedStatus, FeedEmptyState } = load('features/events/components/feed-status.tsx');

test('empty feed explains cadence and filtered empty state is distinct', () => {
  assert.match(renderToStaticMarkup(React.createElement(FeedEmptyState)), /No events yet. The pipeline refreshes every 6 hours./);
  assert.match(renderToStaticMarkup(React.createElement(FeedEmptyState, { filtered: true })), /No events match/);
});
test('status uses newest event timestamp, never invented connection state', () => {
  const html = renderToStaticMarkup(React.createElement(FeedStatus, { events: [
    { updated_at: '2026-01-03T12:00:00Z' }, { updated_at: '2026-01-01T00:00:00Z' }, { updated_at: 'invalid' },
  ] }));
  assert.match(html, /Auto-refresh every 60s/);
  assert.match(html, /Last updated/);
  assert.match(html, /2026-01-03T12:00:00.000Z/);
  assert.doesNotMatch(html, /Online|Offline|Loading/);
  assert.doesNotMatch(renderToStaticMarkup(React.createElement(FeedStatus, { events: [] })), /Last updated/);
});

function harness(list) {
  const { useEvents } = load('features/events/hooks/use-events.ts', {
    '../../../lib/api-client': { api: { events: { list } }, ApiError: class extends Error {} },
  });
  let state;
  function Component({ filters = {} }) { state = useEvents(filters); return null; }
  return { Component, state: () => state };
}

test('zero results stop loading; polls real events at 60s and clears interval on unmount', async (t) => {
  let tick, cleared = false, calls = 0;
  t.mock.method(global, 'setInterval', (fn, ms) => { assert.equal(ms, 60000); tick = fn; return 123; });
  t.mock.method(global, 'clearInterval', (id) => { assert.equal(id, 123); cleared = true; });
  const h = harness(async () => ++calls === 1 ? { items: [], total: 0 } : { items: [{ id: 'new' }], total: 1 });
  let root;
  await act(async () => { root = renderer.create(React.createElement(h.Component)); });
  assert.equal(h.state().loading, false);
  assert.equal(h.state().total, 0);
  await act(async () => { tick(); });
  assert.equal(h.state().events[0].id, 'new');
  assert.equal(h.state().loading, false);
  await act(async () => root.unmount());
  assert.equal(cleared, true);
});

test('failure exits loading and a later poll recovers', async (t) => {
  let tick, calls = 0;
  t.mock.method(global, 'setInterval', (fn) => { tick = fn; return 1; });
  t.mock.method(global, 'clearInterval', () => {});
  const h = harness(async () => { if (++calls === 1) throw new Error('down'); return { items: [], total: 0 }; });
  let root;
  await act(async () => { root = renderer.create(React.createElement(h.Component)); });
  assert.equal(h.state().loading, false);
  assert.match(h.state().error, /Unable to refresh/);
  await act(async () => tick());
  assert.equal(h.state().error, null);
  await act(async () => root.unmount());
});

test('late response for previous filters cannot overwrite newer results', async (t) => {
  t.mock.method(global, 'setInterval', () => 1);
  t.mock.method(global, 'clearInterval', () => {});
  let resolveOld;
  const h = harness((filters) => filters.topic === 'old' ? new Promise(resolve => { resolveOld = resolve; }) : Promise.resolve({ items: [{ id: 'current' }], total: 1 }));
  let root;
  await act(async () => { root = renderer.create(React.createElement(h.Component, { filters: { topic: 'old' } })); });
  await act(async () => { root.update(React.createElement(h.Component, { filters: { topic: 'new' } })); });
  await act(async () => resolveOld({ items: [{ id: 'obsolete' }], total: 1 }));
  assert.equal(h.state().events[0].id, 'current');
  await act(async () => root.unmount());
});

test('requests are uncached and aborted after 15s', async (t) => {
  let timeout, cleared = false;
  t.mock.method(global, 'setTimeout', (fn, ms) => { assert.equal(ms, 15000); timeout = fn; return 1; });
  t.mock.method(global, 'clearTimeout', () => { cleared = true; });
  t.mock.method(global, 'fetch', async (_, init) => {
    assert.equal(init.cache, 'no-store');
    return new Promise((_, reject) => init.signal.addEventListener('abort', () => reject(new Error('aborted'))));
  });
  const { api } = load('lib/api-client.ts', { './api-base': { getApiBase: () => '/api' } });
  const request = api.events.list();
  timeout();
  await assert.rejects(request, /aborted/);
  assert.equal(cleared, true);
});

test('compact metrics do not claim an offline or live stream', () => {
  const { InlineMetrics } = load('features/dashboard/components/inline-metrics.tsx');
  const html = renderToStaticMarkup(React.createElement(InlineMetrics, { events: [], total: 0, connected: false }));
  assert.doesNotMatch(html, /Offline|Online|Live|Stream/);
});

test('sidebar does not claim the demo user is online', () => {
  const { Sidebar } = load('features/layout/sidebar.tsx', {
    'next/navigation': { usePathname: () => '/' },
    'next/link': ({ children, ...props }) => React.createElement('a', props, children),
  });
  const html = renderToStaticMarkup(React.createElement(Sidebar));
  assert.doesNotMatch(html, /Online|Offline/);
  assert.match(html, /Portfolio demo/);
});

test('full dashboard metrics describe polling rather than a stream connection', () => {
  const { StatsBar } = load('features/dashboard/components/stats-bar.tsx');
  const html = renderToStaticMarkup(React.createElement(StatsBar, { events: [], total: 0, connected: false }));
  assert.doesNotMatch(html, /Offline|Online|Live|Stream/);
  assert.match(html, /Every 60s/);
});
