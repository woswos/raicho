import type { Details } from './message_details.js';

export interface MessageHeader extends Record<string, unknown> {
  id: number;
}

export interface MessageList {
  id?: string | null;
  messages: MessageHeader[];
}

export interface Listenable<Listener> {
  addListener: (listener: Listener) => void;
}

export interface Attachment {
  name: string;
  contentType: string;
  partName: string;
  size: number;
  contentId?: string;
  type?: string;
}

export interface Tab extends Record<string, unknown> {
  id: number;
  type?: string;
}

export interface MailApi {
  accounts: { list: (includeFolders: boolean) => Promise<unknown> };
  folders: { create: (parentIdentifier: string, name: string) => Promise<unknown> };
  runtime: {
    getBrowserInfo: () => Promise<{ version: string }>;
    getManifest: () => { version: string };
    openOptionsPage: () => Promise<void>;
  };
  permissions: {
    contains: (permissions: { permissions: string[] }) => Promise<boolean>;
  };
  storage: { managed: { get: () => Promise<unknown> } };
  messages: {
    saveMessage: (details: Details, options: { mode: 'draft' }) => Promise<unknown>;
    sendMessage: (details: Details, options: { mode: 'sendNow' | 'sendLater' }) => Promise<unknown>;
    query: (query: Record<string, unknown>) => Promise<MessageList | string>;
    continueList: (identifier: string) => Promise<MessageList>;
    abortList: (identifier: string) => Promise<void>;
    get: (identifier: number) => Promise<MessageHeader & { size?: number }>;
    getFull: (identifier: number) => Promise<unknown>;
    listInlineTextParts: (identifier: number) => Promise<{ contentType: string; content: string }[]>;
    listAttachments: (identifier: number) => Promise<Attachment[]>;
    getAttachmentFile: (identifier: number, partName: string) => Promise<File>;
    onDeleted: Listenable<(list: MessageList) => void>;
    onMoved: Listenable<(original: MessageList, moved: MessageList) => void>;
  };
  compose: {
    beginNew: (messageIdentifier: number, details: Details) => Promise<Tab>;
    getComposeDetails: (tabIdentifier: number) => Promise<Record<string, unknown>>;
    setComposeDetails: (tabIdentifier: number, details: Details) => Promise<void>;
    saveMessage: (tabIdentifier: number, options: { mode: 'draft' }) => Promise<unknown>;
  };
  tabs: {
    query: (query: Record<string, unknown>) => Promise<Tab[]>;
    remove: (identifier: number) => Promise<void>;
  };
  mailTabs: {
    query: (query: Record<string, unknown>) => Promise<Tab[]>;
    update: (
      tabIdentifier: number,
      properties: {
        displayedFolder: string;
        folderMode: 'all';
      },
    ) => Promise<Tab>;
    setSelectedMessages: (tabIdentifier: number, messageIdentifiers: number[]) => Promise<void>;
  };
}
