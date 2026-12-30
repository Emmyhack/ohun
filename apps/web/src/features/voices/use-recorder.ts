'use client';
// Browser recording for voice samples and the consent check (sections 8 and 13).
// Echo cancellation, noise suppression and automatic gain are off: they damage the voice.
import {useCallback, useEffect, useRef, useState} from 'react';

export type RecorderState = 'idle' | 'asking' | 'recording' | 'recorded';
export type Recording = {blob: Blob; url: string; seconds: number};

const LEVEL_WINDOW_MS = 1500;

/** Chrome, Firefox and Edge record WebM with Opus; Safari records MP4 with AAC. */
function pickMimeType(): string {
  for (const t of ['audio/webm;codecs=opus', 'audio/webm', 'audio/mp4;codecs=mp4a.40.2', 'audio/mp4', 'audio/ogg;codecs=opus']) {
    if (typeof MediaRecorder !== 'undefined' && MediaRecorder.isTypeSupported(t)) return t;
  }
  return '';
}

function explain(e: unknown): string {
  const name = e instanceof DOMException ? e.name : '';
  if (name === 'NotAllowedError' || name === 'SecurityError')
    return 'The microphone is blocked. Allow it in your browser’s address bar, then try again.';
  if (name === 'NotFoundError' || name === 'OverconstrainedError')
    return 'No microphone found. Plug one in or use a phone, then try again.';
  if (name === 'NotReadableError')
    return 'Another app is using the microphone, maybe a call. Close it, then try again.';
  return 'The microphone could not start. Try again.';
}

export function useRecorder({maxSeconds}: {maxSeconds: number}) {
  const [state, setState] = useState<RecorderState>('idle');
  const [error, setError] = useState<string | null>(null);
  const [level, setLevel] = useState(0); // 0..1 peak, for the meter
  const [advice, setAdvice] = useState<string | null>(null);
  const [seconds, setSeconds] = useState(0);
  const [recording, setRecording] = useState<Recording | null>(null);

  const stream = useRef<MediaStream | null>(null);
  const recorder = useRef<MediaRecorder | null>(null);
  const context = useRef<AudioContext | null>(null);
  const frame = useRef<number>(0);
  const started = useRef(0);
  const interrupted = useRef<string | null>(null);

  const release = useCallback(() => {
    cancelAnimationFrame(frame.current);
    stream.current?.getTracks().forEach(t => t.stop());
    stream.current = null;
    void context.current?.close().catch(() => undefined);
    context.current = null;
    setLevel(0);
  }, []);

  const stop = useCallback(() => {
    if (recorder.current?.state === 'recording') recorder.current.stop();
  }, []);

  const discard = useCallback(() => {
    setRecording(prev => {
      if (prev) URL.revokeObjectURL(prev.url);
      return null;
    });
    setSeconds(0);
    setAdvice(null);
    setError(null);
    setState('idle');
  }, []);

  const start = useCallback(async () => {
    discard();
    setState('asking');
    interrupted.current = null;
    if (!navigator.mediaDevices?.getUserMedia || typeof MediaRecorder === 'undefined') {
      setError('This browser can’t record audio. Use a recent Chrome, Safari, Edge or Firefox.');
      setState('idle');
      return;
    }
    try {
      stream.current = await navigator.mediaDevices.getUserMedia({
        audio: {echoCancellation: false, noiseSuppression: false, autoGainControl: false, channelCount: 1},
      });
    } catch (e) {
      setError(explain(e));
      setState('idle');
      return;
    }
    const track = stream.current.getAudioTracks()[0];
    // A call or another app taking the microphone ends or mutes the track.
    const onLost = () => {
      interrupted.current = 'Recording stopped: the microphone was taken, maybe by a call. Record it again.';
      stop();
    };
    track.addEventListener('ended', onLost);
    track.addEventListener('mute', onLost);

    const mimeType = pickMimeType();
    const rec = new MediaRecorder(stream.current, mimeType ? {mimeType, audioBitsPerSecond: 128_000} : undefined);
    const chunks: Blob[] = [];
    rec.ondataavailable = e => e.data.size && chunks.push(e.data);
    rec.onstop = () => {
      const took = (performance.now() - started.current) / 1000;
      release();
      if (interrupted.current) {
        setError(interrupted.current);
        setState('idle');
        return;
      }
      const blob = new Blob(chunks, {type: (rec.mimeType || mimeType || 'audio/webm').split(';')[0]});
      setRecording({blob, url: URL.createObjectURL(blob), seconds: took});
      setState('recorded');
    };
    recorder.current = rec;

    // Level meter and plain advice from the last 1.5 seconds of peaks.
    const ctx = new AudioContext();
    context.current = ctx;
    ctx.addEventListener('statechange', () => {
      if (ctx.state === 'interrupted' as AudioContextState) onLost(); // Safari, when a call comes in
    });
    const analyser = ctx.createAnalyser();
    analyser.fftSize = 2048;
    ctx.createMediaStreamSource(stream.current).connect(analyser);
    const buf = new Float32Array(analyser.fftSize);
    const peaks: {t: number; p: number}[] = [];
    const tick = () => {
      analyser.getFloatTimeDomainData(buf);
      let p = 0;
      for (const v of buf) p = Math.max(p, Math.abs(v));
      const now = performance.now();
      peaks.push({t: now, p});
      while (peaks.length && peaks[0].t < now - LEVEL_WINDOW_MS) peaks.shift();
      const recent = Math.max(...peaks.map(x => x.p));
      setLevel(p);
      const elapsed = (now - started.current) / 1000;
      setSeconds(elapsed);
      if (elapsed > 1) {
        setAdvice(recent >= 0.98 ? 'Too loud. Move a little further from the mic.'
          : recent < 0.06 ? 'A bit closer to the mic.'
          : 'Sounds good.');
      }
      if (elapsed >= maxSeconds) stop();
      else frame.current = requestAnimationFrame(tick);
    };
    started.current = performance.now();
    rec.start(250);
    setState('recording');
    frame.current = requestAnimationFrame(tick);
  }, [discard, maxSeconds, release, stop]);

  useEffect(() => () => {
    if (recorder.current?.state === 'recording') {
      recorder.current.onstop = null;
      recorder.current.stop();
    }
    release();
  }, [release]);

  useEffect(() => () => {
    if (recording) URL.revokeObjectURL(recording.url);
  }, [recording]);

  return {state, error, level, advice, seconds, recording, start, stop, discard};
}
