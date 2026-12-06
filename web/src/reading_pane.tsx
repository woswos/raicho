import type { MessageDocument } from './api_generated.js';
import type { Load } from './mail_parts.js';
import { NOTICE_TEXT, readingFailureMessage } from './reading.js';
import { longDate } from './summaries.js';

interface ReadingPaneProps {
  load: Load<MessageDocument>;
  // A message stays visible while Thunderbird is disconnected, marked as possibly out of date.
  stale: boolean;
  onBack: () => void;
  onRetry: () => void;
}

const BYTE_UNITS = ['bytes', 'KB', 'MB'];

function fileSize(size: number): string {
  let value = size;
  let unit = 0;
  while (value >= 1024 && unit < BYTE_UNITS.length - 1) {
    value /= 1024;
    unit += 1;
  }
  return `${unit === 0 ? String(value) : value.toFixed(1)} ${BYTE_UNITS[unit] ?? ''}`;
}

function Recipients({ label, names }: { label: string; names: string[] }) {
  if (names.length === 0) return null;
  return (
    <>
      <dt>{label}</dt>
      <dd>{names.join(', ')}</dd>
    </>
  );
}

export function ReadingPane({ load, stale, onBack, onRetry }: ReadingPaneProps) {
  const message = load.status === 'ready' ? load.value : undefined;
  return (
    <article class="reading" aria-label="Message" data-stale={stale ? 'true' : 'false'}>
      <button type="button" class="secondary back" onClick={onBack}>
        Back to messages
      </button>
      {load.status === 'loading' && <p class="muted">Loading message…</p>}
      {load.status === 'failed' && (
        <div class="notice" role="alert">
          <p>{readingFailureMessage(load.failure)}</p>
          <button type="button" class="secondary" onClick={onRetry}>
            Try again
          </button>
        </div>
      )}
      {message && (
        <>
          <h2>{message.subject || '(no subject)'}</h2>
          {stale && <p class="muted">Thunderbird is not connected, so this message may be out of date.</p>}
          <dl class="headers">
            <dt>From</dt>
            <dd>{message.author || '(no address)'}</dd>
            <Recipients label="To" names={message.to} />
            <Recipients label="Cc" names={message.cc} />
            <dt>Date</dt>
            <dd>
              <time dateTime={message.date}>{longDate(message.date)}</time>
            </dd>
          </dl>
          {message.recipients_truncated && <p class="muted">Some recipients are not shown.</p>}
          {message.notices.map((notice) => (
            <p key={notice} class="reading-notice" role="note">
              {NOTICE_TEXT[notice]}
            </p>
          ))}
          {message.text === undefined ? (
            message.notices.length === 0 && <p class="muted">This message has no text.</p>
          ) : (
            <div class="body">{message.text}</div>
          )}
          {message.attachments.length > 0 && (
            <ul class="attachments" aria-label="Attachments">
              {message.attachments.map((attachment) => (
                <li key={attachment.id}>
                  <span class="attachment-name">{attachment.name || '(unnamed attachment)'}</span>
                  <span class="muted">{fileSize(attachment.size)}</span>
                </li>
              ))}
            </ul>
          )}
          {message.attachments_truncated && <p class="muted">Some attachments are not shown.</p>}
        </>
      )}
    </article>
  );
}
