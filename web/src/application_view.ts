import type { ApplicationStatus } from './status.js';

export function describeApplication(status: ApplicationStatus) {
  return {
    version: status.commit === 'unknown' ? `Raicho ${status.version}` : `Raicho ${status.version} (${status.commit})`,
    database: status.database.status === 'ready' ? `SQLite ${status.database.version}` : 'Database unavailable',
  };
}
