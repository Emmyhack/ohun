'use client';
import {api, type Job} from '@/lib/api/client';
import type {components} from '@/lib/api/schema';

export type Voice = components['schemas']['Voice'];
export type StyleInfo = components['schemas']['StyleInfo'];
export type ConsentPhrase = components['schemas']['ConsentPhrase'];
type Upload = components['schemas']['Upload'];

export const STYLE_NAMES: Record<StyleInfo['style'], string> = {
  natural: 'Natural', calm: 'Calm', excited: 'Excited', story: 'Story', sales: 'Sales', serious: 'Serious',
};

/** Upload a recording to its signed link, then let the server check it (section 7). */
export async function uploadRecording(blob: Blob, purpose: 'sample' | 'consent'): Promise<string> {
  const up = await api<Upload>('/v1/uploads', {
    method: 'POST',
    body: JSON.stringify({purpose, bytes: blob.size, content_type: blob.type || 'audio/webm'}),
  });
  const put = await fetch(up.put_url!, {method: 'PUT', body: blob, headers: {'content-type': blob.type || 'audio/webm'}});
  if (!put.ok) throw new Error('The upload didn’t finish. Check your connection and try again.');
  await api<Upload>(`/v1/uploads/${up.id}/confirm`, {method: 'POST'});
  return up.id;
}

export const getVoice = (id: string) => api<Voice>(`/v1/voices/${id}`);

export const attachSample = (voiceId: string, style: StyleInfo['style'], uploadId: string) =>
  api<Job>(`/v1/voices/${voiceId}/samples/${style}`, {
    method: 'PUT', body: JSON.stringify({upload_id: uploadId}), idempotencyKey: crypto.randomUUID(),
  });

export const startConsent = (voiceId: string) => api<ConsentPhrase>(`/v1/voices/${voiceId}/consent`, {method: 'POST'});

export const submitConsent = (voiceId: string, consentId: string, uploadId: string) =>
  api<Job>(`/v1/voices/${voiceId}/consent/${consentId}/submit`, {
    method: 'POST', body: JSON.stringify({upload_id: uploadId}), idempotencyKey: crypto.randomUUID(),
  });
