import type { MailApi } from './mail_api.js';

const MAXIMUM_MARKERS = 8;

async function sha256(bytes: ArrayBuffer | Uint8Array<ArrayBuffer>) {
  const digest = await crypto.subtle.digest('SHA-256', bytes);
  return Array.from(new Uint8Array(digest), (value) => value.toString(16).padStart(2, '0')).join('');
}

type Timed<Result> =
  { ok: true; result: Result; milliseconds: number } | { ok: false; error: string; milliseconds: number };

async function timed<Result>(operation: () => Promise<Result>): Promise<Timed<Result>> {
  const started = performance.now();
  try {
    return { ok: true, result: await operation(), milliseconds: Math.round(performance.now() - started) };
  } catch (error) {
    return {
      ok: false,
      error: error instanceof Error ? error.message.slice(0, 256) : 'Thunderbird call failed.',
      milliseconds: Math.round(performance.now() - started),
    };
  }
}

export function markerList(value: unknown): string[] {
  if (value === undefined) return [];
  if (!Array.isArray(value) || value.length > MAXIMUM_MARKERS) throw new Error('Expected at most eight markers.');
  return value.map((marker) => {
    if (typeof marker !== 'string' || marker.length === 0 || marker.length > 200) {
      throw new Error('Expected a bounded marker.');
    }
    return marker;
  });
}

export async function readSequence(api: MailApi, identifier: number, markers: string[]) {
  const header = await timed(() => api.messages.get(identifier));
  const inline = await timed(() => api.messages.listInlineTextParts(identifier));
  const attachments = await timed(() => api.messages.listAttachments(identifier));
  const inlineParts = inline.ok
    ? await Promise.all(
        inline.result.map(async (part) => ({
          contentType: part.contentType,
          length: part.content.length,
          sha256: await sha256(new TextEncoder().encode(part.content)),
          markers: markers.filter((marker) => part.content.includes(marker)),
        })),
      )
    : undefined;
  return {
    size: header.ok ? header.result.size : undefined,
    get: { milliseconds: header.milliseconds, error: header.ok ? undefined : header.error },
    inline: { milliseconds: inline.milliseconds, error: inline.ok ? undefined : inline.error, parts: inlineParts },
    attachments: {
      milliseconds: attachments.milliseconds,
      error: attachments.ok ? undefined : attachments.error,
      parts: attachments.ok
        ? attachments.result.map((part) => ({
            name: part.name,
            contentType: part.contentType,
            partName: part.partName,
            size: part.size,
            contentId: part.contentId,
            type: part.type,
          }))
        : undefined,
    },
  };
}

export async function readAttachment(api: MailApi, identifier: number, partName: string) {
  const file = await timed(() => api.messages.getAttachmentFile(identifier, partName));
  if (!file.ok) return { milliseconds: file.milliseconds, error: file.error };
  const bytes = await file.result.arrayBuffer();
  return {
    milliseconds: file.milliseconds,
    name: file.result.name,
    type: file.result.type,
    size: bytes.byteLength,
    sha256: await sha256(bytes),
  };
}

export async function messageState(api: MailApi, identifier: number) {
  const header = await timed(() => api.messages.get(identifier));
  const inline = await timed(() => api.messages.listInlineTextParts(identifier));
  return {
    get: header.ok ? { found: true } : { error: header.error },
    inline: inline.ok ? { parts: inline.result.length } : { error: inline.error },
  };
}
