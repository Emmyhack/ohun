'use client';
// Real waveforms from real audio only, and only on the open line (section 12). wavesurfer.js 8.
import {VStack} from '@astryxdesign/core/Stack';
import {useEffect, useRef} from 'react';
import WaveSurfer from 'wavesurfer.js';

/** Theme colours use light-dark(), which a canvas can't read: resolve them through the element first. */
function resolve(el: HTMLElement, cssVar: string, fallback: string): string {
  const before = el.style.color;
  el.style.color = `var(${cssVar})`;
  const value = getComputedStyle(el).color || fallback;
  el.style.color = before;
  return value;
}

export function Waveform({url}: {url: string}) {
  const box = useRef<HTMLElement>(null);
  useEffect(() => {
    const el = box.current;
    if (!el) return;
    const ws = WaveSurfer.create({
      container: el, url, height: 40, barWidth: 2, barGap: 1, barRadius: 1, interact: false, cursorWidth: 0,
      waveColor: resolve(el, '--color-text-secondary', 'gray'),
      progressColor: resolve(el, '--color-accent', 'black'),
    });
    return () => ws.destroy();
  }, [url]);
  // Decorative: the length and the play button carry the same information in words.
  return <VStack ref={box} width="100%" maxWidth={520} aria-hidden />;
}
