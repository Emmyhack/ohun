'use client';
import {Banner} from '@astryxdesign/core/Banner';
import {Button} from '@astryxdesign/core/Button';
import {EmptyState} from '@astryxdesign/core/EmptyState';
import {Heading} from '@astryxdesign/core/Heading';
import {List, ListItem} from '@astryxdesign/core/List';
import {Spinner} from '@astryxdesign/core/Spinner';
import {HStack, VStack} from '@astryxdesign/core/Stack';
import {Text} from '@astryxdesign/core/Text';
import {TextInput} from '@astryxdesign/core/TextInput';
import {useEffect, useState} from 'react';
import {
  addPronunciation, clock, deletePronunciation, getCredits, listPronunciations, type Pronunciation,
} from '@/features/projects/api';
import {ApiError} from '@/lib/api/client';

export function SettingsView() {
  const [items, setItems] = useState<Pronunciation[] | null>(null);
  const [balance, setBalance] = useState<number | null>(null);
  const [term, setTerm] = useState('');
  const [sayAs, setSayAs] = useState('');
  const [error, setError] = useState<string | null>(null);

  useEffect(() => {
    let live = true;
    listPronunciations().then(p => live && setItems(p), e => live && setError(e instanceof ApiError ? e.message : 'Couldn’t load your list.'));
    getCredits().then(c => live && setBalance(c.balance_ms), () => undefined);
    return () => {
      live = false;
    };
  }, []);

  const add = async () => {
    if (!term.trim() || !sayAs.trim()) return;
    try {
      const p = await addPronunciation(term, sayAs);
      setItems(list => [...(list ?? []), p].sort((a, b) => a.term.localeCompare(b.term)));
      setTerm('');
      setSayAs('');
      setError(null);
    } catch (e) {
      setError(e instanceof ApiError ? e.message : 'Couldn’t save that. Try again.');
    }
  };

  return (
    <VStack gap={8} maxWidth={720}>
      <Heading level={1}>Settings</Heading>

      <VStack gap={3} as="section" aria-label="Pronunciation">
        <Heading level={2}>Pronunciation</Heading>
        <Text color="secondary">
          Tell us how to say names, brands and slang. Longer phrases are matched first. Remake a line to hear a change.
        </Text>
        {error && <Banner status="error" title={error} collapsible={false} />}
        <HStack gap={3} vAlign="end" wrap="wrap">
          <TextInput label="Word or phrase" value={term} onChange={setTerm} onEnter={add} />
          <TextInput label="Say it as" value={sayAs} onChange={setSayAs} onEnter={add} />
          <Button label="Add" variant="primary" isDisabled={!term.trim() || !sayAs.trim()} clickAction={add} />
        </HStack>
        {items === null ? (
          <Spinner size="sm" aria-label="Loading" />
        ) : items.length === 0 ? (
          <EmptyState title="Nothing on your list yet" headingLevel={3} isCompact />
        ) : (
          <List hasDividers>
            {items.map(p => (
              <ListItem key={p.id} label={p.term} description={`Said as “${p.say_as}”`}
                        endContent={
                          <Button label={`Remove ${p.term}`} size="sm" variant="ghost"
                                  clickAction={async () => {
                                    await deletePronunciation(p.id);
                                    setItems(list => (list ?? []).filter(x => x.id !== p.id));
                                  }}>
                            Remove
                          </Button>
                        } />
            ))}
          </List>
        )}
      </VStack>

      <VStack gap={2} as="section" aria-label="Credit">
        <Heading level={2}>Credit</Heading>
        <Text>{balance === null ? '…' : `${clock(balance)} of audio left`}</Text>
      </VStack>
    </VStack>
  );
}
