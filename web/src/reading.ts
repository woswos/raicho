import type { MessageDocument, Notice } from './api_generated.js';
import { apiPath, apiRequest, type Failure, type Outcome } from './api.js';
import { failureMessage, failureState } from './failures.js';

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
