import assert from 'node:assert/strict';
import { Buffer } from 'node:buffer';
import { resolve } from 'node:path';
import process from 'node:process';
import { performance } from 'node:perf_hooks';
import { test } from 'node:test';
import { setImmediate } from 'node:timers';
import { pathToFileURL } from 'node:url';
import { TextDecoder, TextEncoder } from 'node:util';

function built(path) {
  return import(pathToFileURL(resolve(process.env.RAICHO_EXTENSION_BUILD_DIR, path)).href);
}

const { createMailAdapter } = await built('extension/src/mail_adapter.js');
const { createHandleRegistry } = await built('extension/src/mail_handles.js');
const { decodeFrame } = await built('protocol/typescript/src/decode_frame.js');
const { LIMITS } = await built('protocol/typescript/src/limits_generated.js');

const encoder = new TextEncoder();
const FOLDER = 'account1:/INBOX';

function event() {
  const listeners = [];
  return {
    addListener: (listener) => listeners.push(listener),
    fire: async (...values) => {
      for (const listener of listeners) await listener(...values);
    },
  };
}

function deferred() {
  let settle;
  const promise = new Promise((resolve, reject) => {
    settle = { resolve, reject };
  });
  return { promise, ...settle };
}

function message(id, changes = {}) {
  return {
    id,
    date: new Date(Date.UTC(2026, 11, 1, 9, 30)),
    author: 'Zoë <zoe@raicho.test>',
    recipients: ['Reader <reader@raicho.test>'],
    ccList: ['Copy <copy@raicho.test>'],
    subject: 'Quarterly notes',
    size: 4096,
    headersOnly: false,
    parts: [{ contentType: 'text/plain', content: 'Hello\nworld' }],
    attachments: [],
    ...changes,
  };
}

function thunderbird(messages) {
  const byId = new Map(messages.map((entry) => [entry.id, entry]));
  const api = {
    calls: [],
    accounts: { list: async () => [], onDeleted: event() },
    folders: { query: async () => [], onRenamed: event(), onMoved: event(), onDeleted: event() },
    messages: {
      list: async () => ({ id: null, messages: messages.map((entry) => ({ ...entry })) }),
      continueList: async () => ({ id: null, messages: [] }),
      abortList: async () => undefined,
      get: async (id) => {
        api.calls.push(['get', id]);
        const found = byId.get(id);
        if (!found) throw new Error(`Message not found: ${String(id)}.`);
        return found;
      },
      listInlineTextParts: async (id) => {
        api.calls.push(['listInlineTextParts', id]);
        const found = byId.get(id);
        if (!found) throw new Error(`Message not found: ${String(id)}.`);
        if (found.unreadable) throw new Error(`Error reading message ${String(id)}`);
        return found.parts;
      },
      listAttachments: async (id) => {
        api.calls.push(['listAttachments', id]);
        const found = byId.get(id);
        if (!found) throw new Error(`Message not found: ${String(id)}.`);
        if (found.encrypted) throw new Error(`Error decrypting message ${String(id)}`);
        return found.attachments;
      },
      onMoved: event(),
      onDeleted: event(),
    },
    messengerUtilities: {
      convertToPlainText: async (html) => html.replace(/<[^>]*>/gu, ''),
    },
  };
  return api;
}

function frame(result) {
  const raw = JSON.stringify({
    type: 'reply',
    protocol_version: LIMITS.protocol_version,
    generation: 'b'.repeat(32),
    request_id: 2147483647,
    result,
    mac: 'a'.repeat(64),
  });
  assert.ok(encoder.encode(raw).byteLength <= LIMITS.maximum_control_bytes);
  decodeFrame(raw, 'client_control', 'b'.repeat(32));
  return result;
}

async function execute(adapter, operation) {
  return frame(await adapter.execute(operation));
}

// Message handles come from a mailbox listing, as they do for the server.
async function opened(messages, clock = { now: 0 }) {
  const api = thunderbird(messages);
  api.accounts.list = async () => [{ id: 'account1', name: 'Account', type: 'imap', identities: [] }];
  api.folders.query = async () => [{ id: FOLDER, accountId: 'account1', name: 'INBOX', path: '/INBOX' }];
  // A null clock leaves the adapter on its default clock.
  const adapter = clock === null ? createMailAdapter(api) : createMailAdapter(api, () => clock.now);
  const { accounts } = await adapter.execute({ name: 'list_accounts' });
  const { mailboxes } = await adapter.execute({ name: 'list_mailboxes', account: accounts[0].id });
  const { messages: summaries } = await adapter.execute({ name: 'list_messages', mailbox: mailboxes[0].id });
  return { api, adapter, handles: summaries.map((summary) => summary.id) };
}

