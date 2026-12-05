import type { MailApi } from './mail_api.js';
import type { EventRecorder } from './event_recorder.js';
import type { Command } from './validation.js';
import { boundedArray, integerValue, objectValue, stringValue } from './validation.js';
import { markerList, messageState, readAttachment, readSequence, timed } from './reading_probe.js';
import { abortDelay, searchMessages, searchQuery } from './search_probe.js';

type Outcome = Record<string, unknown> & { error?: unknown };

export function firstError(result: unknown): string | undefined {
  if (!result || typeof result !== 'object') return undefined;
  const outcome = result as Outcome;
  const nested = ['get', 'inline', 'attachments'].map((step) => (outcome[step] as Outcome | undefined)?.error);
  return [outcome.error, ...nested].find((candidate): candidate is string => typeof candidate === 'string');
}

async function measured(operation: () => Promise<unknown>) {
  const outcome = await timed(operation);
  return {
    milliseconds: outcome.milliseconds,
    error: outcome.ok ? firstError(outcome.result) : outcome.error,
  };
}

async function readLoad(api: MailApi, parameters: Record<string, unknown>) {
  const reads = boundedArray(parameters.reads, 4).map(integerValue);
  const attachments = boundedArray(parameters.attachments, 2).map((item) => {
    const attachment = objectValue(item);
    return { identifier: integerValue(attachment.message_id), partName: stringValue(attachment.part_name) };
  });
  const scan = parameters.scan === undefined ? undefined : searchQuery(parameters.scan);
  const started = performance.now();
  const results = await Promise.all([
    ...reads.map((identifier) => measured(() => readSequence(api, identifier, []))),
    ...attachments.map(({ identifier, partName }) => measured(() => readAttachment(api, identifier, partName))),
    ...(scan ? [measured(() => searchMessages(api, scan))] : []),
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
      return recorder.take();
    default:
      throw new Error('Unsupported probe command.');
  }
}
