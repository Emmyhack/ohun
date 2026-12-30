'use client';
// The script page, the main screen (section 12): a page of readable text, not a dashboard.
import {AlertDialog} from '@astryxdesign/core/AlertDialog';
import {Banner} from '@astryxdesign/core/Banner';
import {Button} from '@astryxdesign/core/Button';
import {Dialog} from '@astryxdesign/core/Dialog';
import {Divider} from '@astryxdesign/core/Divider';
import {Heading} from '@astryxdesign/core/Heading';
import {Link} from '@astryxdesign/core/Link';
import {Selector} from '@astryxdesign/core/Selector';
import {Spinner} from '@astryxdesign/core/Spinner';
import {HStack, VStack} from '@astryxdesign/core/Stack';
import {Text} from '@astryxdesign/core/Text';
import {TextArea} from '@astryxdesign/core/TextArea';
import {TextInput} from '@astryxdesign/core/TextInput';
import {useParams, useRouter} from 'next/navigation';
import {useCallback, useEffect, useRef, useState, useSyncExternalStore} from 'react';
import {
  addPronunciation, clock, deleteProject, getCredits, getProject, makeVoiceover, patchProject, type Project, putScript,
} from '@/features/projects/api';
import {LineRow} from '@/features/projects/line-row';
import {usePlayer} from '@/features/projects/use-player';
import type {Voice} from '@/features/voices/api';
import {api, ApiError} from '@/lib/api/client';

function message(e: unknown, fallback = 'Something went wrong. Try again.'): string {
  return e instanceof ApiError ? e.message : fallback;
}

function useOnline(): boolean {
  return useSyncExternalStore(
    cb => {
      window.addEventListener('online', cb);
      window.addEventListener('offline', cb);
      return () => {
        window.removeEventListener('online', cb);
        window.removeEventListener('offline', cb);
      };
    },
    () => navigator.onLine,
    () => true,
  );
}

function isTyping(el: EventTarget | null): boolean {
  return el instanceof HTMLElement && (el.isContentEditable || ['INPUT', 'TEXTAREA', 'SELECT'].includes(el.tagName));
}

