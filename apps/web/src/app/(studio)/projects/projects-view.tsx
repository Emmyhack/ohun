'use client';
import {Button} from '@astryxdesign/core/Button';
import {Banner} from '@astryxdesign/core/Banner';
import {EmptyState} from '@astryxdesign/core/EmptyState';
import {List, ListItem} from '@astryxdesign/core/List';
import {Heading} from '@astryxdesign/core/Heading';
import {Spinner} from '@astryxdesign/core/Spinner';
import {HStack, VStack} from '@astryxdesign/core/Stack';
import {Text} from '@astryxdesign/core/Text';
import {useRouter} from 'next/navigation';
import {useEffect, useRef, useState} from 'react';
import {clock, createProject, listProjects, type ProjectSummary} from '@/features/projects/api';
import type {Voice} from '@/features/voices/api';
import {api, ApiError, type Job, pollJob} from '@/lib/api/client';

const WORDS: Record<Job['status'], string> = {
  queued: 'Waiting for a free machine…',
  running: 'Making the clip…',
  succeeded: 'Test clip ready',
  failed: "We couldn't make the test clip. Your credit was returned. Try again.",
  cancelled: 'Stopped. Your credit was returned.',
};

export function ProjectsView({isTestAudio}: {isTestAudio: boolean}) {
  const router = useRouter();
  const [projects, setProjects] = useState<ProjectSummary[] | null>(null);
  const [error, setError] = useState<string | null>(null);
  useEffect(() => {
    let live = true;
    listProjects().then(p => live && setProjects(p),
      e => live && setError(e instanceof ApiError ? e.message : 'Couldn’t load your projects. Refresh to try again.'));
    return () => {
      live = false;
    };
  }, []);

  const start = async () => {
    setError(null);
    try {
      const voices = await api<Voice[]>('/v1/voices');
      const ready = voices.find(v => v.status === 'ready');
      router.push(`/projects/${(await createProject(ready?.id ?? null)).id}`);
    } catch (e) {
      setError(e instanceof ApiError ? e.message : 'Something went wrong. Try again.');
    }
  };

  return (
    <VStack gap={6} maxWidth={880}>
      <HStack gap={3} vAlign="center" justify="between" wrap="wrap">
        <Heading level={1}>Projects</Heading>
        <Button label="New voiceover" variant="primary" clickAction={start} />
      </HStack>
      {error && <Banner status="error" title={error} collapsible={false} />}
      {projects === null ? (
        <Spinner size="sm" aria-label="Loading" />
      ) : projects.length === 0 ? (
        <EmptyState title="No voiceovers yet" description="Start one and paste your script." headingLevel={2}
                    actions={<Button label="New voiceover" variant="primary" clickAction={start} />} />
      ) : (
        <List hasDividers>
          {projects.map(p => (
            <ListItem
              key={p.id}
              href={`/projects/${p.id}`}
              label={p.title}
              description={[p.voice_name ?? 'No voice chosen', p.duration_ms ? clock(p.duration_ms) : null,
                `edited ${new Date(p.updated_at).toLocaleString([], {dateStyle: 'medium', timeStyle: 'short'})}`]
                .filter(Boolean).join(' · ')}
            />
          ))}
        </List>
      )}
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
