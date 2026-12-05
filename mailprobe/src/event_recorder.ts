import type { MailApi, MessageList } from './mail_api.js';

const MAXIMUM_EVENTS = 100;

const MAXIMUM_MESSAGES_PER_EVENT = 50;

interface RecordedEvent {
  event: 'deleted' | 'moved';
  messages: number[];
  first_page_count: number;
  more_pages: boolean;
  at: number;
}

export class EventRecorder {
  private events: RecordedEvent[] = [];
  private dropped = 0;

  constructor(private readonly now: () => number = Date.now) {}

  listen(api: MailApi) {
    api.messages.onDeleted.addListener((list: MessageList) => this.add('deleted', list));
    api.messages.onMoved.addListener((original: MessageList) => this.add('moved', original));
  }

  private add(event: RecordedEvent['event'], list: MessageList) {
    if (this.events.length >= MAXIMUM_EVENTS) {
      this.events.shift();
      this.dropped += 1;
    }
    this.events.push({
      event,
      messages: list.messages.slice(0, MAXIMUM_MESSAGES_PER_EVENT).map((message) => message.id),
      first_page_count: list.messages.length,
      more_pages: list.id !== undefined,
      at: this.now(),
    });
  }

  take() {
    const result = { events: this.events, dropped: this.dropped };
    this.events = [];
    this.dropped = 0;
    return result;
  }
}
