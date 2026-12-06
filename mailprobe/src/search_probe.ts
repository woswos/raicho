import type { MailApi, MessageList } from './mail_api.js';
import { boundedArray, integerValue, objectValue, stringValue } from './validation.js';

const TEXT_FIELDS = new Set(['subject', 'author', 'recipients', 'body', 'fullText']);
const MAXIMUM_FOLDERS = 20;
const MAXIMUM_MESSAGES = 2000;

export function searchQuery(value: unknown) {
  const source = objectValue(value);
  const query: Record<string, unknown> = {};
  for (const [name, item] of Object.entries(source)) {
    if (TEXT_FIELDS.has(name)) {
      query[name] = stringValue(item);
      if (query[name] === '') throw new Error('Expected a non-empty search term.');
    } else if (name === 'folderId') {
      const folders = boundedArray(item, MAXIMUM_FOLDERS);
      if (folders.length === 0) throw new Error('Expected at least one folder.');
      query.folderId = folders.map(stringValue);
    } else {
      throw new Error('Unsupported search field.');
    }
  }
  if (!Object.keys(query).some((name) => TEXT_FIELDS.has(name))) throw new Error('Expected a search term.');
  return { ...query, includeSubFolders: false, returnMessageListId: true };
}

export function abortDelay(value: unknown) {
  if (value === undefined) return undefined;
  const delay = integerValue(value);
  if (delay > 60000) throw new Error('Expected an abort delay of at most one minute.');
  return delay;
}

export async function searchMessages(api: MailApi, query: Record<string, unknown>, abortAfter?: number) {
  const started = performance.now();
  const elapsed = () => Math.round(performance.now() - started);
  const listIdentifier = await api.messages.query(query);
  if (typeof listIdentifier !== 'string') throw new Error('Thunderbird did not return a message list identifier.');
  const listMilliseconds = elapsed();
  let abortedAt: number | undefined;
  let abortOutcome: Promise<{ milliseconds: number; error?: string }> | undefined;
  const abort = () => {
    const begun = performance.now();
    abortedAt = begun;
    abortOutcome = api.messages.abortList(listIdentifier).then(
      () => ({ milliseconds: Math.round(performance.now() - begun) }),
      (error: unknown) => ({
        milliseconds: Math.round(performance.now() - begun),
        error: error instanceof Error ? error.message.slice(0, 256) : 'abortList failed.',
      }),
    );
  };
  const timer = abortAfter === undefined ? undefined : setTimeout(abort, abortAfter);
  const pages: number[] = [];
  const identifiers: number[] = [];
  let firstPageMilliseconds: number | undefined;
  let finished = false;
  try {
    let next: string | undefined = listIdentifier;
    while (next) {
      const page: MessageList = await api.messages.continueList(next);
      firstPageMilliseconds ??= elapsed();
      pages.push(page.messages.length);
      identifiers.push(...page.messages.map((message) => message.id));
      if (identifiers.length > MAXIMUM_MESSAGES) throw new Error('Too many search results for the fixture.');
      next = page.id ?? undefined;
    }
    finished = true;
  } finally {
    clearTimeout(timer);
    // A list that stopped early keeps scanning in Thunderbird until it is aborted.
    if (!finished && abortedAt === undefined) abort();
  }
  const totalMilliseconds = elapsed();
  const stoppedAfterAbort = abortedAt === undefined ? undefined : Math.round(performance.now() - abortedAt);
  return {
    list_milliseconds: listMilliseconds,
    first_page_milliseconds: firstPageMilliseconds,
    total_milliseconds: totalMilliseconds,
    aborted: abortedAt !== undefined,
    stopped_after_abort_milliseconds: stoppedAfterAbort,
    abort_call: abortOutcome ? await abortOutcome : undefined,
    pages,
    total: identifiers.length,
    duplicates: identifiers.length - new Set(identifiers).size,
    // shortcut: the probe result limit keeps the first 200 identifiers, return more when a scenario needs them.
    identifiers: identifiers.slice(0, 200),
  };
}
