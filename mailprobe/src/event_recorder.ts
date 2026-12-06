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
    // Thunderbird keeps an event's message list open until its pages are read or it is aborted.
    const release = (list: MessageList) => {
      if (typeof list.id === 'string') void api.messages.abortList(list.id).catch(() => undefined);
    };
    api.messages.onDeleted.addListener((list: MessageList) => {
      this.add('deleted', list);
      release(list);
    });
    api.messages.onMoved.addListener((original: MessageList, moved: MessageList) => {
      this.add('moved', original);
      release(original);
      release(moved);
    });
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
      more_pages: typeof list.id === 'string',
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
