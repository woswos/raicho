import assert from 'node:assert/strict';
import { resolve } from 'node:path';
import process from 'node:process';
import { test } from 'node:test';
import { setTimeout as delay } from 'node:timers/promises';
import { pathToFileURL } from 'node:url';

const built = (name) => pathToFileURL(resolve(process.env.RAICHO_EXTENSION_BUILD_DIR, `mailprobe/src/${name}`)).href;
const { dispatchCommand } = await import(built('dispatcher.js'));
const { abortDelay, searchQuery } = await import(built('search_probe.js'));

const command = (action, parameters) => ({ id: 'reading', action, arguments: parameters });

test('search queries always list explicit folders without subfolders and return a list identifier', () => {
  assert.deepEqual(searchQuery({ subject: 'Fixture', folderId: ['account1://INBOX'] }), {
    subject: 'Fixture',
    folderId: ['account1://INBOX'],
    includeSubFolders: false,
    returnMessageListId: true,
  });
  assert.throws(() => searchQuery({ junk: true }));
  assert.throws(() => abortDelay(60001));
  assert.equal(abortDelay(60000), 60000);
  assert.throws(() => searchQuery({ folderId: [] }));
  assert.throws(() => searchQuery({ folderId: ['account1://INBOX'] }), /search term/);
  assert.throws(() => searchQuery({ subject: '', folderId: ['account1://INBOX'] }), /search term/);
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
      continueList: () => new Promise((resolveContinue) => (release = resolveContinue)),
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
  assert.equal(typeof result.abort_call.milliseconds, 'number');
  assert.equal(result.aborted, true);
});

test('search clears the abort timer when the list ends first', async () => {
  const aborted = [];
  const api = {
    messages: {
      query: () => Promise.resolve('quick'),
      continueList: () => Promise.resolve({ messages: [{ id: 1 }] }),
      abortList: (identifier) => (aborted.push(identifier), Promise.resolve()),
    },
  };
  const result = await dispatchCommand(
    api,
    command('search', { query: { subject: 'x' }, abort_after_milliseconds: 20 }),
  );
  await delay(40);
  assert.deepEqual(aborted, []);
  assert.equal(result.aborted, false);
});

test('search aborts a list that fails midway and keeps the original error', async () => {
  const aborted = [];
  const api = {
    messages: {
      query: () => Promise.resolve('broken'),
      continueList: () => Promise.reject(new Error('Error reading folder')),
      abortList: (identifier) => (aborted.push(identifier), Promise.reject(new Error('abort failed'))),
    },
  };
  await assert.rejects(dispatchCommand(api, command('search', { query: { subject: 'x' } })), /Error reading folder/);
  assert.deepEqual(aborted, ['broken']);
});
