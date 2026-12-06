import type { Outcome } from '../../protocol/typescript/src/contract_generated.js';
import { LIMITS } from '../../protocol/typescript/src/limits_generated.js';
import { randomToken } from './mail_handles.js';

interface Transfer {
  bytes: Uint8Array;
  offset: number;
  touched: number;
  release: () => void;
}

/** A body slot, held from the start of a read until its Thunderbird calls settle and its transfer closes. */
export interface BodySlot {
  // False once a reset began a new session, so a late read opens no transfer.
  live: () => boolean;
  open: (bytes: Uint8Array) => string;
  settle: () => void;
}

const BASE64_SLICE = 8192;

function base64(bytes: Uint8Array): string {
  let binary = '';
  for (let index = 0; index < bytes.byteLength; index += BASE64_SLICE) {
    binary += String.fromCharCode(...bytes.subarray(index, index + BASE64_SLICE));
  }
  return btoa(binary);
}

/** Body transfers that the server pulls chunk by chunk, within the body budget. */
export function createTransferRegistry(now: () => number) {
  const transfers = new Map<string, Transfer>();
  let used = 0;
  let session = 0;

  function close(token: string) {
    const transfer = transfers.get(token);
    if (!transfer) return;
    transfers.delete(token);
    transfer.release();
  }

  function expire() {
    for (const [token, transfer] of transfers) {
      if (now() - transfer.touched >= LIMITS.transfer_idle_timeout_ms) close(token);
    }
  }

  return {
    reserve(): BodySlot | undefined {
      if (used >= LIMITS.maximum_body_transfers) return undefined;
      used += 1;
      const started = session;
      let holders = 1;
      const release = () => {
        holders -= 1;
        if (holders === 0) used -= 1;
      };
      return {
        live: () => started === session,
        open(bytes) {
          holders += 1;
          const token = randomToken();
          transfers.set(token, { bytes, offset: 0, touched: now(), release });
          return token;
        },
        settle: release,
      };
    },
    read(token: string, offset: number): Outcome {
      expire();
      const transfer = transfers.get(token);
      if (!transfer) return { kind: 'error', code: 'stale_cursor' };
      // A lost or repeated chunk would corrupt the content, so a mismatch ends the transfer.
      if (offset !== transfer.offset) {
        close(token);
        return { kind: 'error', code: 'invalid_request' };
      }
      const end = Math.min(offset + LIMITS.maximum_transfer_chunk_bytes, transfer.bytes.byteLength);
      const data = base64(transfer.bytes.subarray(offset, end));
      transfer.offset = end;
      transfer.touched = now();
      const last = end === transfer.bytes.byteLength;
      if (last) close(token);
      return { kind: 'chunk', offset, data, last };
    },
    close,
    expire,
    clear() {
      session += 1;
      for (const token of [...transfers.keys()]) close(token);
    },
  };
}

export type TransferRegistry = ReturnType<typeof createTransferRegistry>;
