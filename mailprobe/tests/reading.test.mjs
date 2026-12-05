import assert from 'node:assert/strict';
import { Buffer, File } from 'node:buffer';
import { createHash } from 'node:crypto';
import { resolve } from 'node:path';
import process from 'node:process';
import { test } from 'node:test';
import { pathToFileURL } from 'node:url';

const built = (name) => pathToFileURL(resolve(process.env.RAICHO_EXTENSION_BUILD_DIR, `mailprobe/src/${name}`)).href;
const { dispatchCommand } = await import(built('dispatcher.js'));
const { EventRecorder } = await import(built('event_recorder.js'));
const { searchQuery } = await import(built('search_probe.js'));
const { parseCommand } = await import(built('validation.js'));

const digest = (bytes) => createHash('sha256').update(bytes).digest('hex');
const command = (action, parameters) => ({ id: 'reading', action, arguments: parameters });

test('read sequence times each call and reports parts without their content', async () => {
  const calls = [];
  const api = {
    messages: {
      get: (identifier) => (calls.push(['get', identifier]), Promise.resolve({ id: identifier, size: 2048 })),
      listInlineTextParts: (identifier) => (
        calls.push(['inline', identifier]),
        Promise.resolve([{ contentType: 'text/plain', content: 'Grüße from fixture' }])
      ),
      listAttachments: () => Promise.reject(new Error('Error reading message 7')),
    },
  };
  const result = await dispatchCommand(api, command('read_sequence', { message_id: 7, markers: ['Grüße', 'absent'] }));
  assert.deepEqual(calls, [
    ['get', 7],
    ['inline', 7],
  ]);
  assert.equal(result.size, 2048);
  assert.deepEqual(result.inline.parts, [
    {
      contentType: 'text/plain',
      length: 18,
      sha256: digest(Buffer.from('Grüße from fixture')),
      markers: ['Grüße'],
    },
  ]);
  assert.equal(result.attachments.error, 'Error reading message 7');
  assert.equal(result.attachments.parts, undefined);
  assert.equal(JSON.stringify(result).includes('from fixture'), false);
});

test('read sequence rejects unbounded markers', async () => {
  await assert.rejects(
    dispatchCommand({ messages: {} }, command('read_sequence', { message_id: 1, markers: Array(9).fill('x') })),
  );
});

test('attachment reads report the size and digest of the returned bytes', async () => {
  const bytes = Buffer.from([0, 1, 2, 255]);
  const api = {
    messages: {
      getAttachmentFile: () => Promise.resolve(new File([bytes], 'data.bin', { type: 'application/octet-stream' })),
    },
  };
  const result = await dispatchCommand(api, command('read_attachment', { message_id: 3, part_name: '1.2' }));
  assert.deepEqual(
    { name: result.name, size: result.size, sha256: result.sha256 },
    { name: 'data.bin', size: 4, sha256: digest(bytes) },
  );
});

test('search queries always list explicit folders without subfolders and return a list identifier', () => {
  assert.deepEqual(searchQuery({ subject: 'Fixture', folderId: ['account1://INBOX'] }), {
    subject: 'Fixture',
    folderId: ['account1://INBOX'],
    includeSubFolders: false,
    returnMessageListId: true,
  });
  assert.throws(() => searchQuery({ junk: true }));
  assert.throws(() => searchQuery({ folderId: [] }));
});

test('search follows every page and counts duplicate messages', async () => {
  const pages = {
    first: { id: 'second', messages: [{ id: 1 }, { id: 2 }] },
    second: { messages: [{ id: 2 }] },
  };
  const api = {
    messages: {
      query: () => Promise.resolve('first'),
      continueList: (identifier) => Promise.resolve(pages[identifier]),
      abortList: () => Promise.resolve(),
    },
  };
  const result = await dispatchCommand(api, command('search', { query: { author: 'sender@raicho.test' } }));
  assert.deepEqual(result.pages, [2, 1]);
  assert.equal(result.total, 3);
  assert.equal(result.duplicates, 1);
  assert.equal(result.stopped_after_abort_milliseconds, undefined);
});

test('search aborts after the requested delay and measures how long the list takes to stop', async () => {
  let release;
  const aborted = [];
  const api = {
    messages: {
      query: () => Promise.resolve('scan'),
      continueList: () => new Promise((resolve) => (release = resolve)),
      abortList: (identifier) => {
        aborted.push(identifier);
        release({ messages: [] });
        return Promise.resolve();
      },
    },
  };
  const result = await dispatchCommand(
    api,
    command('search', { query: { body: 'needle', folderId: ['account1://Bulk'] }, abort_after_milliseconds: 5 }),
  );
  assert.deepEqual(aborted, ['scan']);
  assert.equal(result.total, 0);
  assert.equal(typeof result.stopped_after_abort_milliseconds, 'number');
});

test('load runs every read at once and keeps going after a failure', async () => {
  const api = {
    messages: {
      get: () => Promise.resolve({ size: 1 }),
      listInlineTextParts: () => Promise.resolve([]),
      listAttachments: () => Promise.resolve([]),
      getAttachmentFile: () => Promise.reject(new Error('Part 1.2 not found in message 4.')),
    },
  };
  const result = await dispatchCommand(
    api,
    command('read_load', { reads: [1, 2], attachments: [{ message_id: 4, part_name: '1.2' }] }),
  );
  assert.equal(result.results.length, 3);
  assert.equal(result.results[2].error, 'Part 1.2 not found in message 4.');
  await assert.rejects(dispatchCommand(api, command('read_load', { reads: [1, 2, 3, 4, 5], attachments: [] })));
});

test('event recorder keeps the latest hundred events and empties on read', async () => {
  const listeners = {};
  const api = {
    messages: {
      onDeleted: { addListener: (listener) => (listeners.deleted = listener) },
      onMoved: { addListener: (listener) => (listeners.moved = listener) },
    },
  };
  const recorder = new EventRecorder(() => 5);
  recorder.listen(api);
  for (let index = 0; index < 101; index += 1) listeners.deleted({ messages: [{ id: index }] });
  listeners.moved({ messages: [{ id: 500 }] }, { messages: [{ id: 501 }] });
  const { events } = await dispatchCommand(api, command('events', {}), recorder);
  assert.equal(events.length, 100);
  assert.deepEqual(events.at(-1), { event: 'moved', messages: [500], at: 5 });
  assert.deepEqual(recorder.take(), []);
  await assert.rejects(dispatchCommand(api, command('events', {})));
});

test('the reading actions are accepted probe commands', () => {
  for (const action of ['read_sequence', 'read_attachment', 'message_state', 'search', 'read_load', 'events']) {
    assert.equal(parseCommand({ id: 'one', action, arguments: {} }).action, action);
  }
});
