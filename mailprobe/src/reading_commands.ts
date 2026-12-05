import type { MailApi } from './mail_api.js';
import type { EventRecorder } from './event_recorder.js';
import type { Command } from './validation.js';
import { integerValue, objectValue, stringValue } from './validation.js';
import { markerList, messageState, readAttachment, readSequence } from './reading_probe.js';
import { abortDelay, searchMessages, searchQuery } from './search_probe.js';

function boundedList(value: unknown, limit: number): unknown[] {
  if (!Array.isArray(value) || value.length > limit) throw new Error(`Expected at most ${limit} items.`);
  return value as unknown[];
}

async function settle(operation: Promise<unknown>) {
  const started = performance.now();
  try {
    const result = await operation;
    const error = result && typeof result === 'object' && 'error' in result ? result.error : undefined;
    return { milliseconds: Math.round(performance.now() - started), error };
  } catch (error) {
    return {
      milliseconds: Math.round(performance.now() - started),
      error: error instanceof Error ? error.message.slice(0, 256) : 'Thunderbird call failed.',
    };
  }
}

async function readLoad(api: MailApi, parameters: Record<string, unknown>) {
  const reads = boundedList(parameters.reads, 4).map(integerValue);
  const attachments = boundedList(parameters.attachments, 2).map((item) => {
    const attachment = objectValue(item);
    return { identifier: integerValue(attachment.message_id), partName: stringValue(attachment.part_name) };
  });
  const scan = parameters.scan === undefined ? undefined : searchQuery(parameters.scan);
  const started = performance.now();
  const results = await Promise.all([
    ...reads.map((identifier) => settle(readSequence(api, identifier, []))),
    ...attachments.map(({ identifier, partName }) => settle(readAttachment(api, identifier, partName))),
    ...(scan ? [settle(searchMessages(api, scan))] : []),
  ]);
  return { total_milliseconds: Math.round(performance.now() - started), results };
}

export function dispatchReadingCommand(api: MailApi, recorder: EventRecorder | undefined, command: Command) {
  const parameters = command.arguments;
  switch (command.action) {
    case 'read_sequence':
      return readSequence(api, integerValue(parameters.message_id), markerList(parameters.markers));
    case 'read_attachment':
      return readAttachment(api, integerValue(parameters.message_id), stringValue(parameters.part_name));
    case 'message_state':
      return messageState(api, integerValue(parameters.message_id));
    case 'search':
      return searchMessages(api, searchQuery(parameters.query), abortDelay(parameters.abort_after_milliseconds));
    case 'read_load':
      return readLoad(api, parameters);
    case 'events':
      if (!recorder) throw new Error('No event recorder is running.');
      return { events: recorder.take() };
    default:
      throw new Error('Unsupported probe command.');
  }
}
