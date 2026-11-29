import assert from 'node:assert/strict';
import { webcrypto } from 'node:crypto';
import { test } from 'node:test';
import { setTimeout } from 'node:timers/promises';
import { TextDecoder } from 'node:util';
import { connectorFixture, generation, ping, until } from './connector_fixture.mjs';

const request = (requestId, operation = { name: 'list_accounts' }) => ({
  type: 'request',
  protocol_version: 2,
  generation,
  request_id: requestId,
  operation,
});

async function connected() {
  const fixture = connectorFixture();
  const socket = fixture.sockets[0];
  await socket.handshake();
  return { fixture, socket };
}

// A frame that must not be sent has no event to await, so this waits out several WebCrypto operations.
async function settled() {
  await setTimeout(100);
}

async function opened(socket, index) {
  await until(() => socket.sent.length > index, `frame ${String(index)} was never sent`);
  return socket.server.open(JSON.stringify(socket.sent[index]), 'client_control', generation);
}

test('a request is answered with a sealed reply while heartbeat continues', async () => {
  const { fixture, socket } = await connected();
  assert.equal(fixture.resets, 1);
  await socket.receiveSealed(request(7, { name: 'list_mailboxes', account: 'A'.repeat(22) }));
  assert.deepEqual(fixture.requests[0].operation, { name: 'list_mailboxes', account: 'A'.repeat(22) });
  await socket.receiveSealed(ping);
  const pong = await opened(socket, 1);
  assert.equal(pong.type, 'pong');
  assert.equal(fixture.expiries, 1);
  fixture.requests[0].resolve({ kind: 'accounts', accounts: [] });
  const reply = await opened(socket, 2);
  assert.deepEqual(reply, {
    type: 'reply',
    protocol_version: 2,
    generation,
    request_id: 7,
    result: { kind: 'accounts', accounts: [] },
    mac: reply.mac,
  });
  fixture.stop();
});

test('replies keep frame order when Thunderbird answers out of order', async () => {
  const { fixture, socket } = await connected();
  await socket.receiveSealed(request(1));
  await socket.receiveSealed(request(2));
  fixture.requests[1].resolve({ kind: 'closed' });
  fixture.requests[0].resolve({ kind: 'error', code: 'stale_handle' });
  assert.equal((await opened(socket, 1)).request_id, 2);
  assert.equal((await opened(socket, 2)).request_id, 1);
  fixture.stop();
});

test('a cancelled request sends no reply and a new session resets the adapter', async () => {
  const { fixture, socket } = await connected();
  await socket.receiveSealed(request(3));
  await socket.receiveSealed({ type: 'cancel', protocol_version: 2, generation, request_id: 3 });
  fixture.requests[0].resolve({ kind: 'closed' });
  await settled();
  assert.equal(socket.sent.length, 1);
  socket.close();
  fixture.fireTimer(1000);
  await fixture.sockets[1].handshake();
  assert.equal(fixture.resets, 2);
  fixture.stop();
});

test('a cancelled list closes the cursor that no reply carries', async () => {
  const { fixture, socket } = await connected();
  await socket.receiveSealed(request(5, { name: 'list_messages', mailbox: 'A'.repeat(22) }));
  await socket.receiveSealed({ type: 'cancel', protocol_version: 2, generation, request_id: 5 });
  fixture.requests[0].resolve({ kind: 'messages', messages: [], cursor: 'B'.repeat(22) });
  await settled();
  assert.deepEqual(fixture.requests[1].operation, { name: 'close_list', cursor: 'B'.repeat(22) });
  assert.equal(socket.sent.length, 1);
  fixture.stop();
});

test('a cancel that reaches a queued reply drops it and closes its cursor', async () => {
  const { fixture, socket } = await connected();
  await socket.receiveSealed(request(8));
  await socket.receiveSealed(request(9, { name: 'list_messages', mailbox: 'A'.repeat(22) }));
  const sign = webcrypto.subtle.sign;
  let release;
  const held = new Promise((resolve) => {
    release = resolve;
  });
  // Reply 8 stays in sealing, so reply 9 waits behind it in the send queue.
  webcrypto.subtle.sign = async (algorithm, key, data) => {
    if (new TextDecoder().decode(data).includes('"request_id":8')) await held;
    return sign.call(webcrypto.subtle, algorithm, key, data);
  };
  try {
    fixture.requests[0].resolve({ kind: 'closed' });
    fixture.requests[1].resolve({ kind: 'messages', messages: [], cursor: 'B'.repeat(22) });
    await socket.receiveSealed({ type: 'cancel', protocol_version: 2, generation, request_id: 9 });
    release();
    assert.equal((await opened(socket, 1)).request_id, 8);
    await settled();
  } finally {
    webcrypto.subtle.sign = sign;
  }
  assert.equal(socket.sent.length, 2);
  assert.deepEqual(fixture.requests[2].operation, { name: 'close_list', cursor: 'B'.repeat(22) });
  fixture.stop();
});

test('a cancel behind a ping reaches a reply queued before the pong', async () => {
  const { fixture, socket } = await connected();
  await socket.receiveSealed(request(10));
  await socket.receiveSealed(request(11, { name: 'list_messages', mailbox: 'A'.repeat(22) }));
  const sign = webcrypto.subtle.sign;
  let release;
  const held = new Promise((resolve) => {
    release = resolve;
  });
  webcrypto.subtle.sign = async (algorithm, key, data) => {
    if (new TextDecoder().decode(data).includes('"request_id":10')) await held;
    return sign.call(webcrypto.subtle, algorithm, key, data);
  };
  try {
    fixture.requests[0].resolve({ kind: 'closed' });
    fixture.requests[1].resolve({ kind: 'messages', messages: [], cursor: 'C'.repeat(22) });
    const handled = (async () => {
      await socket.receiveSealed(ping);
      await socket.receiveSealed({ type: 'cancel', protocol_version: 2, generation, request_id: 11 });
    })();
    // Before the fix the cancel waited for the pong, which waited for the held reply.
    await Promise.race([handled, setTimeout(1000)]);
    release();
    await handled;
    assert.equal((await opened(socket, 1)).request_id, 10);
    assert.equal((await opened(socket, 2)).type, 'pong');
    await settled();
  } finally {
    webcrypto.subtle.sign = sign;
  }
  assert.equal(socket.sent.length, 3);
  assert.deepEqual(fixture.requests[2].operation, { name: 'close_list', cursor: 'C'.repeat(22) });
  fixture.stop();
});

test('stopping the transport resets the adapter', async () => {
  const { fixture } = await connected();
  fixture.stop();
  assert.equal(fixture.resets, 2);
});

test('a cancel for a finished request is not remembered', async () => {
  const { fixture, socket } = await connected();
  await socket.receiveSealed(request(6));
  fixture.requests[0].resolve({ kind: 'closed' });
  assert.equal((await opened(socket, 1)).request_id, 6);
  await socket.receiveSealed({ type: 'cancel', protocol_version: 2, generation, request_id: 6 });
  await socket.receiveSealed(request(6));
  fixture.requests[1].resolve({ kind: 'closed' });
  assert.equal((await opened(socket, 2)).request_id, 6);
  fixture.stop();
});

test('a reply for a closed connection is dropped', async () => {
  const { fixture, socket } = await connected();
  await socket.receiveSealed(request(4));
  socket.close();
  fixture.requests[0].resolve({ kind: 'closed' });
  await settled();
  assert.equal(socket.sent.length, 1);
  fixture.stop();
});
