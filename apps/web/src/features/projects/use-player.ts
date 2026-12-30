'use client';
// Plays one line or the whole voiceover from the active takes, with each line's pause, and reports the word
// being spoken so the script can highlight it (section 12: the highlight follows the speech).
import {useCallback, useEffect, useRef, useState} from 'react';
import type {Line} from './api';

export type Playing = {lineId: string; wordIndex: number | null; elapsedMs: number} | null;

export function usePlayer(lines: Line[]) {
  const [playing, setPlaying] = useState<Playing>(null);
  const audio = useRef<HTMLAudioElement | null>(null);
  const frame = useRef(0);
  const timer = useRef<ReturnType<typeof setTimeout> | undefined>(undefined);
  const run = useRef(0);

  const stop = useCallback(() => {
    run.current++;
    cancelAnimationFrame(frame.current);
    clearTimeout(timer.current);
    audio.current?.pause();
    setPlaying(null);
  }, []);

  const play = useCallback((ids: string[]) => {
    stop();
    const token = run.current;
    const queue = ids.map(id => lines.find(l => l.id === id)).filter((l): l is Line => !!l?.active_take);
    const before = (k: number) => queue.slice(0, k).reduce((n, l) => n + l.active_take!.duration_ms + l.pause_after_ms, 0);
    const step = (k: number) => {
      if (token !== run.current) return;
      if (k >= queue.length) return setPlaying(null);
      const line = queue[k];
      const take = line.active_take!;
      const el = audio.current ?? (audio.current = new Audio());
      el.src = take.audio_url;
      const tick = () => {
        if (token !== run.current) return;
        const ms = el.currentTime * 1000;
        const word = take.words.find(w => ms >= w.start && ms < w.end) ?? take.words.filter(w => w.start <= ms).at(-1);
        setPlaying({lineId: line.id, wordIndex: word ? word.i : null, elapsedMs: before(k) + ms});
        frame.current = requestAnimationFrame(tick);
      };
      el.onended = () => {
        cancelAnimationFrame(frame.current);
        setPlaying(p => (p ? {...p, wordIndex: null} : p));
        timer.current = setTimeout(() => step(k + 1), k + 1 < queue.length ? line.pause_after_ms : 0);
      };
      el.play().then(() => (frame.current = requestAnimationFrame(tick)), () => setPlaying(null));
    };
    step(0);
  }, [lines, stop]);

  useEffect(() => stop, [stop]);
  return {playing, play, stop};
}
