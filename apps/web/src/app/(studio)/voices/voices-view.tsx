'use client';
import {AlertDialog} from '@astryxdesign/core/AlertDialog';
import {Badge} from '@astryxdesign/core/Badge';
import {Banner} from '@astryxdesign/core/Banner';
import {Button} from '@astryxdesign/core/Button';
import {EmptyState} from '@astryxdesign/core/EmptyState';
import {Heading} from '@astryxdesign/core/Heading';
import {List, ListItem} from '@astryxdesign/core/List';
import {Spinner} from '@astryxdesign/core/Spinner';
import {HStack, VStack} from '@astryxdesign/core/Stack';
import {Text} from '@astryxdesign/core/Text';
import {TextInput} from '@astryxdesign/core/TextInput';
import {useRouter} from 'next/navigation';
import {useCallback, useEffect, useState} from 'react';
import type {Voice} from '@/features/voices/api';
import {api, ApiError} from '@/lib/api/client';

const STATUS: Record<Voice['status'], {label: string; variant: 'neutral' | 'info' | 'success' | 'error'}> = {
  draft: {label: 'Not finished', variant: 'neutral'},
  verifying: {label: 'Checking', variant: 'info'},
  ready: {label: 'Ready', variant: 'success'},
  rejected: {label: 'Needs another try', variant: 'error'},
  deleting: {label: 'Deleting', variant: 'neutral'},
};

export function VoicesView() {
  const router = useRouter();
  const [voices, setVoices] = useState<Voice[] | null>(null);
  const [name, setName] = useState('');
  const [error, setError] = useState<string | null>(null);
  const [toDelete, setToDelete] = useState<Voice | null>(null);
  const [isDeleting, setIsDeleting] = useState(false);

  const load = useCallback(async () => {
    try {
      setVoices(await api<Voice[]>('/v1/voices'));
    } catch (e) {
      setError(e instanceof ApiError ? e.message : 'Couldn’t load your voices. Refresh to try again.');
    }
  }, []);
  useEffect(() => {
    let live = true;
    api<Voice[]>('/v1/voices').then(
      v => live && setVoices(v),
      e => live && setError(e instanceof ApiError ? e.message : 'Couldn’t load your voices. Refresh to try again.'),
    );
    return () => {
      live = false;
    };
  }, []);

  const create = async () => {
    setError(null);
    try {
      const v = await api<Voice>('/v1/voices', {method: 'POST', body: JSON.stringify({name: name.trim() || 'My voice'})});
      router.push(`/voices/${v.id}`);
    } catch (e) {
      setError(e instanceof ApiError ? e.message : 'Something went wrong. Try again.');
    }
  };

  const remove = async () => {
    if (!toDelete) return;
    setIsDeleting(true);
    try {
      await api(`/v1/voices/${toDelete.id}`, {method: 'DELETE'});
      setToDelete(null);
      await load();
    } catch (e) {
      setError(e instanceof ApiError ? e.message : 'Couldn’t delete that voice. Try again.');
    } finally {
      setIsDeleting(false);
    }
  };

  return (
    <VStack gap={6} maxWidth={720}>
      <Heading level={1}>Voices</Heading>
      {error && <Banner status="error" title={error} collapsible={false} />}

      <VStack gap={3} as="section" aria-label="Create a voice">
        <Heading level={2}>Create a voice</Heading>
        <Text color="secondary">Record a few short passages, then read a phrase to prove it’s you. It takes about five minutes.</Text>
        <HStack gap={3} vAlign="end" wrap="wrap">
          <TextInput label="Voice name" value={name} onChange={setName} onEnter={create} description="For example, your first name." />
          <Button label="Start" variant="primary" clickAction={create} />
        </HStack>
      </VStack>

      <VStack gap={3} as="section" aria-label="Your voices">
        <Heading level={2}>Your voices</Heading>
        {voices === null ? (
          <Spinner size="sm" aria-label="Loading" />
        ) : voices.length === 0 ? (
          <EmptyState title="No voices yet" description="Create one above to start." headingLevel={3} isCompact />
        ) : (
          <List hasDividers>
            {voices.map(v => (
              <ListItem
                key={v.id}
                label={v.name}
                description={`${v.styles.filter(s => s.sample).length} of ${v.styles.length} styles recorded`}
                endContent={
                  <HStack gap={3} vAlign="center">
                    <Badge label={STATUS[v.status].label} variant={STATUS[v.status].variant} />
                    <Button label="Open" size="sm" variant="secondary" clickAction={() => router.push(`/voices/${v.id}`)} />
                    <Button label={`Delete ${v.name}`} size="sm" variant="ghost" clickAction={() => setToDelete(v)}>
                      Delete
                    </Button>
                  </HStack>
                }
              />
            ))}
          </List>
        )}
      </VStack>

      <AlertDialog
        isOpen={toDelete !== null}
        onOpenChange={open => !open && setToDelete(null)}
        title={`Delete “${toDelete?.name ?? ''}”?`}
        description="Its recordings, including your consent recording, are erased now. We keep a record that you gave consent, without the audio. This can’t be undone."
        actionLabel="Delete voice"
        onAction={remove}
        isActionLoading={isDeleting}
      />
    </VStack>
  );
}
