import assert from 'node:assert/strict';
import { resolve } from 'node:path';
import process from 'node:process';
import { test } from 'node:test';
import { pathToFileURL } from 'node:url';

const outputDirectory = process.env.RAICHO_WEB_BUILD_DIR ?? 'web/dist';
const { describeApplication } = await import(pathToFileURL(resolve(outputDirectory, 'application_view.js')).href);

const status = (commit, database) => ({
  status: database,
  database: { status: database, engine: 'sqlite', version: '3.50.4' },
  backend: { status: 'connected', kind: 'thunderbird', last_error: null },
  version: '0.1.0',
  commit,
});

test('the version shows the build commit only when it is known', () => {
  assert.equal(describeApplication(status('abc1234', 'ready')).version, 'Raicho 0.1.0 (abc1234)');
  assert.equal(describeApplication(status('unknown', 'ready')).version, 'Raicho 0.1.0');
});

test('the database shows its engine version or that it is unavailable', () => {
  assert.equal(describeApplication(status('unknown', 'ready')).database, 'SQLite 3.50.4');
  assert.equal(describeApplication(status('unknown', 'unavailable')).database, 'Database unavailable');
});
