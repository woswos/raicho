import type { MessageDocument, Notice } from './api_generated.js';
import { apiPath, apiRequest, type Failure, type Outcome } from './api.js';
import { failureMessage, failureState } from './failures.js';
import type { Load } from './mail_parts.js';

// A full read budget usually frees within a second, when an earlier read settles.
const BUSY_RETRY_DELAY_MS = 1000;

type Request = (path: string, signal?: AbortSignal) => Promise<Outcome<MessageDocument | null>>;

const defaultRequest: Request = (path, signal) => apiRequest<MessageDocument>(path, signal ? { signal } : {});
const defaultWait = (milliseconds: number) =>
  new Promise<void>((resolve) => {
    window.setTimeout(resolve, milliseconds);
  });

/** Reads one message, retrying once when Thunderbird's read budget is full, until `signal` aborts. */
export async function readMessage(
  message: string,
  signal?: AbortSignal,
  request: Request = defaultRequest,
  wait: (milliseconds: number) => Promise<void> = defaultWait,
): Promise<Outcome<MessageDocument>> {
  const path = apiPath('/api/mail/messages', message);
  let result = await request(path, signal);
  if (!result.ok && result.failure.kind === 'api' && result.failure.code === 'backend_busy') {
    await wait(BUSY_RETRY_DELAY_MS);
    // An abandoned read must not take another of Thunderbird's read slots.
    if (signal?.aborted) return result;
    result = await request(path, signal);
  }
  if (!result.ok) return result;
  return result.document ? { ok: true, document: result.document } : { ok: false, failure: { kind: 'invalid' } };
}

export const NOTICE_TEXT: Record<Notice, string> = {
  partial: 'Thunderbird downloaded only the headers of this message.',
  decryption_failed: 'Thunderbird could not decrypt this message.',
  too_large: 'This message is larger than Raicho reads, so only its headers are shown.',
  body_truncated: 'This message is long, so Raicho shows only its beginning.',
};

export function readingFailureMessage(failure: Failure): string {
  return failureState(failure) === 'stale'
    ? 'This message is out of date. It may have moved, or Thunderbird reconnected. Choose its mailbox again to reload the list, then open it.'
    : failureMessage(failure);
}

export type ReadingView =
  | { state: 'loading' }
  | { state: 'failed'; failure: string; retry: boolean }
  | {
      state: 'ready';
      subject: string;
      headers: [string, string][];
      date: string;
      notes: string[];
      notices: string[];
      text: string | undefined;
      // True when the message has no text and no notice explains why.
      empty: boolean;
    };

/** What the reading pane shows for a read, which stays visible while Thunderbird is disconnected. */
export function describeReading(load: Load<MessageDocument>, stale: boolean): ReadingView {
  if (load.status === 'loading') return { state: 'loading' };
  if (load.status === 'failed') {
    // A stale handle never reads the message again, and the loaded list still holds it, so only a reloaded list helps.
    return {
      state: 'failed',
      failure: readingFailureMessage(load.failure),
      retry: failureState(load.failure) !== 'stale',
    };
  }
  const message = load.value;
  const body = message.text === '' ? undefined : message.text;
  const headers: [string, string][] = [['From', message.author || '(no address)']];
  if (message.to.length > 0) headers.push(['To', message.to.join(', ')]);
  if (message.cc.length > 0) headers.push(['Cc', message.cc.join(', ')]);
  const notes = [];
  if (stale) notes.push('Thunderbird is not connected, so this message may be out of date.');
  if (message.recipients_truncated) notes.push('Some recipients are not shown.');
  return {
    state: 'ready',
    subject: message.subject || '(no subject)',
    headers,
    date: message.date,
    notes,
    notices: message.notices.map((notice) => NOTICE_TEXT[notice]),
    text: body,
    empty: body === undefined && message.notices.length === 0,
  };
}

/** Calls focus when the layout is or turns narrow, and returns the function that stops listening. */
export function followNarrowLayout(layout: MediaQueryList, focus: () => void): () => void {
  if (layout.matches) focus();
  const follow = (change: MediaQueryListEvent) => {
    if (change.matches) focus();
  };
  layout.addEventListener('change', follow);
  return () => layout.removeEventListener('change', follow);
}
