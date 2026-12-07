import assert from 'node:assert/strict';

export function probeFixture() {
  const sockets = [];
  const timers = new Map();
  let timerIdentifier = 0;
  let clock = 0;
  const dependencies = {
    connect(endpoint) {
      const socket = {
        endpoint,
        readyState: 0,
        bufferedAmount: 0,
        sent: [],
        close() {
          this.readyState = 3;
          this.onclose?.({ code: 1006 });
        },
        send(message) {
          this.sent.push(JSON.parse(message));
        },
        open() {
          this.readyState = 1;
          this.onopen?.();
        },
      };
      sockets.push(socket);
      return socket;
    },
    schedule(callback, delay) {
      timers.set(++timerIdentifier, { callback, delay });
      return timerIdentifier;
    },
    cancel(identifier) {
      timers.delete(identifier);
    },
    random: () => 0,
    now: () => clock,
  };
  return {
    dependencies,
    sockets,
    timers,
    fireTimer(delay) {
      const pending = [...timers].find(([, candidate]) => candidate.delay === delay);
      assert.ok(pending, `No timer is pending for ${String(delay)} ms.`);
      const [identifier, timer] = pending;
      timers.delete(identifier);
      clock += delay;
      timer.callback();
    },
  };
}
