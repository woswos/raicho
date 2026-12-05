import type { MailApi, MessageList } from './mail_api.js';

const MAXIMUM_EVENTS = 100;

export interface RecordedEvent {
  event: 'deleted' | 'moved';
  messages: number[];
  at: number;
}

export class EventRecorder {
  private events: RecordedEvent[] = [];

  constructor(private readonly now: () => number = Date.now) {}

  listen(api: MailApi) {
    api.messages.onDeleted.addListener((list: MessageList) => this.add('deleted', list));
    api.messages.onMoved.addListener((original: MessageList) => this.add('moved', original));
  }

  add(event: RecordedEvent['event'], list: MessageList) {
    if (this.events.length >= MAXIMUM_EVENTS) this.events.shift();
    this.events.push({ event, messages: list.messages.slice(0, 50).map((message) => message.id), at: this.now() });
  }

  take() {
    const events = this.events;
    this.events = [];
    return events;
  }
}
