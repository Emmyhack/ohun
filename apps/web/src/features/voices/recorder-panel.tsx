'use client';
import {Banner} from '@astryxdesign/core/Banner';
import {Button} from '@astryxdesign/core/Button';
import {ProgressBar} from '@astryxdesign/core/ProgressBar';
import {HStack, VStack} from '@astryxdesign/core/Stack';
import {Text} from '@astryxdesign/core/Text';
import type {ReactNode} from 'react';
import {useRecorder} from './use-recorder';

/** Record, listen back, redo or use. The parent decides what "use" does. */
export function RecorderPanel({
  maxSeconds, useLabel, onUse, isBusy, isDisabled, label,
}: {
  maxSeconds: number;
  useLabel: string;
  onUse: (blob: Blob) => Promise<void> | void;
  isBusy?: boolean;
  isDisabled?: boolean;
  label: string;
}) {
  const rec = useRecorder({maxSeconds});
  let body: ReactNode = null;

  if (rec.state === 'recording') {
    body = (
      <VStack gap={2}>
        <ProgressBar label="Microphone level" value={Math.round(rec.level * 100)} variant={rec.level >= 0.98 ? 'error' : 'accent'} />
        <HStack gap={3} vAlign="center" justify="between">
          <Text role="status" aria-live="polite">{rec.advice ?? 'Listening…'}</Text>
          <Text type="supporting" color="secondary" hasTabularNumbers>
            {Math.floor(rec.seconds)} s of {maxSeconds} s
          </Text>
        </HStack>
        <HStack gap={3}>
          <Button label="Stop" variant="primary" clickAction={rec.stop} />
        </HStack>
      </VStack>
    );
  } else if (rec.state === 'recorded' && rec.recording) {
    body = (
      <VStack gap={3}>
        <audio controls src={rec.recording.url} aria-label={`Your recording: ${label}`}>
          <track kind="captions" />
        </audio>
        <HStack gap={3} wrap="wrap">
          <Button label={useLabel} variant="primary" isLoading={isBusy} isDisabled={isDisabled}
                  clickAction={() => onUse(rec.recording!.blob)} />
          <Button label="Record again" variant="secondary" isDisabled={isBusy} clickAction={rec.start} />
        </HStack>
      </VStack>
    );
  } else {
    body = (
      <HStack gap={3}>
        <Button label="Start recording" variant="primary" isDisabled={isDisabled || rec.state === 'asking'}
                isLoading={rec.state === 'asking'} clickAction={rec.start} />
      </HStack>
    );
  }

  return (
    <VStack gap={3} as="section" aria-label={label}>
      {body}
      {rec.error && <Banner status="error" title={rec.error} collapsible={false} />}
    </VStack>
  );
}
