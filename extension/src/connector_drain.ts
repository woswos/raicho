import { LIMITS } from '../../protocol/typescript/src/limits_generated.js';

export const DRAIN_POLL_MS = 100;
// The server bounds its own writes to five seconds, and the connector waits no longer.
export const WRITE_BOUND_MS = 5000;

/**
 * Resolves true once the socket buffers no more than one frame, or false when the
 * connection ends or the buffer stays above that for the write bound.
 */
export function drained(
  socket: Pick<WebSocket, 'bufferedAmount'>,
  active: () => boolean,
  schedule: (callback: () => void, delay: number) => number,
): Promise<boolean> {
  return new Promise((resolve) => {
    let waited = 0;
    const check = () => {
      if (!active()) resolve(false);
      else if (socket.bufferedAmount <= LIMITS.maximum_control_bytes) resolve(true);
      else if (waited >= WRITE_BOUND_MS) resolve(false);
      else {
        waited += DRAIN_POLL_MS;
        schedule(check, DRAIN_POLL_MS);
      }
    };
    check();
  });
}
