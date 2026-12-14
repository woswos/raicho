import type {
  Account,
  MailError,
  Mailbox,
  MessageSummary,
  Operation,
  Outcome,
} from '../../protocol/typescript/src/contract_generated.js';
import type { MailApi, MessageHeader, MessageList } from './mail_api.js';
import { createHandleRegistry } from './mail_handles.js';
import { createListRegistry, type ListState, type PendingMailbox } from './mail_lists.js';
import { createMessageReader } from './mail_reading.js';
import { encodedSize as size, mailboxRole, mailDate, mailText, RESULT_BUDGET_BYTES } from './mail_text.js';
import { createTransferRegistry } from './mail_transfers.js';

export { RESULT_BUDGET_BYTES };
export const PAGE_MESSAGES = 50;
export const PAGE_MAILBOXES = 200;
const REMEMBERED_REMOVALS = 20000;

function failure(code: MailError): Outcome {
  return { kind: 'error', code };
}

/** Answers read-only mail operations from Thunderbird, keeping its objects behind transient handles. */
export function createMailAdapter(api: MailApi, now: () => number = () => performance.now()) {
  const handles = createHandleRegistry();
  const lists = createListRegistry(api, now);
  const transfers = createTransferRegistry(now);
  const readMessage = createMessageReader(api, handles, transfers);
  // Messages that moved or were deleted after a list captured them must not reappear.
  const removed = new Set<number>();
  // A reset invalidates every listing that was waiting for Thunderbird, an account deletion
  // invalidates account listings, and a removal overflow invalidates message listings.
  let accountChanges = 0;
  let overflows = 0;
  // A folder event invalidates a folder listing that was waiting for Thunderbird.
  let folderChanges = 0;

  function forgetFolder(folder: { id: string }) {
    folderChanges += 1;
    handles.forgetFolder(folder.id);
    lists.forgetFolder(folder.id);
  }

  function abort(list: string) {
    void api.messages.abortList(list).catch(() => undefined);
  }

  // Thunderbird keeps a list until its last page is read or it is aborted.
  async function continueOrAbort(list: string): Promise<MessageList> {
    try {
      return await api.messages.continueList(list);
    } catch (error) {
      abort(list);
      throw error;
    }
  }

  async function forgetMessages(list: MessageList) {
    let page: MessageList | undefined = list;
    while (page) {
      for (const message of page.messages) {
        removed.add(message.id);
        handles.forgetMessage(message.id);
      }
      // Lists captured later never contain these messages, so only the open lists need the record.
      if (removed.size > REMEMBERED_REMOVALS) {
        lists.closeMessageLists();
        removed.clear();
        overflows += 1;
      }
      page = page.id ? await continueOrAbort(page.id) : undefined;
    }
  }

  api.folders.onRenamed.addListener(forgetFolder);
  api.folders.onMoved.addListener(forgetFolder);
  api.folders.onDeleted.addListener(forgetFolder);
  api.accounts.onDeleted.addListener((accountId) => {
    accountChanges += 1;
    handles.forgetAccount(accountId);
    lists.forgetAccount(accountId);
  });
  api.messages.onMoved.addListener((original, moved) => {
    if (moved.id) abort(moved.id);
    void forgetMessages(original).catch(() => undefined);
  });
  api.messages.onDeleted.addListener((messages) => void forgetMessages(messages).catch(() => undefined));

  async function accounts(): Promise<Outcome> {
    const started = accountChanges;
    const listed = await api.accounts.list(false);
    if (started !== accountChanges) return failure('failed');
    const result: Account[] = listed.map((account) => ({
      id: handles.issue({ kind: 'account', key: account.id }),
      name: mailText(account.name, 128) || 'Account',
      identities: account.identities
        .filter((identity) => mailText(identity.email, 254) !== '')
        .map((identity) => ({
          id: handles.issue({ kind: 'identity', key: identity.id, folder: `${account.id}:/` }),
          name: mailText(identity.name, 128),
          email: mailText(identity.email, 254),
        })),
    }));
    const outcome: Outcome = { kind: 'accounts', accounts: result };
    return size(outcome) > RESULT_BUDGET_BYTES ? failure('too_large') : outcome;
  }

  async function mailboxes(accountHandle: string): Promise<Outcome> {
    const account = handles.resolve(accountHandle, 'account');
    if (!account) return failure('stale_handle');
    const accountId = String(account.key);
    const started = folderChanges;
    const folders = await api.folders.query({
      accountId,
      isRoot: false,
      isUnified: false,
      isTag: false,
      isVirtual: false,
    });
    if (!handles.resolve(accountHandle, 'account')) return failure('stale_handle');
    if (started !== folderChanges) return failure('failed');
    folders.sort((left, right) => (left.path < right.path ? -1 : left.path > right.path ? 1 : 0));
    const byPath = new Map(folders.map((folder) => [folder.path, folder.id]));
    const pending: PendingMailbox[] = folders.map((folder) => {
      const parent = byPath.get(folder.path.slice(0, folder.path.lastIndexOf('/')));
      const role = mailboxRole(folder.specialUse);
      return {
        folder: folder.id,
        name: mailText(folder.name, 255) || mailText(folder.path, 255) || 'Folder',
        ...(parent === undefined ? {} : { parent }),
        ...(role === undefined ? {} : { role }),
      };
    });
    return mailboxPage({ kind: 'mailboxes', account: accountId, pending });
  }

  function mailboxHandle(folder: string): string {
    return handles.issue({ kind: 'mailbox', key: folder, folder });
  }

  // Handles are issued per page, so a large account cannot evict the ones a page returns.
  function mailboxPage(state: Extract<ListState, { kind: 'mailboxes' }>, cursor?: string): Outcome {
    const page: Mailbox[] = [];
    let used = 0;
    while (state.pending.length > 0 && page.length < PAGE_MAILBOXES) {
      const pending = state.pending[0];
      if (pending === undefined) break;
      const next: Mailbox = {
        id: mailboxHandle(pending.folder),
        name: pending.name,
        ...(pending.parent === undefined ? {} : { parent: mailboxHandle(pending.parent) }),
        ...(pending.role === undefined ? {} : { role: pending.role }),
      };
      if (page.length > 0 && used + size(next) > RESULT_BUDGET_BYTES) break;
      used += size(next);
      page.push(next);
      state.pending.shift();
    }
    return { kind: 'mailboxes', mailboxes: page, ...continuation(state, cursor) };
  }

  function continuation(state: ListState, cursor: string | undefined): { cursor?: string } {
    const more = state.pending.length > 0 || (state.kind === 'messages' && state.thunderbird !== null);
    if (!more) {
      if (cursor !== undefined) lists.close(cursor);
      return {};
    }
    return { cursor: cursor ?? lists.open(state) };
  }

  function summary(folder: string, header: MessageHeader): MessageSummary {
    return {
      id: handles.issue({ kind: 'message', key: header.id, folder }),
      subject: mailText(header.subject, 300),
      author: mailText(header.author, 300),
      recipients: mailText(header.recipients.join(', '), 300),
      date: mailDate(header.date),
      read: header.read === true,
      flagged: header.flagged === true,
    };
  }

  function abandon(list: string | null, code: MailError): Outcome {
    if (list !== null) abort(list);
    return failure(code);
  }

  async function messagePage(
    state: Extract<ListState, { kind: 'messages' }>,
    live: () => boolean,
    cursor?: string,
  ): Promise<Outcome> {
    let page: { id: number; summary: MessageSummary }[] = [];
    let used = 0;
    while (page.length < PAGE_MESSAGES) {
      if (state.pending.length === 0 && state.thunderbird !== null) {
        // A folder event, eviction, close, or reset can end the list while Thunderbird answers.
        const ended = cursor === undefined ? 'stale_handle' : 'stale_cursor';
        let next: MessageList;
        try {
          next = await continueOrAbort(state.thunderbird);
        } catch {
          return failure(live() ? 'failed' : ended);
        }
        if (!live()) return abandon(next.id, ended);
        // A removal reported during the wait also applies to summaries already on this page.
        page = page.filter((entry) => !removed.has(entry.id));
        used = page.reduce((total, entry) => total + size(entry.summary), 0);
        state.thunderbird = next.id;
        state.pending.push(...next.messages);
      }
      const header = state.pending[0];
      if (header === undefined) break;
      if (removed.has(header.id)) {
        state.pending.shift();
        continue;
      }
      const item = summary(state.folder, header);
      if (page.length > 0 && used + size(item) > RESULT_BUDGET_BYTES) break;
      used += size(item);
      page.push({ id: header.id, summary: item });
      state.pending.shift();
    }
    return { kind: 'messages', messages: page.map((entry) => entry.summary), ...continuation(state, cursor) };
  }

  async function messages(mailboxHandle: string): Promise<Outcome> {
    const mailbox = handles.resolve(mailboxHandle, 'mailbox');
    if (!mailbox) return failure('stale_handle');
    const folder = String(mailbox.key);
    const started = overflows;
    const live = () => started === overflows && handles.resolve(mailboxHandle, 'mailbox') !== undefined;
    let list: MessageList;
    try {
      list = await api.messages.list(folder, { sortType: 'date', sortOrder: 'descending' });
    } catch {
      return failure(live() ? 'failed' : 'stale_handle');
    }
    if (!live()) return abandon(list.id, 'stale_handle');
    return messagePage({ kind: 'messages', folder, pending: [...list.messages], thunderbird: list.id }, live);
  }

  async function next(cursor: string): Promise<Outcome> {
    const state = lists.take(cursor);
    if (!state) return failure('stale_cursor');
    if (state.kind === 'mailboxes') return mailboxPage(state, cursor);
    return messagePage(state, () => lists.has(cursor), cursor);
  }

  return {
    async execute(operation: Operation): Promise<Outcome> {
      try {
        switch (operation.name) {
          case 'list_accounts':
            return await accounts();
          case 'list_mailboxes':
            return await mailboxes(operation.account);
          case 'list_messages':
            return await messages(operation.mailbox);
          case 'continue_list':
            return await next(operation.cursor);
          case 'close_list':
            lists.close(operation.cursor);
            return { kind: 'closed' };
          case 'read_message':
            transfers.expire();
            return await readMessage(operation.message, operation.body);
          case 'read_transfer':
            return transfers.read(operation.transfer, operation.offset);
          case 'close_transfer':
            transfers.close(operation.transfer);
            return { kind: 'closed' };
        }
      } catch {
        return failure('failed');
      }
    },
    expire() {
      lists.expire();
      transfers.expire();
    },
    // Handles and cursors belong to one connector session.
    reset() {
      accountChanges += 1;
      handles.clear();
      lists.clear();
      transfers.clear();
    },
  };
}

export type MailAdapter = ReturnType<typeof createMailAdapter>;
