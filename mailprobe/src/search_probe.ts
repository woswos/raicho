import type { MailApi, MessageList } from './mail_api.js';
import { objectValue, stringValue } from './validation.js';

const TEXT_FIELDS = new Set(['subject', 'author', 'recipients', 'body', 'fullText']);
const MAXIMUM_FOLDERS = 20;
const MAXIMUM_MESSAGES = 2000;

export function searchQuery(value: unknown) {
  const source = objectValue(value);
  const query: Record<string, unknown> = {};
  for (const [name, item] of Object.entries(source)) {
    if (TEXT_FIELDS.has(name)) {
      query[name] = stringValue(item);
    } else if (name === 'folderId') {
      if (!Array.isArray(item) || item.length === 0 || item.length > MAXIMUM_FOLDERS) {
        throw new Error('Expected between one and twenty folders.');
      }
      query.folderId = item.map(stringValue);
    } else {
      throw new Error('Unsupported search field.');
    }
  }
  return { ...query, includeSubFolders: false, returnMessageListId: true };
}

export function abortDelay(value: unknown) {
  if (value === undefined) return undefined;
  if (typeof value !== 'number' || !Number.isSafeInteger(value) || value < 0 || value > 60000) {
    throw new Error('Expected an abort delay of at most one minute.');
  }
  return value;
}

export async function searchMessages(api: MailApi, query: Record<string, unknown>, abortAfter?: number) {
  const started = performance.now();
  const elapsed = () => Math.round(performance.now() - started);
  const listIdentifier = await api.messages.query(query);
  if (typeof listIdentifier !== 'string') throw new Error('Thunderbird did not return a message list identifier.');
  const listMilliseconds = elapsed();
  let abortMilliseconds: number | undefined;
  let abortStarted: number | undefined;
  if (abortAfter !== undefined) {
    setTimeout(() => {
      abortStarted = performance.now();
      void api.messages.abortList(listIdentifier).then(
        () => (abortMilliseconds = Math.round(performance.now() - (abortStarted ?? started))),
        () => (abortMilliseconds = -1),
      );
    }, abortAfter);
  }
  const pages: number[] = [];
  const identifiers: number[] = [];
  let firstPageMilliseconds: number | undefined;
  let next: string | undefined = listIdentifier;
  while (next) {
    const page: MessageList = await api.messages.continueList(next);
    firstPageMilliseconds ??= elapsed();
    pages.push(page.messages.length);
    identifiers.push(...page.messages.map((message) => message.id));
    if (identifiers.length > MAXIMUM_MESSAGES) {
      await api.messages.abortList(listIdentifier);
      throw new Error('Too many search results for the fixture.');
    }
    next = page.id;
  }
  const doneMilliseconds = elapsed();
  return {
    list_milliseconds: listMilliseconds,
    first_page_milliseconds: firstPageMilliseconds,
    total_milliseconds: doneMilliseconds,
    stopped_after_abort_milliseconds:
      abortStarted === undefined ? undefined : Math.round(performance.now() - abortStarted),
    abort_call_milliseconds: abortMilliseconds,
    pages,
    total: identifiers.length,
    duplicates: identifiers.length - new Set(identifiers).size,
    identifiers: identifiers.slice(0, 200),
  };
}