async function read(adapter, handle, kind = 'plain') {
  return execute(adapter, { name: 'read_message', message: handle, body: kind });
}

async function body(adapter, result) {
  const bytes = [];
  let offset = 0;
  for (;;) {
    const chunk = await execute(adapter, { name: 'read_transfer', transfer: result.body.transfer, offset });
    assert.equal(chunk.kind, 'chunk');
    assert.equal(chunk.offset, offset);
    const decoded = Buffer.from(chunk.data, 'base64');
    assert.ok(decoded.byteLength <= LIMITS.maximum_transfer_chunk_bytes);
    bytes.push(decoded);
    offset += decoded.byteLength;
    if (chunk.last) break;
  }
  const joined = Buffer.concat(bytes);
  assert.equal(joined.byteLength, result.body.size);
  return new TextDecoder('utf-8', { fatal: true }).decode(joined);
}

test('a message reply carries headers, recipients, and a plain body transfer', async () => {
  const { adapter, handles, api } = await opened([message(7)]);
  const result = await read(adapter, handles[0]);
  assert.deepEqual(
    { ...result, body: undefined },
    {
      kind: 'message',
      subject: 'Quarterly notes',
      author: 'Zoë <zoe@raicho.test>',
      to: ['Reader <reader@raicho.test>'],
      cc: ['Copy <copy@raicho.test>'],
      recipients_truncated: false,
      date: '2026-12-01T09:30:00Z',
      body: undefined,
      html: 'none',
      attachments: [],
      attachments_truncated: false,
      notices: [],
    },
  );
  assert.equal(await body(adapter, result), 'Hello\nworld');
  assert.deepEqual(
    api.calls.map(([name]) => name),
    ['get', 'listInlineTextParts', 'listAttachments'],
  );
  // The last chunk closed the transfer.
  assert.deepEqual(await execute(adapter, { name: 'read_transfer', transfer: result.body.transfer, offset: 11 }), {
    kind: 'error',
    code: 'stale_cursor',
  });
});

test('the first plain and HTML parts are selected and HTML becomes plain text when alone', async () => {
  const { adapter, handles } = await opened([
    message(1, {
      parts: [
        { contentType: 'text/plain', content: 'First plain' },
        { contentType: 'text/html', content: '<p>First html</p>' },
        { contentType: 'text/plain', content: 'Second plain' },
      ],
    }),
    message(2, { parts: [{ contentType: 'text/html', content: '<p>Only <b>html</b></p>' }] }),
    message(3, { parts: [] }),
  ]);
  const both = await read(adapter, handles[0]);
  assert.equal(both.html, 'available');
  assert.equal(await body(adapter, both), 'First plain');
  const html = await read(adapter, handles[1]);
  assert.equal(html.html, 'available');
  assert.equal(await body(adapter, html), 'Only html');
  const empty = await read(adapter, handles[2]);
  assert.equal(empty.body, undefined);
  assert.equal(empty.html, 'none');
});

test('a plain body over the part limit is cut at a code point with a notice, and large HTML is oversized', async () => {
  const limit = LIMITS.maximum_body_part_bytes;
  const plain = `${'a'.repeat(limit - 1)}ä tail`;
  const { adapter, handles } = await opened([
    message(1, {
      parts: [
        { contentType: 'text/plain', content: plain },
        { contentType: 'text/html', content: `<p>${'b'.repeat(limit)}</p>` },
      ],
    }),
    message(2, { parts: [{ contentType: 'text/html', content: `<p>${'ä'.repeat((limit - 8) / 2)}b</p>` }] }),
  ]);
  assert.equal((await read(adapter, handles[1])).html, 'available');
  const result = await read(adapter, handles[0]);
  assert.deepEqual(result.notices, ['body_truncated']);
  assert.equal(result.html, 'oversized');
  assert.equal(result.body.size, limit - 1);
  assert.equal(await body(adapter, result), 'a'.repeat(limit - 1));
});

