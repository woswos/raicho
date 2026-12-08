import type { Account, Mailbox, MailboxesDocument, MessageSummary } from './api_generated.js';
import type { Failure } from './api.js';
import { failureMessage } from './failures.js';
import { mailboxTree } from './mailbox_tree.js';
import { longDate, shortDate } from './summaries.js';

export type Load<Value> =
  { status: 'loading' } | { status: 'ready'; value: Value } | { status: 'failed'; failure: Failure };

export function Notice({ failure, action, onAction }: { failure: Failure; action?: string; onAction?: () => void }) {
  return (
    <div class="notice" role="alert">
      <p>{failureMessage(failure)}</p>
      {action && onAction && (
        <button type="button" class="secondary" onClick={onAction}>
          {action}
        </button>
      )}
    </div>
  );
}

interface MailboxListProps {
  account: Account;
  mailboxes: Load<MailboxesDocument> | undefined;
  selected: string | undefined;
  onSelect: (mailbox: Mailbox) => void;
  onReload: () => void;
}

export function MailboxList({ account, mailboxes, selected, onSelect, onReload }: MailboxListProps) {
  return (
    <section class="account" aria-label={account.name}>
      <h2>{account.name}</h2>
      {account.identities.length > 0 && (
        <p class="muted identity">{account.identities.map((identity) => identity.email).join(', ')}</p>
      )}
      {(!mailboxes || mailboxes.status === 'loading') && <p class="muted">Loading mailboxes…</p>}
      {mailboxes?.status === 'failed' && (
        <Notice failure={mailboxes.failure} action="Reload mailboxes" onAction={onReload} />
      )}
      {mailboxes?.status === 'ready' && mailboxes.value.mailboxes.length === 0 && !mailboxes.value.truncated && (
        <p class="muted">Thunderbird lists no folders for this account.</p>
      )}
      {mailboxes?.status === 'ready' && mailboxes.value.mailboxes.length > 0 && (
        <ul class="mailboxes">
          {mailboxTree(mailboxes.value.mailboxes).map(({ mailbox, depth }) => (
            <li key={mailbox.id} style={{ paddingInlineStart: `${String(depth * 14)}px` }}>
              <button
                type="button"
                aria-current={mailbox.id === selected ? 'true' : undefined}
                onClick={() => onSelect(mailbox)}
              >
                {mailbox.name}
              </button>
            </li>
          ))}
        </ul>
      )}
      {mailboxes?.status === 'ready' && mailboxes.value.truncated && (
        <p class="muted">Thunderbird has more folders than Raicho lists.</p>
      )}
    </section>
  );
}

const SENDING_ROLES = new Set(['sent', 'drafts', 'outbox', 'templates']);

interface SummaryRowProps {
  summary: MessageSummary;
  mailbox: Mailbox;
  now: Date;
  selected: boolean;
  onOpen: () => void;
}

export function SummaryRow({ summary, mailbox, now, selected, onOpen }: SummaryRowProps) {
  const correspondent = SENDING_ROLES.has(mailbox.role ?? '') ? summary.recipients : summary.author;
  return (
    <li class="summary" data-read={summary.read ? 'true' : 'false'}>
      <button type="button" class="summary-open" aria-current={selected ? 'true' : undefined} onClick={onOpen}>
        <span class="correspondent">{correspondent || '(no address)'}</span>
        <span class="subject">{summary.subject || '(no subject)'}</span>
        <time dateTime={summary.date} title={longDate(summary.date)}>
          {shortDate(summary.date, now)}
        </time>
        {summary.flagged && (
          <span class="flag" aria-label="Flagged" title="Flagged">
            ★
          </span>
        )}
        {!summary.read && <span class="visually-hidden">Unread</span>}
      </button>
    </li>
  );
}
