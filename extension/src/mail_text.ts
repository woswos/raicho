import type { MailboxRole } from '../../protocol/typescript/src/contract_generated.js';
import { LIMITS } from '../../protocol/typescript/src/limits_generated.js';

// The envelope, request identifier, and MAC fit in the rest of the frame limit.
export const RESULT_BUDGET_BYTES = LIMITS.maximum_control_bytes - 4096;
const encoder = new TextEncoder();

/** The bytes a value adds to a result, counting its separator. */
export function encodedSize(value: unknown): number {
  return encoder.encode(JSON.stringify(value)).byteLength + 1;
}

const ROLES: Record<string, MailboxRole> = {
  inbox: 'inbox',
  drafts: 'drafts',
  sent: 'sent',
  trash: 'trash',
  archives: 'archive',
  junk: 'junk',
  templates: 'templates',
  outbox: 'outbox',
};

/** Mail text without control characters or unpaired surrogates, cut to a number of code points. */
export function mailText(value: unknown, maximum: number): string {
  const text = typeof value === 'string' ? value : '';
  // eslint-disable-next-line no-control-regex -- the protocol forbids these characters in mail text
  return Array.from(text.toWellFormed().replace(/[\u0000-\u001f]/gu, ' '))
    .slice(0, maximum)
    .join('');
}

// The schema's date pattern holds the four-digit years 0000 to 9999.
const EARLIEST_TIME = -62167219200000;
const LATEST_TIME = 253402300800000;

export function mailDate(value: unknown): string {
  const time = value instanceof Date ? value.getTime() : Number.NaN;
  const date = new Date(Number.isFinite(time) && time >= EARLIEST_TIME && time < LATEST_TIME ? time : 0);
  return date.toISOString().replace(/\.\d{3}Z$/u, 'Z');
}

export function mailboxRole(specialUse: string[] | undefined): MailboxRole | undefined {
  return specialUse?.map((use) => ROLES[use]).find((role) => role !== undefined);
}