test('the html kind transfers the first HTML part unconverted, and plain keeps its own text', async () => {
  const { adapter, handles, api } = await opened([
    message(1, {
      parts: [
        { contentType: 'text/plain', content: 'First plain' },
        { contentType: 'text/html', content: '<p>First <b>html</b> ä</p>' },
        { contentType: 'text/html', content: '<p>Second html</p>' },
      ],
    }),
    message(2, { parts: [{ contentType: 'text/html', content: '<p>Only html</p>' }] }),
  ]);
  const converted = [];
  api.messengerUtilities.convertToPlainText = async (html) => {
    converted.push(html);
    return html;
  };
  const both = await read(adapter, handles[0], 'html');
  assert.equal(both.html, 'available');
  assert.deepEqual(both.notices, []);
  assert.equal(await body(adapter, both), '<p>First <b>html</b> ä</p>');
  assert.deepEqual(converted, []);
  assert.equal(await body(adapter, await read(adapter, handles[0])), 'First plain');
  assert.equal(await body(adapter, await read(adapter, handles[1], 'html')), '<p>Only html</p>');
});

test('the html kind answers headers without a body when the message has no HTML part', async () => {
  const { adapter, handles } = await opened([message(1)]);
  const result = await read(adapter, handles[0], 'html');
  assert.deepEqual(
    [result.kind, result.subject, result.html, result.body, result.notices],
    ['message', 'Quarterly notes', 'none', undefined, []],
  );
});

test('an HTML part above the limit is oversized with no body and no truncation notice, and one at the limit is read', async () => {
  const limit = LIMITS.maximum_body_part_bytes;
  const { adapter, handles } = await opened([
    message(1, { parts: [{ contentType: 'text/html', content: `<p>${'b'.repeat(limit)}</p>` }] }),
    message(2, { parts: [{ contentType: 'text/html', content: `<p>${'ä'.repeat((limit - 8) / 2)}b</p>` }] }),
  ]);
  const oversized = await read(adapter, handles[0], 'html');
  assert.deepEqual([oversized.html, oversized.body, oversized.notices], ['oversized', undefined, []]);
  const exact = await read(adapter, handles[1], 'html');
  assert.equal(exact.html, 'available');
  assert.equal(exact.body.size, limit);
});

test('messages above the raw limit and partial messages are not read', async () => {
  const { adapter, handles, api } = await opened([
    message(1, { size: LIMITS.maximum_raw_message_bytes + 1 }),
    message(2, { headersOnly: true }),
  ]);
  const large = await read(adapter, handles[0]);
  assert.deepEqual([large.notices, large.body, large.html], [['too_large'], undefined, 'none']);
  const partial = await read(adapter, handles[1]);
  assert.deepEqual([partial.notices, partial.body], [['partial'], undefined]);
  assert.deepEqual(
    api.calls.map(([name]) => name),
    ['get', 'get'],
  );
});

test('a message Thunderbird cannot decrypt answers headers with a notice', async () => {
  const { adapter, handles } = await opened([message(1, { encrypted: true })]);
  const result = await read(adapter, handles[0]);
  assert.deepEqual([result.notices, result.body, result.attachments], [['decryption_failed'], undefined, []]);
});

test('a live handle whose message is gone answers stale_handle and other read failures answer failed', async () => {
  const { adapter, handles, api } = await opened([message(1), message(2, { unreadable: true })]);
  api.messages.get = async (id) => {
    if (id === 1) throw new Error('Message not found: 1.');
    return message(id, { unreadable: true });
  };
  assert.deepEqual(await read(adapter, handles[0]), { kind: 'error', code: 'stale_handle' });
  assert.deepEqual(await read(adapter, handles[1]), { kind: 'error', code: 'failed' });
  assert.deepEqual(await read(adapter, 'Z'.repeat(22)), { kind: 'error', code: 'stale_handle' });
});

test('attachments receive stable handles, and a deleted message reads as stale', async () => {
  const attachments = [
    { name: 'notes\u0007.txt', contentType: 'text/plain', size: 42, partName: '1.2' },
    { name: '', contentType: 'image/png', size: 9, partName: '1.3' },
  ];
  const { adapter, handles, api } = await opened([message(1, { attachments })]);
  const result = await read(adapter, handles[0]);
  assert.deepEqual(
    result.attachments.map(({ id, ...rest }) => [/^[A-Za-z0-9_-]{22}$/u.test(id), rest]),
    [
      [true, { name: 'notes .txt', content_type: 'text/plain', size: 42 }],
      [true, { name: '', content_type: 'image/png', size: 9 }],
    ],
  );
  const again = await read(adapter, handles[0]);
  assert.deepEqual(
    again.attachments.map((attachment) => attachment.id),
    result.attachments.map((attachment) => attachment.id),
  );
  await api.messages.onDeleted.fire({ id: null, messages: [{ id: 1 }] });
  assert.deepEqual(await read(adapter, handles[0]), { kind: 'error', code: 'stale_handle' });
});

