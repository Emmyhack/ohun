'use client';
import {api, type Job} from '@/lib/api/client';
import type {components} from '@/lib/api/schema';

export type Project = components['schemas']['Project'];
export type ProjectSummary = components['schemas']['ProjectSummary'];
export type Line = components['schemas']['Line'];
export type Take = components['schemas']['Take'];
export type Pronunciation = components['schemas']['Pronunciation'];
export type Style = Line['style'];

export const PAUSES: {value: string; label: string}[] = [
  {value: '0', label: 'None'}, {value: '250', label: 'Short'}, {value: '600', label: 'Medium'},
  {value: '1200', label: 'Long'}, {value: '2500', label: 'Very long'},
];

export function pauseLabel(ms: number): string {
  return PAUSES.find(p => Number(p.value) === ms)?.label ?? `${(ms / 1000).toFixed(1)} s`;
}

export function clock(ms: number): string {
  const s = Math.round(ms / 1000);
  return `${Math.floor(s / 60)}:${String(s % 60).padStart(2, '0')}`;
}

export const getProject = (id: string) => api<Project>(`/v1/projects/${id}`);
export const listProjects = () => api<ProjectSummary[]>('/v1/projects');
export const createProject = (voiceId: string | null) =>
  api<Project>('/v1/projects', {method: 'POST', body: JSON.stringify({voice_id: voiceId})});
export const patchProject = (id: string, body: {title?: string; voice_id?: string | null}) =>
  api<Project>(`/v1/projects/${id}`, {method: 'PATCH', body: JSON.stringify(body)});
export const deleteProject = (id: string) => api<void>(`/v1/projects/${id}`, {method: 'DELETE'});
export const putScript = (id: string, script: string) =>
  api<Project>(`/v1/projects/${id}/script`, {method: 'PUT', body: JSON.stringify({script})});
export const patchLine = (id: string, body: {text?: string; style?: Style; pause_after_ms?: number; active_take_id?: string}) =>
  api<Line>(`/v1/segments/${id}`, {method: 'PATCH', body: JSON.stringify(body)});
export const remakeLine = (id: string) =>
  api<Job>(`/v1/segments/${id}/takes`, {method: 'POST', idempotencyKey: crypto.randomUUID()});
export const makeVoiceover = (id: string) =>
  api<{jobs: Job[]}>(`/v1/projects/${id}/generate`, {method: 'POST', idempotencyKey: crypto.randomUUID()});
export const getCredits = () => api<{balance_ms: number}>('/v1/credits');

export const listPronunciations = () => api<Pronunciation[]>('/v1/pronunciations');
export const addPronunciation = (term: string, say_as: string) =>
  api<Pronunciation>('/v1/pronunciations', {method: 'POST', body: JSON.stringify({term, say_as})});
export const deletePronunciation = (id: string) => api<void>(`/v1/pronunciations/${id}`, {method: 'DELETE'});
