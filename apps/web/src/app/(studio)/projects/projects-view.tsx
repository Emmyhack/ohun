'use client';
import {Button} from '@astryxdesign/core/Button';
import {EmptyState} from '@astryxdesign/core/EmptyState';
import {Heading} from '@astryxdesign/core/Heading';
import {Spinner} from '@astryxdesign/core/Spinner';
import {HStack, VStack} from '@astryxdesign/core/Stack';
import {Text} from '@astryxdesign/core/Text';
import {useEffect, useRef, useState} from 'react';
import {api, ApiError, type Job, pollJob} from '@/lib/api/client';

const WORDS: Record<Job['status'], string> = {
  queued: 'Waiting for a free machine…',
  running: 'Making the clip…',
  succeeded: 'Test clip ready',
  failed: "We couldn't make the test clip. Your credit was returned. Try again.",
  cancelled: 'Stopped. Your credit was returned.',
};

export function ProjectsView({isTestAudio}: {isTestAudio: boolean}) {
  return (
    <VStack gap={6} maxWidth={720}>
      <Heading level={1}>Projects</Heading>
      <EmptyState title="No voiceovers yet" headingLevel={2} />
      {isTestAudio && <TestClip />}
    </VStack>
  );
}

function TestClip() {
  const [job, setJob] = useState<Job | null>(null);
  const [error, setError] = useState<string | null>(null);
  const stop = useRef<(() => void) | null>(null);
  useEffect(() => () => stop.current?.(), []);

  const start = async () => {
    setError(null);
    stop.current?.();
    try {
      const created = await api<Job>('/v1/dev/fake-jobs', {method: 'POST', idempotencyKey: crypto.randomUUID()});
      setJob(created);
      stop.current = pollJob(created.id, setJob);
    } catch (e) {
      setError(e instanceof ApiError ? e.message : 'Something went wrong. Try again.');
    }
  };

  const busy = job?.status === 'queued' || job?.status === 'running';
  return (
    <VStack gap={3} as="section" aria-label="Check the setup">
      <Heading level={2}>Check the setup</Heading>
      <Text color="secondary">Make a short test tone to check that signing in, the queue and the workers are connected.</Text>
      <HStack gap={3} vAlign="center">
        <Button label="Make a test clip" variant="primary" clickAction={start} isDisabled={busy} />
        {busy && <Spinner size="sm" aria-label="Working" />}
      </HStack>
      <Text as="p" aria-live="polite" role="status">
        {error ?? (job ? WORDS[job.status] : '')}
      </Text>
      {job?.status === 'succeeded' && job.audio_url && (
        <audio controls src={job.audio_url} aria-label="Test clip">
          <track kind="captions" />
        </audio>
      )}
    </VStack>
  );
}
