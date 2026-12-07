import assert from 'node:assert/strict';
import { test } from 'node:test';
import { DRAIN_POLLS, connectorFixture, drainPoll, drained, generation, ping, until } from './connector_fixture.mjs';

const request = (requestId, operation) => ({
  type: 'request',
  protocol_version: 3,
  generation,
  request_id: requestId,
  operation,
});

async function connected() {
  const fixture = connectorFixture();
  const socket = fixture.sockets[0];
  await socket.handshake();
  // Each sent frame stays buffered until the test drains the socket.
  const send = socket.send.bind(socket);
  socket.send = (message) => {
    socket.bufferedAmount += message.length;
    send(message);
  };
  return { fixture, socket };
}

async function opened(socket, index) {
  await until(() => socket.sent.length > index, `frame ${String(index)} was never sent`);
  return socket.server.open(JSON.stringify(socket.sent[index]), 'client_control', generation);
}

const chunk = { kind: 'chunk', offset: 0, data: 'A'.repeat(43688), last: false };

test('two chunk replies and a pong wait in order for the socket to drain', async () => {
  const { fixture, socket } = await connected();
  const transfer = { name: 'read_transfer', transfer: 'T'.repeat(22), offset: 0 };
  await socket.receiveSealed(request(1, transfer));
  await socket.receiveSealed(request(2, transfer));
  fixture.requests[0].resolve(chunk);
  fixture.requests[1].resolve(chunk);
  assert.equal((await opened(socket, 1)).request_id, 1);
  assert.equal((await opened(socket, 2)).request_id, 2);
  await socket.receiveSealed(ping);
  await drainPoll(fixture);
  assert.equal(socket.sent.length, 3);
  socket.bufferedAmount = 0;
  await drainPoll(fixture);
  assert.equal((await opened(socket, 3)).type, 'pong');
  assert.equal(socket.readyState, 1);
  fixture.stop();
});

test('a socket that stays congested past the write bound reconnects', async () => {
  const { fixture, socket } = await connected();
  socket.bufferedAmount = 65537;
  await socket.receiveSealed(ping);
  for (let poll = 0; poll < DRAIN_POLLS; poll += 1) {
    assert.equal(socket.readyState, 1);
    await drainPoll(fixture);
  }
  await until(() => socket.readyState === 3, 'the congested socket stayed open');
  assert.equal(socket.sent.length, 1);
  fixture.stop();
});

test('a message reply that is cancelled or fails to send closes its body transfer', async () => {
  const { fixture, socket } = await connected();
  const read = { name: 'read_message', message: 'M'.repeat(22), body: 'plain' };
  const message = (transfer) => ({
    kind: 'message',
    subject: '',
    author: '',
    to: [],
    cc: [],
    recipients_truncated: false,
    date: '2026-12-01T09:30:00Z',
    body: { transfer, size: 5 },
    html: 'none',
    attachments: [],
    attachments_truncated: false,
    notices: [],
  });
  await socket.receiveSealed(request(4, read));
  await socket.receiveSealed({ type: 'cancel', protocol_version: 3, generation, request_id: 4 });
  fixture.requests[0].resolve(message('B'.repeat(22)));
  await until(() => fixture.requests.length > 1, 'the cancelled transfer was never closed');
  assert.deepEqual(fixture.requests[1].operation, { name: 'close_transfer', transfer: 'B'.repeat(22) });
  await socket.receiveSealed(request(5, read));
  socket.bufferedAmount = 65537;
  fixture.requests[2].resolve(message('C'.repeat(22)));
  for (let poll = 0; poll < DRAIN_POLLS; poll += 1) await drainPoll(fixture);
  await until(() => fixture.requests.length > 3, 'the unsent transfer was never closed');
  assert.deepEqual(fixture.requests[3].operation, { name: 'close_transfer', transfer: 'C'.repeat(22) });
  fixture.stop();
});

test('a drain poll that runs late stops at the write bound', async () => {
  const clock = { now: 0 };
  const pending = [];
  const schedule = (callback) => pending.push(callback);
  const result = drained(
    { bufferedAmount: 70000 },
    () => true,
    schedule,
    () => clock.now,
  );
  clock.now = 6000;
  pending.shift()();
  assert.equal(pending.length, 0);
  assert.equal(await result, false);
});
