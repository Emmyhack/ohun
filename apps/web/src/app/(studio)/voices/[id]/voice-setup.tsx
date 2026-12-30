'use client';
// Create a voice (section 13): record, prove it is you, done.
import {Badge} from '@astryxdesign/core/Badge';
import {Banner} from '@astryxdesign/core/Banner';
import {Button} from '@astryxdesign/core/Button';
import {Heading} from '@astryxdesign/core/Heading';
import {List, ListItem} from '@astryxdesign/core/List';
import {Spinner} from '@astryxdesign/core/Spinner';
import {HStack, VStack} from '@astryxdesign/core/Stack';
import {Step, Stepper} from '@astryxdesign/core/Stepper';
import {Text} from '@astryxdesign/core/Text';
import {useParams, useRouter} from 'next/navigation';
import {useCallback, useEffect, useRef, useState} from 'react';
import {
  attachSample, type ConsentPhrase, getVoice, STYLE_NAMES, startConsent, type StyleInfo, submitConsent,
  uploadRecording, type Voice,
} from '@/features/voices/api';
import {RecorderPanel} from '@/features/voices/recorder-panel';
import {ApiError, type Job, pollJob} from '@/lib/api/client';

const SAMPLE_MAX_SECONDS = 30;
const CONSENT_MAX_SECONDS = 30;

function message(e: unknown): string {
  return e instanceof ApiError || e instanceof Error ? e.message : 'Something went wrong. Try again.';
}

/** Resolves when the job finishes; stops polling if the page goes away. */
function waitForJob(id: string, stops: React.RefObject<(() => void) | null>): Promise<Job> {
  return new Promise(resolve => {
    stops.current?.();
    stops.current = pollJob(id, job => {
      if (['succeeded', 'failed', 'cancelled'].includes(job.status)) resolve(job);
    });
  });
}

export function VoiceSetup() {
  const {id} = useParams<{id: string}>();
  const router = useRouter();
  const [voice, setVoice] = useState<Voice | null>(null);
  const [step, setStep] = useState<number | null>(null);
  const [loadError, setLoadError] = useState<string | null>(null);

  const show = useCallback((v: Voice) => {
    setVoice(v);
    setStep(s => s ?? (v.status === 'ready' ? 2 : v.status === 'verifying' ? 1 : 0));
  }, []);
  const fail = useCallback((e: unknown) => {
    setLoadError(e instanceof ApiError && e.status === 404 ? 'That voice doesn’t exist or was deleted.' : message(e));
  }, []);
  const load = useCallback(async () => {
    try {
      const v = await getVoice(id);
      show(v);
      return v;
    } catch (e) {
      fail(e);
      return null;
    }
  }, [id, show, fail]);
  useEffect(() => {
    let live = true;
    getVoice(id).then(v => live && show(v), e => live && fail(e));
    return () => {
      live = false;
    };
  }, [id, show, fail]);

  if (loadError) {
    return (
      <VStack gap={4} maxWidth={720}>
        <Banner status="error" title={loadError} collapsible={false} />
        <HStack><Button label="Back to voices" clickAction={() => router.push('/voices')} /></HStack>
      </VStack>
    );
  }
  if (!voice || step === null) return <Spinner size="md" aria-label="Loading" />;

  const hasNatural = voice.styles.some(s => s.style === 'natural' && s.sample);
  return (
    <VStack gap={6} maxWidth={760}>
      <VStack gap={1}>
        <Text type="supporting" color="secondary">Create a voice</Text>
        <Heading level={1}>{voice.name}</Heading>
      </VStack>
      <Stepper activeStep={step} label="Steps to create a voice"
               onStepClick={i => (i === 0 || (i === 1 && hasNatural) || (i === 2 && voice.status === 'ready')) && setStep(i)}>
        <Step step={0} label="Record" />
        <Step step={1} label="Prove it’s you" isDisabled={!hasNatural} />
        <Step step={2} label="Done" isDisabled={voice.status !== 'ready'} />
      </Stepper>
      {step === 0 && <RecordStep voice={voice} reload={load} onNext={() => setStep(1)} />}
      {step === 1 && <ConsentStep voice={voice} reload={load} onPassed={() => setStep(2)} />}
      {step === 2 && <DoneStep voice={voice} />}
    </VStack>
  );
}

