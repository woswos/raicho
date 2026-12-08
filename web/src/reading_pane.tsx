import { Fragment } from 'preact';
import { useEffect, useRef } from 'preact/hooks';
import type { MessageDocument } from './api_generated.js';
import type { Load } from './mail_parts.js';
import { describeReading } from './reading.js';
import { longDate } from './summaries.js';

// The layout stylesheet replaces the message list with the reading pane at this width.
const NARROW_LAYOUT = '(max-width: 760px)';

export function narrowLayout(): boolean {
  return window.matchMedia(NARROW_LAYOUT).matches;
}

interface ReadingPaneProps {
  load: Load<MessageDocument>;
  stale: boolean;
  onBack: () => void;
  onRetry: () => void;
}

export function ReadingPane({ load, stale, onBack, onRetry }: ReadingPaneProps) {
  const view = describeReading(load, stale);
  const pane = useRef<HTMLElement>(null);
  // The focused summary disappears when the pane replaces the list, on opening or on narrowing, so focus follows the message.
  useEffect(() => {
    const narrow = window.matchMedia(NARROW_LAYOUT);
    if (narrow.matches) pane.current?.focus();
    const follow = (change: MediaQueryListEvent) => {
      if (change.matches) pane.current?.focus();
    };
    narrow.addEventListener('change', follow);
    return () => narrow.removeEventListener('change', follow);
  }, []);
  return (
    <article ref={pane} tabIndex={-1} class="reading" aria-label="Message" data-stale={stale ? 'true' : 'false'}>
      <button type="button" class="secondary back" onClick={onBack}>
        Back to messages
      </button>
      {view.state === 'loading' && <p class="muted">Loading message…</p>}
      {view.state === 'failed' && (
        <div class="notice" role="alert">
          <p>{view.failure}</p>
          {view.retry && (
            <button
              type="button"
              class="secondary"
              onClick={() => {
                // The button disappears while the read loads, so focus stays in the pane.
                pane.current?.focus();
                onRetry();
              }}
            >
              Try again
            </button>
          )}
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
        </>
      )}
    </article>
  );
}
