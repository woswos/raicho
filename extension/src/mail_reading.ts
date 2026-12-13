import type {
  Attachment,
  BodyKind,
  MailError,
  MessageResult,
  Notice,
  Outcome,
} from '../../protocol/typescript/src/contract_generated.js';
import { LIMITS } from '../../protocol/typescript/src/limits_generated.js';
import type { InlineTextPart, MailApi, MessageAttachment, MessageHeader } from './mail_api.js';
import type { HandleRegistry, HandleTarget } from './mail_handles.js';
import { encodedSize, mailDate, mailText, RESULT_BUDGET_BYTES } from './mail_text.js';
import type { BodySlot, TransferRegistry } from './mail_transfers.js';

const HEADER_TEXT = 998;
const ATTACHMENT_TEXT = 255;
// Sizes reserve room for a handle before it is issued.
const PLACEHOLDER_HANDLE = 'A'.repeat(22);
const encoder = new TextEncoder();

interface Content {
  parts: InlineTextPart[];
  attachments: MessageAttachment[];
}

function failure(code: MailError): Outcome {
  return { kind: 'error', code };
}

function missing(error: unknown): boolean {
  return error instanceof Error && error.message.startsWith('Message not found');
}

function undecryptable(error: unknown): boolean {
  return error instanceof Error && error.message.startsWith('Error decrypting message');
}

/** UTF-8 within the body part limit, cut before the first code point that does not fit, without encoding the rest. */
function limited(text: string): { bytes: Uint8Array; truncated: boolean } {
  const buffer = new Uint8Array(Math.min(LIMITS.maximum_body_part_bytes, 3 * text.length));
  const { read, written } = encoder.encodeInto(text, buffer);
  return { bytes: buffer.subarray(0, written), truncated: read < text.length };
}

function wireSize(value: number | undefined): number {
  const size = Math.trunc(value ?? 0);
  return Number.isFinite(size) ? Math.min(Math.max(size, 0), LIMITS.maximum_wire_integer) : 0;
}

/** Reads one message's headers, attachment list, and plain body for `read_message`. */
export function createMessageReader(api: MailApi, handles: HandleRegistry, transfers: TransferRegistry) {
  async function content(id: number): Promise<Content | 'decryption_failed' | MailError> {
    // Each call streams the whole message, and the slot counts the read until both settle.
    const [parts, attachments] = await Promise.allSettled([
      api.messages.listInlineTextParts(id),
      api.messages.listAttachments(id),
    ]);
    if (attachments.status === 'rejected' && undecryptable(attachments.reason)) return 'decryption_failed';
    if (parts.status === 'rejected') return missing(parts.reason) ? 'stale_handle' : 'failed';
    if (attachments.status === 'rejected') return missing(attachments.reason) ? 'stale_handle' : 'failed';
    return { parts: parts.value, attachments: attachments.value };
  }

  async function plainText(parts: InlineTextPart[]): Promise<string | undefined> {
    const plain = parts.find((part) => part.contentType === 'text/plain');
    if (plain) return plain.content;
    const html = parts.find((part) => part.contentType === 'text/html');
    return html ? api.messengerUtilities.convertToPlainText(html.content) : undefined;
  }

  function htmlState(parts: InlineTextPart[]): MessageResult['html'] {
    const html = parts.find((part) => part.contentType === 'text/html');
    if (!html) return 'none';
    return limited(html.content).truncated ? 'oversized' : 'available';
  }

  // The HTML kind transfers the markup itself, and an oversized part has no body, so the view falls back to plain text.
  function htmlText(parts: InlineTextPart[], state: MessageResult['html']): string | undefined {
    return state === 'available' ? parts.find((part) => part.contentType === 'text/html')?.content : undefined;
  }

  // Recipients, then attachments, fill the reply until the next one would pass the budget.
  function fill(result: MessageResult, header: MessageHeader, target: HandleTarget, attachments: MessageAttachment[]) {
    let used = encodedSize(result);
    const fits = (value: unknown) => {
      const added = encodedSize(value);
      if (used + added > RESULT_BUDGET_BYTES) return false;
      used += added;
      return true;
    };
    const recipients: [string[], string[] | undefined][] = [
      [result.to, header.recipients],
      [result.cc, header.ccList],
    ];
    for (const [destination, source] of recipients) {
      for (const recipient of source ?? []) {
        const text = mailText(recipient, HEADER_TEXT);
        if (result.recipients_truncated || !fits(text)) {
          result.recipients_truncated = true;
          break;
        }
        destination.push(text);
      }
    }
    for (const attachment of attachments) {
      const entry: Attachment = {
        id: PLACEHOLDER_HANDLE,
        name: mailText(attachment.name, ATTACHMENT_TEXT),
        content_type: mailText(attachment.contentType, ATTACHMENT_TEXT),
        size: wireSize(attachment.size),
      };
      if (!fits(entry)) {
        result.attachments_truncated = true;
        break;
      }
      entry.id = handles.issue({
        kind: 'attachment',
        key: `${String(target.key)}/${attachment.partName}`,
        ...(target.folder === undefined ? {} : { folder: target.folder }),
        message: Number(target.key),
      });
      result.attachments.push(entry);
    }
  }

  async function read(handle: string, kind: BodyKind, target: HandleTarget, slot: BodySlot): Promise<Outcome> {
    const id = Number(target.key);
    const current = () => slot.live() && handles.resolve(handle, 'message') !== undefined;
    let header: MessageHeader;
    try {
      header = await api.messages.get(id);
    } catch (error) {
      return failure(missing(error) || !current() ? 'stale_handle' : 'failed');
    }
    if (!current()) return failure('stale_handle');
    const notices: Notice[] = [];
    let found: Content = { parts: [], attachments: [] };
    if (header.headersOnly === true) notices.push('partial');
    else if (wireSize(header.size) > LIMITS.maximum_raw_message_bytes) notices.push('too_large');
    else {
      const outcome = await content(id);
      if (!current()) return failure('stale_handle');
      if (outcome === 'decryption_failed') notices.push(outcome);
      else if (typeof outcome === 'string') return failure(outcome);
      else found = outcome;
    }
    const html = htmlState(found.parts);
    const text = kind === 'html' ? htmlText(found.parts, html) : await plainText(found.parts);
    // A move, deletion, or reset during the read makes its result describe a stale handle.
    if (!current()) return failure('stale_handle');
    const result: MessageResult = {
      kind: 'message',
      subject: mailText(header.subject, HEADER_TEXT),
      author: mailText(header.author, HEADER_TEXT),
      to: [],
      cc: [],
      recipients_truncated: false,
      date: mailDate(header.date),
      html,
      attachments: [],
      attachments_truncated: false,
      notices,
    };
    if (text !== undefined) {
      const body = limited(text);
      if (body.truncated) notices.push('body_truncated');
      result.body = { transfer: slot.open(body.bytes), size: body.bytes.byteLength };
    }
    fill(result, header, target, found.attachments);
    return result;
  }

  return async function readMessage(handle: string, kind: BodyKind): Promise<Outcome> {
    const target = handles.resolve(handle, 'message');
    if (!target) return failure('stale_handle');
    const slot = transfers.reserve();
    if (!slot) return failure('busy');
    try {
      return await read(handle, kind, target, slot);
    } finally {
      slot.settle();
    }
  };
}