function RecordStep({voice, reload, onNext}: {voice: Voice; reload: () => Promise<Voice | null>; onNext: () => void}) {
  const firstMissing = voice.styles.find(s => !s.sample)?.style ?? 'natural';
  const [style, setStyle] = useState<StyleInfo['style']>(firstMissing);
  const [busy, setBusy] = useState(false);
  const [result, setResult] = useState<{ok: boolean; text: string} | null>(null);
  const stops = useRef<(() => void) | null>(null);
  useEffect(() => () => stops.current?.(), []);

  const current = voice.styles.find(s => s.style === style)!;
  const hasNatural = voice.styles.some(s => s.style === 'natural' && s.sample);

  const use = async (blob: Blob) => {
    setBusy(true);
    setResult(null);
    try {
      const job = await waitForJob((await attachSample(voice.id, style, await uploadRecording(blob, 'sample'))).id, stops);
      const fresh = await reload();
      if (job.status === 'succeeded') {
        setResult({ok: true, text: `${STYLE_NAMES[style]} saved.`});
        const next = fresh?.styles.find(s => !s.sample)?.style;
        if (next) setStyle(next);
      } else {
        setResult({ok: false, text: job.error_message ?? 'That recording didn’t pass the check. Try again.'});
      }
    } catch (e) {
      setResult({ok: false, text: message(e)});
    } finally {
      setBusy(false);
    }
  };

  return (
    <VStack gap={6}>
      <Text color="secondary">
        Record each passage in a quiet room, in the style named. Natural is required; the others are optional,
        and lines in a style you skip use Natural instead.
      </Text>
      <List hasDividers header={<Heading level={2}>Styles</Heading>}>
        {voice.styles.map(s => (
          <ListItem
            key={s.style}
            label={STYLE_NAMES[s.style]}
            isSelected={s.style === style}
            onClick={() => !busy && (setStyle(s.style), setResult(null))}
            endContent={
              s.is_checking ? <Badge label="Checking" variant="info" />
                : s.sample ? <Badge label="Recorded" variant="success" />
                : s.is_required ? <Badge label="Required" variant="warning" />
                : <Text type="supporting" color="secondary">Optional</Text>
            }
          />
        ))}
      </List>

      <VStack gap={4} as="section" aria-label={`Record ${STYLE_NAMES[style]}`}>
        <Heading level={2}>{STYLE_NAMES[style]}: read this aloud</Heading>
        <Text type="large" as="p" textWrap="pretty">{current.passage}</Text>
        {current.sample && (
          <VStack gap={1}>
            <Text type="supporting" color="secondary">Saved recording. Record again to replace it.</Text>
            <audio controls src={current.sample.audio_url} aria-label={`Saved ${STYLE_NAMES[style]} recording`}>
              <track kind="captions" />
            </audio>
          </VStack>
        )}
        <RecorderPanel key={style} label={`${STYLE_NAMES[style]} recording`} maxSeconds={SAMPLE_MAX_SECONDS}
                       useLabel={busy ? 'Checking…' : 'Use this recording'} isBusy={busy} onUse={use} />
        {result && <Banner status={result.ok ? 'success' : 'error'} title={result.text} collapsible={false} />}
      </VStack>

      <HStack gap={3}>
        <Button label="Next: prove it’s you" variant="primary" isDisabled={!hasNatural || busy} clickAction={onNext} />
      </HStack>
    </VStack>
  );
}

