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
  now: () => number,
): Promise<boolean> {
  return new Promise((resolve) => {
    // A late timer must not stretch the bound, so it counts elapsed time, not polls.
    const deadline = now() + WRITE_BOUND_MS;
    const check = () => {
      if (!active()) resolve(false);
      else if (socket.bufferedAmount <= LIMITS.maximum_control_bytes) resolve(true);
      else if (now() >= deadline) resolve(false);
      else schedule(check, DRAIN_POLL_MS);
    };
    check();
  });
}
