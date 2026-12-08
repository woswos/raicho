import { useEffect, useLayoutEffect, useRef, useState } from 'preact/hooks';

import { apiPath, apiRequest, type Failure } from './api.js';
import type {
  Account,
  AccountsDocument,
  Mailbox,
  MailboxesDocument,
  MessageDocument,
  MessagesDocument,
} from './api_generated.js';
import { connectionBanner, connectionChange } from './connection_view.js';
import { failureState } from './failures.js';
import { MailboxList, Notice, SummaryRow, type Load } from './mail_parts.js';
import { readMessage } from './reading.js';
import { ReadingPane, narrowLayout } from './reading_pane.js';
import { appendSummaries } from './summaries.js';

interface Messages {
  mailbox: Mailbox;
  load: Load<MessagesDocument>;
  more?: Load<null>;
}

interface Reading {
  message: string;
  load: Load<MessageDocument>;
}

// Connection is undefined until the first status check answers.
export function MailView({ connected, onSignedOut }: { connected: boolean | undefined; onSignedOut: () => void }) {
  const [accounts, setAccounts] = useState<Load<Account[]>>({ status: 'loading' });
  const [mailboxes, setMailboxes] = useState<Record<string, Load<MailboxesDocument>>>({});
  const [messages, setMessages] = useState<Messages | undefined>();
  const [reading, setReading] = useState<Reading | undefined>();
  const [reconnected, setReconnected] = useState(false);
  // Responses for an earlier selection must not replace the current one.
  const selection = useRef(0);
  const opened = useRef(0);
  // The open read, which a newer read, closing, or leaving the view abandons.
  const reader = useRef<AbortController | undefined>(undefined);
  // The summary that opened the pane, which gets focus back when the pane closes.
  const returnFocus = useRef<HTMLElement | null>(null);
  // Only account loads advance this, so a mailbox selection never invalidates them.
  const accountsLoad = useRef(0);
  const mounted = useRef(true);
  const wasConnected = useRef(connected);

  useLayoutEffect(
    () => () => {
      mounted.current = false;
    },
    [],
  );

  function failed(failure: Failure) {
    // A request that outlived this view must not end a session that started later.
    if (mounted.current && failureState(failure) === 'unauthenticated') onSignedOut();
    return { status: 'failed', failure } as const;
  }

  async function loadMailboxes(account: Account, generation: number): Promise<Mailbox | undefined> {
    setMailboxes((current) => ({ ...current, [account.id]: { status: 'loading' } }));
    const result = await apiRequest<MailboxesDocument>(apiPath('/api/mail/accounts', account.id, '/mailboxes'));
    const load: Load<MailboxesDocument> =
      result.ok && result.document
        ? { status: 'ready', value: result.document }
        : failed(result.ok ? { kind: 'invalid' } : result.failure);
    if (generation !== accountsLoad.current) return undefined;
    setMailboxes((current) => ({ ...current, [account.id]: load }));
    return load.status === 'ready'
      ? (load.value.mailboxes.find((mailbox) => mailbox.role === 'inbox') ?? load.value.mailboxes[0])
      : undefined;
  }

  async function open(message: string) {
    const request = ++opened.current;
    reader.current?.abort();
    const controller = new AbortController();
    reader.current = controller;
    if (!reading && document.activeElement instanceof HTMLElement) returnFocus.current = document.activeElement;
    setReading({ message, load: { status: 'loading' } });
    const result = await readMessage(message, controller.signal);
    if (request !== opened.current) return;
    setReading({
      message,
      load: result.ok ? { status: 'ready', value: result.document } : failed(result.failure),
    });
  }

  function close() {
    opened.current += 1;
    reader.current?.abort();
    reader.current = undefined;
    setReading(undefined);
  }

  useLayoutEffect(() => () => reader.current?.abort(), []);

  useEffect(() => {
    if (reading) return;
    if (returnFocus.current?.isConnected && narrowLayout()) returnFocus.current.focus();
    returnFocus.current = null;
  }, [reading]);

  async function select(mailbox: Mailbox) {
    const request = ++selection.current;
    close();
    setMessages({ mailbox, load: { status: 'loading' } });
    const result = await apiRequest<MessagesDocument>(apiPath('/api/mail/mailboxes', mailbox.id, '/messages'));
    if (request !== selection.current) return;
    setMessages({
      mailbox,
      load:
        result.ok && result.document
          ? { status: 'ready', value: result.document }
          : failed(result.ok ? { kind: 'invalid' } : result.failure),
    });
  }

  async function loadMore(current: Messages, document: MessagesDocument) {
    if (!document.cursor) return;
    const request = selection.current;
    setMessages({ ...current, more: { status: 'loading' } });
    const result = await apiRequest<MessagesDocument>(apiPath('/api/mail/cursors', document.cursor));
    if (request !== selection.current) return;
    if (!result.ok || !result.document) {
      setMessages({ ...current, more: failed(result.ok ? { kind: 'invalid' } : result.failure) });
      return;
    }
    const next: MessagesDocument = {
      messages: appendSummaries(document.messages, result.document.messages),
      ...(result.document.cursor ? { cursor: result.document.cursor } : {}),
    };
    setMessages({ mailbox: current.mailbox, load: { status: 'ready', value: next } });
  }

  async function loadAccounts() {
    const generation = ++accountsLoad.current;
    const request = ++selection.current;
    setAccounts({ status: 'loading' });
    setMailboxes({});
    setMessages(undefined);
    close();
    const result = await apiRequest<AccountsDocument>('/api/mail/accounts');
    if (generation !== accountsLoad.current) return;
    if (!result.ok || !result.document) {
      setAccounts(failed(result.ok ? { kind: 'invalid' } : result.failure));
      return;
    }
    const loaded = result.document.accounts;
    setAccounts({ status: 'ready', value: loaded });
    const first = await Promise.all(loaded.map((account) => loadMailboxes(account, generation)));
    const inbox = first.find((mailbox) => mailbox !== undefined);
    if (inbox && request === selection.current) void select(inbox);
  }

  useEffect(() => {
    void loadAccounts();
  }, []);

  // A reconnect issues new handles, so the views reload instead of reusing stale ones.
  useEffect(() => {
    const change = connectionChange(wasConnected.current, connected, accounts.status === 'failed');
    if (change === 'reconnected') setReconnected(true);
    if (change !== 'none') void loadAccounts();
    wasConnected.current = connected;
  }, [connected]);

  const banner = connectionBanner(connected, reconnected);
  const page = messages?.load.status === 'ready' ? messages.load.value : undefined;
  const pageFailure = messages?.load.status === 'failed' ? messages.load.failure : undefined;
  const stale = pageFailure !== undefined && failureState(pageFailure) === 'stale';
  return (
    <main id="main" class="mail" data-reading={reading ? 'true' : 'false'}>
      {banner && (
        <p class="banner" role="status">
          {banner}
        </p>
      )}
      <nav class="sidebar" aria-label="Accounts and mailboxes">
        {accounts.status === 'loading' && <p class="muted">Loading accounts…</p>}
        {accounts.status === 'failed' && (
          <Notice failure={accounts.failure} action="Reload accounts" onAction={() => void loadAccounts()} />
        )}
        {accounts.status === 'ready' && accounts.value.length === 0 && (
          <p class="muted">Thunderbird has no accounts. Add one in the Thunderbird desktop.</p>
        )}
        {accounts.status === 'ready' &&
          accounts.value.map((account) => (
            <MailboxList
              key={account.id}
              account={account}
              mailboxes={mailboxes[account.id]}
              selected={messages?.mailbox.id}
              onSelect={(mailbox) => {
                setReconnected(false);
                void select(mailbox);
              }}
              onReload={() => void loadAccounts()}
            />
          ))}
      </nav>
      <section class="messages" aria-live="polite" aria-label={messages ? messages.mailbox.name : 'Messages'}>
        {!messages && accounts.status === 'ready' && <p class="muted">Choose a mailbox.</p>}
        {messages && <h1>{messages.mailbox.name}</h1>}
        {messages?.load.status === 'loading' && <p class="muted">Loading messages…</p>}
        {messages && pageFailure && (
          <Notice
            failure={pageFailure}
            action={stale ? 'Reload mailboxes' : 'Try again'}
            onAction={() => void (stale ? loadAccounts() : select(messages.mailbox))}
          />
        )}
        {page && page.messages.length === 0 && <p class="muted">No messages in this mailbox.</p>}
        {messages && page && page.messages.length > 0 && (
          <ul class="summaries" data-stale={connected === false ? 'true' : 'false'}>
            {page.messages.map((summary) => (
              <SummaryRow
                key={summary.id}
                summary={summary}
                mailbox={messages.mailbox}
                now={new Date()}
                selected={summary.id === reading?.message}
                onOpen={() => void open(summary.id)}
              />
            ))}
          </ul>
        )}
        {messages?.more?.status === 'failed' && (
          <Notice
            failure={messages.more.failure}
            action="Reload mailbox"
            onAction={() => void select(messages.mailbox)}
          />
        )}
        {page?.cursor && messages && messages.more?.status !== 'failed' && (
          <button
            type="button"
            class="secondary load-more"
            disabled={messages.more?.status === 'loading' || connected === false}
            onClick={() => void loadMore(messages, page)}
          >
            {messages.more?.status === 'loading' ? 'Loading…' : 'Load older messages'}
          </button>
        )}
      </section>
      {reading && (
        <ReadingPane
          load={reading.load}
          stale={connected === false}
          onBack={close}
          onRetry={() => void open(reading.message)}
        />
      )}
    </main>
  );
}
