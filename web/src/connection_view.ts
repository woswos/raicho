export type ConnectionChange = 'reconnected' | 'retry' | 'none';

/** How the mail view reacts when a status check reports a connection. Undefined means no check has answered yet. */
export function connectionChange(
  previous: boolean | undefined,
  current: boolean | undefined,
  accountsFailed: boolean,
): ConnectionChange {
  if (current !== true) return 'none';
  if (previous === false) return 'reconnected';
  // Accounts can fail before the first status check reports a connection.
  if (previous === undefined && accountsFailed) return 'retry';
  return 'none';
}

export function connectionBanner(connected: boolean | undefined, reconnected: boolean): string | undefined {
  if (connected === false) {
    return 'Thunderbird is not connected. Mail shown here may be out of date, and new mail is unavailable.';
  }
  if (connected === true && reconnected) return 'Thunderbird reconnected, so the mailboxes were reloaded.';
  return undefined;
}