function ConsentStep({voice, reload, onPassed}: {voice: Voice; reload: () => Promise<Voice | null>; onPassed: () => void}) {
  const [phrase, setPhrase] = useState<ConsentPhrase | null>(null);
  const [left, setLeft] = useState(0);
  const [busy, setBusy] = useState(voice.status === 'verifying');
  const [error, setError] = useState<string | null>(voice.status === 'rejected' ? voice.reject_message ?? null : null);
  const stops = useRef<(() => void) | null>(null);
  useEffect(() => () => stops.current?.(), []);

  // A check already running (page reloaded mid-check): wait for it.
  useEffect(() => {
    if (voice.status !== 'verifying') return;
    const t = setInterval(async () => {
      const v = await reload();
      if (v && v.status !== 'verifying') {
        clearInterval(t);
        setBusy(false);
        if (v.status === 'ready') onPassed();
        else setError(v.reject_message ?? 'That didn’t pass. Try a new phrase.');
      }
    }, 2000);
    return () => clearInterval(t);
  }, [voice.status, reload, onPassed]);

  useEffect(() => {
    if (!phrase) return;
    const until = Date.now() + phrase.seconds_left * 1000;
    const tick = () => setLeft(Math.max(0, Math.ceil((until - Date.now()) / 1000)));
    tick();
    const t = setInterval(tick, 250);
    return () => clearInterval(t);
  }, [phrase]);

  const ask = async () => {
    setError(null);
    try {
      setPhrase(await startConsent(voice.id));
    } catch (e) {
      setError(message(e));
    }
  };

  const send = async (blob: Blob) => {
    if (!phrase) return;
    setBusy(true);
    setError(null);
    try {
      const upload = await uploadRecording(blob, 'consent');
      const job = await waitForJob((await submitConsent(voice.id, phrase.id, upload)).id, stops);
      const v = await reload();
      setPhrase(null);
      if (job.status === 'succeeded' && v?.status === 'ready') onPassed();
      else setError(v?.reject_message ?? job.error_message ?? 'That didn’t pass. Try a new phrase.');
    } catch (e) {
      setPhrase(null);
      setError(message(e));
    } finally {
      setBusy(false);
    }
  };

  const locked = voice.locked_until ? new Date(voice.locked_until) : null;
  const isLocked = locked !== null && locked > new Date();
  const expired = phrase !== null && left === 0 && !busy;

  return (
    <VStack gap={5}>
      <Text color="secondary">
        To show this voice is yours, read a short phrase aloud now. It changes every time and lasts two minutes.
      </Text>
      <Text type="supporting" color="secondary">
        We keep this recording with your samples as proof of consent, and use them only to make your voice. Delete
        the voice from Voices at any time and the recordings are erased.
      </Text>
      {error && <Banner status="error" title={error} collapsible={false} />}
      {isLocked && (
        <Banner status="warning" collapsible={false} title="Too many tries"
                description={`You can try again at ${locked!.toLocaleTimeString([], {hour: 'numeric', minute: '2-digit'})}.`} />
      )}

      {busy ? (
        <HStack gap={3} vAlign="center" role="status">
          <Spinner size="sm" aria-label="Checking" />
          <Text>Checking it’s you…</Text>
        </HStack>
      ) : phrase && !expired ? (
        <VStack gap={4} as="section" aria-label="Your phrase">
          <Text type="display-2" as="p" textWrap="balance">{phrase.phrase}</Text>
          <Text hasTabularNumbers role="timer" aria-live="off">
            {Math.floor(left / 60)}:{String(left % 60).padStart(2, '0')} left
          </Text>
          <RecorderPanel label="Consent recording" maxSeconds={CONSENT_MAX_SECONDS} useLabel="Send" onUse={send} />
        </VStack>
      ) : (
        <VStack gap={3}>
          {expired && <Text role="status">Time ran out for that phrase. Ask for a new one.</Text>}
          <HStack>
            <Button label={phrase || error ? 'Show a new phrase' : 'Show my phrase'} variant="primary"
                    isDisabled={isLocked} clickAction={ask} />
          </HStack>
        </VStack>
      )}
    </VStack>
  );
}

function DoneStep({voice}: {voice: Voice}) {
  const router = useRouter();
  const natural = voice.styles.find(s => s.style === 'natural')?.sample;
  return (
    <VStack gap={4}>
      <Heading level={2}>Your voice is ready</Heading>
      {/* Section 13 ends by speaking one line in the new voice. Speech arrives in phase 3; until then, play the sample. */}
      {natural && (
        <VStack gap={1}>
          <Text color="secondary">Your natural recording:</Text>
          <audio controls src={natural.audio_url} aria-label="Your natural recording">
            <track kind="captions" />
          </audio>
        </VStack>
      )}
      <HStack gap={3} wrap="wrap">
        <Button label="Go to projects" variant="primary" clickAction={() => router.push('/projects')} />
        <Button label="Add more styles" clickAction={() => router.push('/voices')} />
      </HStack>
    </VStack>
  );
}
