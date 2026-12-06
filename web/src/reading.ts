import type { MessageDocument, Notice } from './api_generated.js';
import { apiPath, apiRequest, type Failure, type Outcome } from './api.js';
import { failureMessage, failureState } from './failures.js';
import type { Load } from './mail_parts.js';

// A full read budget usually frees within a second, when an earlier read settles.
const BUSY_RETRY_DELAY_MS = 1000;

type Request = (path: string) => Promise<Outcome<MessageDocument | null>>;

const defaultRequest: Request = (path) => apiRequest<MessageDocument>(path);
const defaultWait = (milliseconds: number) =>
  new Promise<void>((resolve) => {
    window.setTimeout(resolve, milliseconds);
  });

/** Reads one message, retrying once when Thunderbird's read budget is full. */
export async function readMessage(
  message: string,
  request: Request = defaultRequest,
  wait: (milliseconds: number) => Promise<void> = defaultWait,
): Promise<Outcome<MessageDocument>> {
  const path = apiPath('/api/mail/messages', message);
  let result = await request(path);
  if (!result.ok && result.failure.kind === 'api' && result.failure.code === 'backend_busy') {
    await wait(BUSY_RETRY_DELAY_MS);
    result = await request(path);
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
    ? 'This message moved or was deleted in Thunderbird.'
    : failureMessage(failure);
}

export type ReadingView =
  | { state: 'loading' }
  | { state: 'failed'; failure: string }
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
      attachments: { id: string; name: string; size: string }[];
      attachmentsTruncated: boolean;
    };

const BYTE_UNITS = ['bytes', 'KB', 'MB'];

function fileSize(size: number): string {
  let value = size;
  let unit = 0;
  while (value >= 1024 && unit < BYTE_UNITS.length - 1) {
    value /= 1024;
    unit += 1;
  }
  return `${unit === 0 ? String(value) : value.toFixed(1)} ${BYTE_UNITS[unit] ?? ''}`;
}

/** What the reading pane shows for a read, which stays visible while Thunderbird is disconnected. */
export function describeReading(load: Load<MessageDocument>, stale: boolean): ReadingView {
  if (load.status === 'loading') return { state: 'loading' };
  if (load.status === 'failed') return { state: 'failed', failure: readingFailureMessage(load.failure) };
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
    attachments: message.attachments.map((attachment) => ({
      id: attachment.id,
      name: attachment.name || '(unnamed attachment)',
      size: fileSize(attachment.size),
    })),
    attachmentsTruncated: message.attachments_truncated,
  };
}
