import assert from 'node:assert/strict';
import { resolve } from 'node:path';
import process from 'node:process';
import { test } from 'node:test';
import { pathToFileURL } from 'node:url';

const outputDirectory = process.env.RAICHO_WEB_BUILD_DIR ?? 'web/dist';
const load = (name) => import(pathToFileURL(resolve(outputDirectory, name)).href);
const { NOTICE_TEXT, describeReading, followNarrowLayout, readMessage, readingFailureMessage } =
  await load('reading.js');

const message = {
  subject: 'Quarterly notes',
  author: 'Zoë <zoe@raicho.test>',
  to: ['reader@raicho.test'],
  cc: [],
  recipients_truncated: false,
  date: '2026-12-01T09:30:00Z',
  text: 'Hello',
  html: 'none',
  attachments: [],
  attachments_truncated: false,
  notices: [],
};
const busy = { ok: false, failure: { kind: 'api', code: 'backend_busy' } };
const noWait = async () => undefined;

function answers(...results) {
  const paths = [];
  const request = async (path) => {
    paths.push(path);
    return results.shift();
  };
  return { paths, request };
}

test('a busy read is retried once and a second busy answer is reported', async () => {
  const retried = answers(busy, { ok: true, document: message });
  assert.deepEqual(await readMessage('gen.a/b', undefined, retried.request, noWait), { ok: true, document: message });
  assert.deepEqual(retried.paths, ['/api/mail/messages/gen.a%2Fb', '/api/mail/messages/gen.a%2Fb']);
  const twice = answers(busy, busy, { ok: true, document: message });
  assert.deepEqual(await readMessage('gen.a', undefined, twice.request, noWait), busy);
  assert.equal(twice.paths.length, 2);
});

test('other failures and empty answers are not retried', async () => {
  const stale = { ok: false, failure: { kind: 'api', code: 'stale_handle' } };
  const failed = answers(stale);
  assert.deepEqual(await readMessage('gen.a', undefined, failed.request, noWait), stale);
  assert.equal(failed.paths.length, 1);
  const empty = answers({ ok: true, document: null });
  assert.deepEqual(await readMessage('gen.a', undefined, empty.request, noWait), {
    ok: false,
    failure: { kind: 'invalid' },
  });
});

test('every notice has text, and a stale message says to reload its list before reopening it', () => {
  assert.deepEqual(Object.keys(NOTICE_TEXT).sort(), ['body_truncated', 'decryption_failed', 'partial', 'too_large']);
  assert.match(
    readingFailureMessage({ kind: 'api', code: 'stale_handle' }),
    /out of date.*Choose its mailbox again to reload the list, then open it/u,
  );
  assert.match(readingFailureMessage({ kind: 'api', code: 'backend_busy' }), /busy/u);
});

const ready = (overrides) => ({ status: 'ready', value: { ...message, ...overrides } });

test('a loading or failed read shows its state, and a failure says why', () => {
  assert.deepEqual(describeReading({ status: 'loading' }, false), { state: 'loading' });
  const moved = describeReading({ status: 'failed', failure: { kind: 'api', code: 'stale_handle' } }, false);
  assert.equal(moved.state, 'failed');
  assert.match(moved.failure, /out of date/u);
});

test('a read message shows its headers and text', () => {
  const view = describeReading(ready({}), false);
  assert.equal(view.state, 'ready');
  assert.equal(view.subject, 'Quarterly notes');
  assert.deepEqual(view.headers, [
    ['From', 'Zoë <zoe@raicho.test>'],
    ['To', 'reader@raicho.test'],
  ]);
  assert.equal(view.text, 'Hello');
  assert.equal(view.empty, false);
  assert.deepEqual(view.notes, []);
});

test('a read message explains what it cannot show', () => {
  const view = describeReading(
    ready({
      subject: '',
      author: '',
      cc: ['a@raicho.test', 'b@raicho.test'],
      recipients_truncated: true,
      text: undefined,
    }),
    true,
  );
  assert.equal(view.subject, '(no subject)');
  assert.deepEqual(view.headers, [
    ['From', '(no address)'],
    ['To', 'reader@raicho.test'],
    ['Cc', 'a@raicho.test, b@raicho.test'],
  ]);
  assert.equal(view.notes.length, 2);
  assert.match(view.notes[0], /not connected/u);
  assert.match(view.notes[1], /recipients/u);
  assert.equal(view.empty, true);
  const partial = describeReading(ready({ text: undefined, notices: ['partial'] }), false);
  assert.deepEqual(partial.notices, [NOTICE_TEXT.partial]);
  assert.equal(partial.empty, false);
});

test('an empty plain body counts as no text', () => {
  const view = describeReading(ready({ text: '' }), false);
  assert.equal(view.text, undefined);
  assert.equal(view.empty, true);
});

test('an aborted read sends no busy retry and passes its signal to the request', async () => {
  const controller = new globalThis.AbortController();
  const signals = [];
  const request = async (path, signal) => {
    signals.push(signal);
    return busy;
  };
  await readMessage('gen.a', controller.signal, request, async () => controller.abort());
  assert.deepEqual(signals, [controller.signal]);
});

test('a stale message offers no retry, and other failures do', () => {
  const failedWith = (code) => describeReading({ status: 'failed', failure: { kind: 'api', code } }, false);
  assert.equal(failedWith('stale_handle').retry, false);
  assert.equal(failedWith('backend_busy').retry, true);
});

test('the reading pane shows headers and text but leaves attachments to slice 4', () => {
  const view = describeReading(
    ready({ attachments: [{ id: 'gen.c', name: 'a.txt', content_type: 'text/plain', size: 1 }] }),
    false,
  );
  assert.equal('attachments' in view, false);
  assert.equal('attachmentsTruncated' in view, false);
});

test('the pane takes focus when the layout turns narrow, and stops listening when it closes', () => {
  const listeners = new Set();
  const layout = {
    matches: false,
    addEventListener: (_type, listener) => listeners.add(listener),
    removeEventListener: (_type, listener) => listeners.delete(listener),
  };
  let focused = 0;
  const stop = followNarrowLayout(layout, () => {
    focused += 1;
  });
  assert.equal(focused, 0);
  for (const listener of listeners) listener({ matches: false });
  assert.equal(focused, 0);
  for (const listener of listeners) listener({ matches: true });
  assert.equal(focused, 1);
  stop();
  assert.equal(listeners.size, 0);
  followNarrowLayout({ ...layout, matches: true }, () => {
    focused += 1;
  });
  assert.equal(focused, 2);
});