export function ScriptPage() {
  const {id} = useParams<{id: string}>();
  const router = useRouter();
  const online = useOnline();
  const [project, setProject] = useState<Project | null>(null);
  const [voices, setVoices] = useState<Voice[]>([]);
  const [error, setError] = useState<string | null>(null);
  const [notFound, setNotFound] = useState(false);
  const [title, setTitle] = useState('');
  const [openId, setOpenId] = useState<string | null>(null);
  const [newLine, setNewLine] = useState('');
  const [confirm, setConfirm] = useState<{balance: number} | null>(null);
  const [isMaking, setIsMaking] = useState(false);
  const [announce, setAnnounce] = useState('');
  const [pronounce, setPronounce] = useState<{term: string; sayAs: string; error?: string} | null>(null);
  const [isDeleteOpen, setIsDeleteOpen] = useState(false);
  const remakeOpen = useRef<(() => Promise<void>) | null>(null);
  const wasBusy = useRef(false);
  const player = usePlayer(project?.lines ?? []);

  const apply = useCallback((p: Project) => {
    const busyNow = p.lines.some(l => l.pending_job);
    if (wasBusy.current && !busyNow) {  // everything that was being made has finished
      const failed = p.lines.filter(l => l.last_error).length;
      setAnnounce(failed ? `${failed} ${failed === 1 ? 'line' : 'lines'} didn’t work. Your credit was returned.`
        : 'Voiceover ready');
    }
    wasBusy.current = busyNow;
    setProject(p);
    setTitle(t => t || p.title);
  }, []);
  const reload = useCallback(async () => {
    try {
      apply(await getProject(id));
    } catch (e) {
      if (e instanceof ApiError && e.status === 404) setNotFound(true);
      else setError(message(e));
    }
  }, [id, apply]);

  useEffect(() => {
    let live = true;
    getProject(id).then(p => live && apply(p), e => {
      if (!live) return;
      if (e instanceof ApiError && e.status === 404) setNotFound(true);
      else setError(message(e));
    });
    api<Voice[]>('/v1/voices').then(v => live && setVoices(v), () => undefined);
    return () => {
      live = false;
    };
  }, [id, apply]);

  // While lines are being made, check every 1.5 seconds (paused while the tab is hidden).
  const busyCount = project?.lines.filter(l => l.pending_job).length ?? 0;
  useEffect(() => {
    if (!busyCount) return;
    const t = setInterval(() => document.visibilityState === 'visible' && void reload(), 1500);
    return () => clearInterval(t);
  }, [busyCount, reload]);


  // Keys (section 12): Space plays when the cursor is not in text, Ctrl or Command with Enter remakes the line,
  // arrows move between lines.
  useEffect(() => {
    const onKey = (e: KeyboardEvent) => {
      if (!project) return;
      if ((e.metaKey || e.ctrlKey) && e.key === 'Enter' && remakeOpen.current) {
        e.preventDefault();
        void remakeOpen.current();
        return;
      }
      if (isTyping(e.target) || e.target instanceof HTMLButtonElement) return;
      if (e.key === ' ') {
        e.preventDefault();
        if (player.playing) player.stop();
        else {
          const from = Math.max(0, project.lines.findIndex(l => l.id === openId));
          player.play(project.lines.slice(from).map(l => l.id));
        }
      }
      if (e.key === 'ArrowDown' || e.key === 'ArrowUp') {
        const i = project.lines.findIndex(l => l.id === openId);
        const next = project.lines[Math.min(project.lines.length - 1, Math.max(0, i + (e.key === 'ArrowDown' ? 1 : -1)))];
        if (next) {
          e.preventDefault();
          setOpenId(next.id);
          document.querySelector<HTMLElement>(`[data-line-id="${next.id}"]`)?.focus();
        }
      }
    };
    window.addEventListener('keydown', onKey);
    return () => window.removeEventListener('keydown', onKey);
  }, [project, openId, player]);

  if (notFound) {
    return (
      <VStack gap={4} maxWidth={720}>
        <Banner status="error" title="That project doesn’t exist or was deleted." collapsible={false} />
        <HStack><Button label="Back to projects" clickAction={() => router.push('/projects')} /></HStack>
      </VStack>
    );
  }
  if (!project) return <Spinner size="md" aria-label="Loading" />;

  const readyVoices = voices.filter(v => v.status === 'ready');
  const voiceOptions = readyVoices.map(v => ({value: v.id, label: v.name}));
  if (project.voice_id && project.voice_name && !readyVoices.some(v => v.id === project.voice_id)) {
    voiceOptions.push({value: project.voice_id, label: `${project.voice_name} (not ready)`});
  }
  const script = project.lines.map(l => l.text).join('\n');
  const elapsed = player.playing?.elapsedMs ?? 0;

  const saveTitle = async () => {
    const t = title.trim();
    if (!t || t === project.title) return setTitle(project.title);
    try {
      apply(await patchProject(project.id, {title: t}));
    } catch (e) {
      setError(message(e));
    }
  };

  const addLine = async () => {
    const t = newLine.trim();
    if (!t) return;
    try {
      apply(await putScript(project.id, script ? `${script}\n${t}` : t));
      setNewLine('');
      setError(null);
    } catch (e) {
      setError(message(e));
    }
  };

  const askToMake = async () => {
    setError(null);
    try {
      setConfirm({balance: (await getCredits()).balance_ms});
    } catch (e) {
      setError(message(e));
    }
  };

  const make = async () => {
    setIsMaking(true);
    try {
      await makeVoiceover(project.id);
      setConfirm(null);
      await reload();
    } catch (e) {
      setConfirm(null);
      setError(message(e));
    } finally {
      setIsMaking(false);
    }
  };

  const savePronunciation = async () => {
    if (!pronounce) return;
    try {
      await addPronunciation(pronounce.term, pronounce.sayAs);
      setPronounce(null);
      setAnnounce(`Saved. Remake lines with “${pronounce.term}” to hear it.`);
    } catch (e) {
      setPronounce({...pronounce, error: message(e)});
    }
  };

  return (
    <VStack gap={5} maxWidth={960}>
      {!online && <Banner status="warning" title="You’re offline" description="Changes can’t be saved until you’re back online." collapsible={false} />}
      {error && <Banner status="error" title={error} collapsible={false} isDismissable onDismiss={() => setError(null)} />}

      <HStack gap={4} wrap="wrap" vAlign="end" justify="between">
        <TextInput label="Title" isLabelHidden value={title} onChange={setTitle} onEnter={saveTitle} size="lg" width="min(100%, 420px)"
                   onKeyDown={e => e.key === 'Escape' && setTitle(project.title)} />
        <HStack gap={3} vAlign="center" wrap="wrap">
          <Selector label="Voice" options={voiceOptions} value={project.voice_id ?? undefined} placeholder="Choose a voice"
                    emptyText="No voices are ready yet"
                    changeAction={async v => {
                      if (v) apply(await patchProject(project.id, {voice_id: v}));
                    }} />
          <Button label="Delete project" variant="ghost" clickAction={() => setIsDeleteOpen(true)}>Delete</Button>
        </HStack>
      </HStack>
      {title !== project.title && title.trim() && (
        <HStack gap={2}><Button label="Save title" size="sm" clickAction={saveTitle} /></HStack>
      )}

      {!project.voice_ready && (
        <Banner status="info" collapsible={false}
                title={readyVoices.length ? 'Choose a voice to make audio' : 'You need a voice first'}
                description={readyVoices.length ? undefined : 'Create one in Voices. It takes about five minutes.'}
                endContent={readyVoices.length ? undefined : <Link href="/voices">Create a voice</Link>} />
      )}

      {project.lines.length === 0 ? (
        <ScriptEntry onSubmit={async text => {
          try {
            apply(await putScript(project.id, text));
            setError(null);
          } catch (e) {
            setError(message(e));
          }
        }} />
      ) : (
        <VStack gap={0} as="section" aria-label="Script">
          {project.lines.map((line, k) => (
            <VStack key={line.id} gap={0}>
              {k > 0 && <Divider />}
              <LineRow
                line={line}
                number={k + 1}
                isOpen={openId === line.id}
                playing={player.playing}
                onOpen={() => setOpenId(line.id)}
                onChanged={reload}
                onPlay={() => player.play([line.id])}
                onStop={player.stop}
                onPronounce={term => setPronounce({term, sayAs: ''})}
                registerRemake={fn => {
                  if (openId === line.id) remakeOpen.current = fn;
                }}
              />
            </VStack>
          ))}
          <Divider />
          <VStack paddingBlock={3}>
            <TextInput label="Add a line" isLabelHidden value={newLine} onChange={setNewLine} onEnter={addLine}
                       placeholder="Paste or write the next line" />
          </VStack>
        </VStack>
      )}

      {project.lines.length > 0 && (
        <HStack gap={4} wrap="wrap" vAlign="center" justify="between" paddingBlock={3} paddingInline={4}
                style={{position: 'sticky', bottom: 0, background: 'var(--color-background-body)', zIndex: 1,
                        borderTop: '1px solid var(--color-border)'}}>
          <HStack gap={3} vAlign="center" justify="between" style={{flex: '1 1 auto'}}>
            <Button label={player.playing ? 'Stop' : 'Play all'} isDisabled={!project.duration_ms}
                    clickAction={() => (player.playing ? player.stop() : player.play(project.lines.map(l => l.id)))} />
            <Text hasTabularNumbers color="secondary">{clock(elapsed)} of {clock(project.duration_ms)}</Text>
          </HStack>
          <Text role="status" aria-live="polite">
            {busyCount ? `Making ${busyCount} ${busyCount === 1 ? 'line' : 'lines'}…` : announce}
          </Text>
          <Button label="Make voiceover" variant="primary"
                  isDisabled={!project.voice_ready || project.lines_to_make === 0 || busyCount > 0}
                  clickAction={askToMake} />
        </HStack>
      )}

      <AlertDialog
        isOpen={confirm !== null}
        onOpenChange={open => !open && setConfirm(null)}
        title={`Make ${project.lines_to_make} ${project.lines_to_make === 1 ? 'line' : 'lines'}?`}
        description={confirm && confirm.balance < project.cost_ms
          ? `This needs up to ${clock(project.cost_ms)} of credit and you have ${clock(confirm.balance)}. Make fewer lines or add credit.`
          : `This holds up to ${clock(project.cost_ms)} of credit. You’re charged for the real length, and anything unused comes back. You have ${clock(confirm?.balance ?? 0)}.`}
        actionLabel="Make voiceover"
        actionVariant="primary"
        onAction={make}
        isActionLoading={isMaking}
      />

      <AlertDialog
        isOpen={isDeleteOpen}
        onOpenChange={setIsDeleteOpen}
        title={`Delete “${project.title}”?`}
        description="The script and all of its audio are erased. This can’t be undone."
        actionLabel="Delete project"
        onAction={async () => {
          await deleteProject(project.id);
          router.push('/projects');
        }}
      />

      <Dialog isOpen={pronounce !== null} onOpenChange={open => !open && setPronounce(null)} purpose="form" padding={5}>
        {pronounce && (
          <VStack gap={4}>
            <Heading level={2}>Set pronunciation</Heading>
            <Text color="secondary">Write “{pronounce.term}” the way it sounds. It applies to every project.</Text>
            <TextInput label="Say it as" value={pronounce.sayAs} onChange={v => setPronounce({...pronounce, sayAs: v})}
                       onEnter={savePronunciation} description="For example: Ohun → oh-hoon" />
            {pronounce.error && <Text role="alert">{pronounce.error}</Text>}
            <HStack gap={3} justify="end">
              <Button label="Cancel" clickAction={() => setPronounce(null)} />
              <Button label="Save" variant="primary" isDisabled={!pronounce.sayAs.trim()} clickAction={savePronunciation} />
            </HStack>
          </VStack>
        )}
      </Dialog>
    </VStack>
  );
}

function ScriptEntry({onSubmit}: {onSubmit: (text: string) => Promise<void>}) {
  const [text, setText] = useState('');
  return (
    <VStack gap={3} as="section" aria-label="Write the script">
      <TextArea label="Script" value={text} onChange={setText} rows={12}
                placeholder="Paste or write your script. Each sentence becomes a line you can style and remake on its own." />
      <HStack>
        <Button label="Split into lines" variant="primary" isDisabled={!text.trim()} clickAction={() => onSubmit(text)} />
      </HStack>
    </VStack>
  );
}
