import { Fragment } from 'preact';
import type { MessageDocument } from './api_generated.js';
import type { Load } from './mail_parts.js';
import { describeReading } from './reading.js';
import { longDate } from './summaries.js';

interface ReadingPaneProps {
  load: Load<MessageDocument>;
  stale: boolean;
  onBack: () => void;
  onRetry: () => void;
}

export function ReadingPane({ load, stale, onBack, onRetry }: ReadingPaneProps) {
  const view = describeReading(load, stale);
  return (
    <article class="reading" aria-label="Message" data-stale={stale ? 'true' : 'false'}>
      <button type="button" class="secondary back" onClick={onBack}>
        Back to messages
      </button>
      {view.state === 'loading' && <p class="muted">Loading message…</p>}
      {view.state === 'failed' && (
        <div class="notice" role="alert">
          <p>{view.failure}</p>
          <button type="button" class="secondary" onClick={onRetry}>
            Try again
          </button>
        </div>
      )}
      {view.state === 'ready' && (
        <>
          <h2>{view.subject}</h2>
          <dl class="headers">
            {view.headers.map(([label, value]) => (
              <Fragment key={label}>
                <dt>{label}</dt>
                <dd>{value}</dd>
              </Fragment>
            ))}
            <dt>Date</dt>
            <dd>
              <time dateTime={view.date}>{longDate(view.date)}</time>
            </dd>
          </dl>
          {view.notes.map((note) => (
            <p key={note} class="muted">
              {note}
            </p>
          ))}
          {view.notices.map((notice) => (
            <p key={notice} class="reading-notice" role="note">
              {notice}
            </p>
          ))}
          {view.text !== undefined && <div class="body">{view.text}</div>}
          {view.empty && <p class="muted">This message has no text.</p>}
          {view.attachments.length > 0 && (
            <ul class="attachments" aria-label="Attachments">
              {view.attachments.map((attachment) => (
                <li key={attachment.id}>
                  <span class="attachment-name">{attachment.name}</span>
                  <span class="muted">{attachment.size}</span>
                </li>
              ))}
            </ul>
          )}
          {view.attachmentsTruncated && <p class="muted">Some attachments are not shown.</p>}
        </>
      )}
    </article>
  );
}