test('attachment handles end with their message, folder, or account', () => {
  const registry = createHandleRegistry();
  const issue = (message, partName, folder = FOLDER) =>
    registry.issue({ kind: 'attachment', key: `${String(message)}/${partName}`, folder, message });
  const first = issue(1, '1.2');
  const second = issue(2, '1.2');
  const other = issue(3, '1.2', 'account2:/INBOX');
  registry.forgetMessage(1);
  assert.equal(registry.resolve(first, 'attachment'), undefined);
  assert.equal(registry.resolve(second, 'attachment')?.message, 2);
  registry.forgetFolder(FOLDER);
  assert.equal(registry.resolve(second, 'attachment'), undefined);
  registry.forgetAccount('account2');
  assert.equal(registry.resolve(other, 'attachment'), undefined);
});

test('recipients and attachments fill the reply up to the byte budget and set truncation flags', async () => {
  const many = Array.from({ length: 400 }, (_, index) => `${'R'.repeat(100)} ${String(index)} <r@raicho.test>`);
  const attachments = Array.from({ length: 400 }, (_, index) => ({
    name: `${'n'.repeat(200)}${String(index)}`,
    contentType: 'application/octet-stream',
    size: index,
    partName: `1.${String(index)}`,
  }));
  const { adapter, handles } = await opened([message(1, { recipients: many, ccList: many, attachments })]);
  const result = await read(adapter, handles[0]);
  assert.equal(result.recipients_truncated, true);
  assert.equal(result.attachments_truncated, true);
  assert.ok(result.to.length > 0 && result.attachments.length < 400);
});

test('an offset that does not match the transfer fails it, and close answers closed', async () => {
  const { adapter, handles } = await opened([message(1)]);
  const result = await read(adapter, handles[0]);
  const transfer = result.body.transfer;
  assert.deepEqual(await execute(adapter, { name: 'read_transfer', transfer, offset: 5 }), {
    kind: 'error',
    code: 'invalid_request',
  });
  assert.deepEqual(await execute(adapter, { name: 'read_transfer', transfer, offset: 0 }), {
    kind: 'error',
    code: 'stale_cursor',
  });
  const second = await read(adapter, handles[0]);
  assert.deepEqual(await execute(adapter, { name: 'close_transfer', transfer: second.body.transfer }), {
    kind: 'closed',
  });
  assert.deepEqual(await execute(adapter, { name: 'close_transfer', transfer: second.body.transfer }), {
    kind: 'closed',
  });
});

test('the body budget counts reads until both list calls settle, then open transfers', async () => {
  const { adapter, handles, api } = await opened([message(1)]);
  const pending = [];
  api.messages.listAttachments = () => {
    const call = deferred();
    pending.push(call);
    return call.promise;
  };
  const reads = Array.from({ length: LIMITS.maximum_body_transfers }, () =>
    adapter.execute({
      name: 'read_message',
      message: handles[0],
      body: 'plain',
    }),
  );
  await new Promise((resolve) => setImmediate(resolve));
  assert.deepEqual(await read(adapter, handles[0]), { kind: 'error', code: 'busy' });
  // A failed read releases its slot once Thunderbird settles it.
  pending[0].reject(new Error('Error reading message 1'));
  assert.deepEqual(await reads[0], { kind: 'error', code: 'failed' });
  for (const call of pending.slice(1)) call.resolve([]);
  const transfers = (await Promise.all(reads.slice(1))).map((result) => result.body.transfer);
  api.messages.listAttachments = async () => [];
  const fourth = await read(adapter, handles[0]);
  assert.equal(fourth.kind, 'message');
  assert.deepEqual(await read(adapter, handles[0]), { kind: 'error', code: 'busy' });
  await execute(adapter, { name: 'close_transfer', transfer: transfers[0] });
  assert.equal((await read(adapter, handles[0])).kind, 'message');
});

test('a reset discards transfers, and a read that settles after it opens none', async () => {
  const { adapter, handles, api } = await opened([message(1)]);
  const first = await read(adapter, handles[0]);
  const call = deferred();
  api.messages.listAttachments = () => call.promise;
  const late = adapter.execute({ name: 'read_message', message: handles[0], body: 'plain' });
  await new Promise((resolve) => setImmediate(resolve));
  adapter.reset();
  call.resolve([]);
  assert.equal((await late).kind, 'error');
  assert.deepEqual(await execute(adapter, { name: 'read_transfer', transfer: first.body.transfer, offset: 0 }), {
    kind: 'error',
    code: 'stale_cursor',
  });
});

