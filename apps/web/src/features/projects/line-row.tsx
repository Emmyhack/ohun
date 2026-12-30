'use client';
// One line of the script (section 12): style on the left, the words in the middle, length and play on the right.
// Its tools appear when the line is open, by focus or tap as well as hover.
import {Badge} from '@astryxdesign/core/Badge';
import {Button} from '@astryxdesign/core/Button';
import {Selector} from '@astryxdesign/core/Selector';
import {HStack, VStack} from '@astryxdesign/core/Stack';
import {Text} from '@astryxdesign/core/Text';
import {TextArea} from '@astryxdesign/core/TextArea';
import {useEffect, useRef, useState} from 'react';
import {STYLE_NAMES} from '@/features/voices/api';
import {ApiError} from '@/lib/api/client';
import {clock, type Line, patchLine, PAUSES, pauseLabel, remakeLine, type Style} from './api';
import type {Playing} from './use-player';
import {Waveform} from './waveform';

const STYLE_OPTIONS = (Object.keys(STYLE_NAMES) as Style[]).map(s => ({value: s, label: STYLE_NAMES[s]}));

export function LineRow({
  line, number, isOpen, playing, onOpen, onChanged, onPlay, onStop, onPronounce, registerRemake,
}: {
  line: Line;
  number: number;
  isOpen: boolean;
  playing: Playing;
  onOpen: () => void;
  onChanged: () => void;
  onPlay: () => void;
  onStop: () => void;
  onPronounce: (term: string) => void;
  registerRemake: (fn: (() => Promise<void>) | null) => void;
}) {
  const [draft, setDraft] = useState(line.text);
  const [savedText, setSavedText] = useState(line.text);
  if (savedText !== line.text) {  // the line changed on the server: show the new text
    setSavedText(line.text);
    setDraft(line.text);
  }
  const [error, setError] = useState<string | null>(null);
  const [selection, setSelection] = useState('');
  const area = useRef<HTMLTextAreaElement>(null);
  const isPlaying = playing?.lineId === line.id;
  const take = line.active_take;
  const busy = line.pending_job !== null;

  const save = async (): Promise<boolean> => {
    const text = draft.trim();
    if (text === line.text) return true;
    try {
      await patchLine(line.id, {text});
      setError(null);
      onChanged();
      return true;
    } catch (e) {
      setError(e instanceof ApiError ? e.message : 'Couldn’t save this line. Try again.');
      return false;
    }
  };

  const remake = async () => {
    if (!(await save())) return;
    try {
      await remakeLine(line.id);
      setError(null);
      onChanged();
    } catch (e) {
      setError(e instanceof ApiError ? e.message : 'Couldn’t start a new take. Try again.');
    }
  };

  useEffect(() => {
    if (!isOpen) return;
    registerRemake(remake);
    return () => registerRemake(null);
  });

  useEffect(() => {
    const el = area.current;
    if (!el) return;
    const onSelect = () => setSelection(el.value.slice(el.selectionStart, el.selectionEnd).trim());
    el.addEventListener('select', onSelect);
    el.addEventListener('keyup', onSelect);
    el.addEventListener('mouseup', onSelect);
    return () => {
      el.removeEventListener('select', onSelect);
      el.removeEventListener('keyup', onSelect);
      el.removeEventListener('mouseup', onSelect);
    };
  }, [isOpen]);

  const words = line.text.split(/\s+/);
  const status = busy
    ? <Badge label={line.pending_job!.status === 'running' ? 'Making…' : 'Waiting…'} variant="info" />
    : line.last_error ? <Badge label="Didn’t work" variant="error" />
    : line.is_changed ? <Badge label="Changed" variant="warning" />
    : take?.needs_review ? <Badge label="Give this one a listen" variant="warning" />
    : null;

  return (
    <VStack
      as="section"
      aria-label={`Line ${number}`}
      tabIndex={-1}
      data-line-id={line.id}
      gap={2}
      paddingBlock={3}
      onFocusCapture={() => !isOpen && onOpen()}
      onPointerDown={() => !isOpen && onOpen()}>
      <HStack gap={3} wrap="wrap" vAlign="start">
        <VStack gap={1} width={130}>
          <Selector isLabelHidden label={`Style for line ${number}`} options={STYLE_OPTIONS} value={line.style} size="sm"
                    variant="ghost"
                    changeAction={async v => {
                      if (v) {
                        await patchLine(line.id, {style: v as Style});
                        onChanged();
                      }
                    }} />
          {!line.style_available && (
            <Text type="supporting" color="secondary">No {STYLE_NAMES[line.style]} recording yet, so Natural is used</Text>
          )}
        </VStack>

        <VStack gap={2} style={{flex: '1 1 260px', minWidth: 0}}>
          {isOpen ? (
            <TextArea ref={area} label={`Line ${number}`} isLabelHidden value={draft} rows={2} onChange={setDraft}
                      maxLength={300}
                      status={error ? {type: 'error', message: error} : undefined}
                      onKeyDown={e => {
                        if (e.key === 'Enter' && !(e.metaKey || e.ctrlKey) && !e.shiftKey) {
                          e.preventDefault();
                          void save();
                        }
                        if (e.key === 'Escape') setDraft(line.text);
                      }}
                      onBlur={() => void save()} />
          ) : (
            <Text as="p" type="large" textWrap="pretty">
              {words.map((w, i) => {
                const spoken = isPlaying && playing?.wordIndex === i;
                return (
                  <Text key={i} type="inherit" weight={spoken ? 'bold' : undefined} color={spoken ? 'accent' : 'inherit'}
                        aria-current={spoken ? 'true' : undefined}>
                    {w}{i < words.length - 1 ? ' ' : ''}
                  </Text>
                );
              })}
            </Text>
          )}
          {line.last_error && !busy && <Text role="alert">We couldn’t make line {number}. {line.last_error}</Text>}
        </VStack>

        <HStack gap={2} vAlign="center">
          {status}
          <Text type="supporting" color="secondary" hasTabularNumbers>{take ? clock(take.duration_ms) : '—'}</Text>
          <Button label={isPlaying ? `Stop line ${number}` : `Play line ${number}`} size="sm"
                  isDisabled={!take} clickAction={isPlaying ? onStop : onPlay}>
            {isPlaying ? 'Stop' : 'Play'}
          </Button>
        </HStack>
      </HStack>

      {isOpen && (
        <HStack gap={3} wrap="wrap" vAlign="center" paddingInlineStart={0}>
          {take && <Waveform key={take.id} url={take.audio_url} />}
        </HStack>
      )}
      {isOpen && (
        <HStack gap={3} wrap="wrap" vAlign="center">
          {line.take_count > 0 && (
            <Selector isLabelHidden label={`Take for line ${number}`} size="sm" variant="ghost"
                      value={take?.id ?? undefined}
                      options={line.takes.map((t, k) => ({
                        value: t.id,
                        label: `Take ${line.take_count - k}${k === 0 ? ' (newest)' : ''}${t.needs_review ? ' · listen' : ''}`,
                      }))}
                      changeAction={async v => {
                        if (v) {
                          await patchLine(line.id, {active_take_id: v});
                          onChanged();
                        }
                      }} />
          )}
          <Text type="supporting" color="secondary">{line.take_count} {line.take_count === 1 ? 'take' : 'takes'}</Text>
          <Button label={`Remake line ${number}`} size="sm" isDisabled={busy} clickAction={remake}>Remake</Button>
          <Text type="supporting" color="secondary">Pause after</Text>
          <Selector isLabelHidden label={`Pause after line ${number}`} size="sm" variant="ghost" value={String(line.pause_after_ms)}
                    options={PAUSES.some(p => Number(p.value) === line.pause_after_ms) ? PAUSES
                      : [...PAUSES, {value: String(line.pause_after_ms), label: pauseLabel(line.pause_after_ms)}]}
                    changeAction={async v => {
                      if (v) {
                        await patchLine(line.id, {pause_after_ms: Number(v)});
                        onChanged();
                      }
                    }} />
          {selection && selection.length <= 60 && (
            <Button label={`Set pronunciation for ${selection}`} size="sm" variant="ghost"
                    clickAction={() => onPronounce(selection)}>
              Set pronunciation
            </Button>
          )}
        </HStack>
      )}
    </VStack>
  );
}
