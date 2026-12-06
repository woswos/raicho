// The Manifest V2 subset of Thunderbird 153's mail APIs that the read-only adapter uses.

export interface MailIdentity {
  id: string;
  name?: string;
  email?: string;
}

export interface MailAccount {
  id: string;
  name: string;
  type: string;
  identities: MailIdentity[];
}

export interface MailFolder {
  id: string;
  accountId: string;
  name?: string;
  path: string;
  specialUse?: string[];
}

export interface MessageHeader {
  id: number;
  date: Date;
  author: string;
  recipients: string[];
  subject: string;
  read?: boolean;
  flagged?: boolean;
  ccList?: string[];
  // The raw message size in bytes, and whether only its headers were downloaded.
  size?: number;
  headersOnly?: boolean;
}

export interface InlineTextPart {
  contentType: string;
  content: string;
}

export interface MessageAttachment {
  name: string;
  contentType: string;
  size: number;
  partName: string;
}

export interface MessageList {
  id: string | null;
  messages: MessageHeader[];
}

interface Event<Listener> {
  addListener: (listener: Listener) => void;
}

export interface MailApi {
  accounts: {
    list: (includeSubFolders: boolean) => Promise<MailAccount[]>;
    onDeleted: Event<(accountId: string) => void>;
  };
  folders: {
    query: (queryInfo: Record<string, unknown>) => Promise<MailFolder[]>;
    onRenamed: Event<(original: MailFolder, renamed: MailFolder) => void>;
    onMoved: Event<(original: MailFolder, moved: MailFolder) => void>;
    onDeleted: Event<(folder: MailFolder) => void>;
  };
  messages: {
    list: (folderId: string, options: { sortType: 'date'; sortOrder: 'descending' }) => Promise<MessageList>;
    continueList: (messageListId: string) => Promise<MessageList>;
    abortList: (messageListId: string) => Promise<void>;
    get: (messageId: number) => Promise<MessageHeader>;
    listInlineTextParts: (messageId: number) => Promise<InlineTextPart[]>;
    listAttachments: (messageId: number) => Promise<MessageAttachment[]>;
    onMoved: Event<(original: MessageList, moved: MessageList) => void>;
    onDeleted: Event<(messages: MessageList) => void>;
  };
  messengerUtilities: {
    convertToPlainText: (body: string) => Promise<string>;
  };
}