test('an idle transfer expires and frees its slot', async () => {
  const clock = { now: 0 };
  const { adapter, handles } = await opened(
    [message(1, { parts: [{ contentType: 'text/plain', content: 'x'.repeat(40000) }] })],
    clock,
  );
  const kept = await read(adapter, handles[0]);
  for (let index = 1; index < LIMITS.maximum_body_transfers; index += 1) await read(adapter, handles[0]);
  assert.deepEqual(await read(adapter, handles[0]), { kind: 'error', code: 'busy' });
  clock.now = LIMITS.transfer_idle_timeout_ms - 1;
  await execute(adapter, { name: 'read_transfer', transfer: kept.body.transfer, offset: 0 });
  clock.now = LIMITS.transfer_idle_timeout_ms;
  adapter.expire();
  // Three transfers expired, and the one read at the last moment stayed.
  assert.equal((await read(adapter, handles[0])).kind, 'message');
  clock.now += LIMITS.transfer_idle_timeout_ms;
  adapter.expire();
  assert.equal(
    (await execute(adapter, { name: 'read_transfer', transfer: kept.body.transfer, offset: 0 })).code,
    'stale_cursor',
  );
});

test('a transfer pulled after its idle deadline is stale even before the sweep', async () => {
  const clock = { now: 0 };
  const { adapter, handles } = await opened(
    [message(1, { parts: [{ contentType: 'text/plain', content: 'x'.repeat(40000) }] })],
    clock,
  );
  const result = await read(adapter, handles[0]);
  clock.now = LIMITS.transfer_idle_timeout_ms;
  assert.deepEqual(await execute(adapter, { name: 'read_transfer', transfer: result.body.transfer, offset: 0 }), {
    kind: 'error',
    code: 'stale_cursor',
  });
});

test('a handle that goes stale while its header loads starts no content read', async () => {
  const { adapter, handles, api } = await opened([message(1)]);
  const get = api.messages.get;
  api.messages.get = async (id) => {
    adapter.reset();
    return get(id);
  };
  api.calls.length = 0;
  assert.deepEqual(await read(adapter, handles[0]), { kind: 'error', code: 'stale_handle' });
  assert.deepEqual(api.calls, [['get', 1]]);
});

test('a handle that goes stale while its content loads converts no HTML', async () => {
  const { adapter, handles, api } = await opened([
    message(1, { parts: [{ contentType: 'text/html', content: '<p>Only html</p>' }] }),
  ]);
  const listInlineTextParts = api.messages.listInlineTextParts;
  api.messages.listInlineTextParts = async (id) => {
    adapter.reset();
    return listInlineTextParts(id);
  };
  const converted = [];
  api.messengerUtilities.convertToPlainText = async (html) => {
    converted.push(html);
    return html;
  };
  assert.deepEqual(await read(adapter, handles[0]), { kind: 'error', code: 'stale_handle' });
  assert.deepEqual(converted, []);
});

test('a moved message reads as stale while other messages stay readable', async () => {
  const { adapter, handles, api } = await opened([message(1), message(2)]);
  await api.messages.onMoved.fire({ id: null, messages: [{ id: 1 }] }, { id: null, messages: [{ id: 3 }] });
  assert.deepEqual(await read(adapter, handles[0]), { kind: 'error', code: 'stale_handle' });
  assert.equal((await read(adapter, handles[1])).kind, 'message');
});

test('the default clock ignores wall-clock jumps and still expires idle transfers', async () => {
  const wallClock = Date.now;
  const monotonicClock = performance.now;
  let wall = 1_000_000;
  let monotonic = 0;
  Date.now = () => wall;
  performance.now = () => monotonic;
  try {
    const { adapter, handles } = await opened(
      [message(1, { parts: [{ contentType: 'text/plain', content: 'x'.repeat(100000) }] })],
      null,
    );
    const { body } = await read(adapter, handles[0]);
    wall += 10 * LIMITS.transfer_idle_timeout_ms;
    const first = await execute(adapter, { name: 'read_transfer', transfer: body.transfer, offset: 0 });
    assert.equal(first.kind, 'chunk');
    monotonic += LIMITS.transfer_idle_timeout_ms;
    const late = await execute(adapter, {
      name: 'read_transfer',
      transfer: body.transfer,
      offset: LIMITS.maximum_transfer_chunk_bytes,
    });
    assert.deepEqual(late, { kind: 'error', code: 'stale_cursor' });
  } finally {
    Date.now = wallClock;
    performance.now = monotonicClock;
  }
});
