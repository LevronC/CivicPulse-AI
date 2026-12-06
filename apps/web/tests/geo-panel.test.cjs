const test = require('node:test');
const assert = require('node:assert/strict');
const React = require('react');
const { renderToStaticMarkup } = require('react-dom/server');
const load = require('./load-ts.cjs');
const { GeoPanel } = load('features/dashboard/components/geo-panel.tsx', {
  '../../../ui/status-badge': { TopicBadge: () => null },
});
for (const embedded of [false, true]) {
  test(`geo panel labels placeholder coordinates as demo (embedded=${embedded})`, () => {
    const html = renderToStaticMarkup(React.createElement(GeoPanel, { embedded, events: [
      { id: 'e', title: 'Example event', latitude: 35, longitude: 139, topic: 'other' },
    ] }));
    assert.match(html, /Demo locations/);
    assert.match(html, /topic-based placeholders, not actual event locations/);
    assert.match(html, /35\.0/);
  });
}
test('empty geo panel does not imply events have been geolocated', () => {
  const html = renderToStaticMarkup(React.createElement(GeoPanel, { events: [] }));
  assert.doesNotMatch(html, /geolocated|actual event locations|\d+\.\d+/);
});
