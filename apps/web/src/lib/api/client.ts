'use client';
// Typed client for the FastAPI app. Types come from apps/api/openapi.json: run `npm run api:types`.
import type {components} from './schema';
import {authClient} from '@/lib/auth-client';

export type Job = components['schemas']['Job'];
export type Credits = components['schemas']['Credits'];
export type ApiErrorBody = {error: {code: string; message: string; field: string | null; request_id: string | null}};

export class ApiError extends Error {
  constructor(public status: number, public body: ApiErrorBody['error']) {
    super(body.message);
  }
}

const API_URL = process.env.NEXT_PUBLIC_API_URL ?? 'http://localhost:8000';
let cached: {token: string; until: number} | null = null;

async function token(): Promise<string> {
  if (cached && cached.until > Date.now() + 30_000) return cached.token;
  const {data, error} = await authClient.token();
  if (error || !data) throw new ApiError(401, {code: 'UNAUTHENTICATED', message: 'Please sign in.', field: null, request_id: null});
  const [, payload] = data.token.split('.');
  const exp = JSON.parse(atob(payload.replace(/-/g, '+').replace(/_/g, '/'))).exp as number;
  cached = {token: data.token, until: exp * 1000};
  return data.token;
}

export async function api<T>(path: string, init: RequestInit & {idempotencyKey?: string} = {}): Promise<T> {
  const headers = new Headers(init.headers);
  headers.set('authorization', `Bearer ${await token()}`);
  if (init.idempotencyKey) headers.set('idempotency-key', init.idempotencyKey);
  if (init.body) headers.set('content-type', 'application/json');
  const res = await fetch(`${API_URL}${path}`, {...init, headers});
  if (!res.ok) {
    const body = (await res.json().catch(() => null)) as ApiErrorBody | null;
    throw new ApiError(res.status, body?.error ?? {code: 'UNKNOWN', message: 'Something went wrong. Try again.', field: null, request_id: null});
  }
  if (res.status === 204) return undefined as T;
  return (await res.json()) as T;
}

/** Section 5: poll every second for 10 seconds, then every 3 seconds; pause while the tab is hidden. */
export function pollJob(id: string, onUpdate: (job: Job) => void): () => void {
  const started = Date.now();
  let timer: ReturnType<typeof setTimeout> | undefined;
  let stopped = false;
  const tick = async () => {
    if (stopped) return;
    if (document.visibilityState === 'hidden') return; // resumed by the visibility listener
    try {
      const job = await api<Job>(`/v1/jobs/${id}`);
      onUpdate(job);
      if (['succeeded', 'failed', 'cancelled'].includes(job.status)) return stop();
    } catch {
      // keep polling; a brief network drop should not end the wait
    }
    timer = setTimeout(tick, Date.now() - started < 10_000 ? 1000 : 3000);
  };
  const onVisible = () => {
    if (document.visibilityState === 'visible' && !stopped) {
      clearTimeout(timer);
      void tick();
    }
  };
  const stop = () => {
    stopped = true;
    clearTimeout(timer);
    document.removeEventListener('visibilitychange', onVisible);
  };
  document.addEventListener('visibilitychange', onVisible);
  void tick();
  return stop;
}
