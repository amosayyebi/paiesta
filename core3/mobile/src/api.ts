import { Capacitor, CapacitorHttp } from '@capacitor/core';

export type User = { id: string; username: string };
export type Space = { id: string; name: string; owner_id: string };
export type Role = { id: string; label: string };
export type Message = { id: number; run_id: string; author: string; kind: 'user' | 'assistant'; content: string; status: string; created: number };
export type Detail = { workspace: Space; members: User[]; messages: Message[]; active: { id: string; status: string; user_id: string; model: string } | null };
export type Catalog = { models: string[]; roles: Role[] };
export type Session = { token: string; user: User; origin: string };

export class ApiError extends Error {
  status: number;
  constructor(status: number, message: string) { super(message); this.status = status; }
}

export function serverOrigin(value: string, native: boolean): string {
  if (!value.trim() && !native) return '';
  let parsed: URL;
  try { parsed = new URL(value.trim()); }
  catch { throw new Error('Enter your Paiesta server URL, starting with https://.'); }
  if (parsed.protocol !== 'https:' || parsed.username || parsed.password || parsed.pathname !== '/' || parsed.search || parsed.hash) {
    throw new Error('Use the HTTPS server address only, without a path or credentials.');
  }
  return parsed.origin;
}

export const workspacePath = (space: string, action = '') => `/api/workspaces/${encodeURIComponent(space)}${action ? `/${action}` : ''}`;

export async function request<T>(origin: string, path: string, token?: string, body?: object): Promise<T> {
  const headers: Record<string, string> = { Accept: 'application/json' };
  if (token) headers.Authorization = `Bearer ${token}`;
  if (body !== undefined) headers['Content-Type'] = 'application/json';
  const method = body === undefined ? 'GET' : 'POST';
  let status: number;
  let result: unknown;
  try {
    if (Capacitor.isNativePlatform()) {
      if (!origin) throw new Error('A remote server is required');
      const response = await CapacitorHttp.request({ url: origin + path, method, headers, data: body, responseType: 'json', connectTimeout: 12000, readTimeout: 20000, disableRedirects: true });
      status = response.status;
      result = response.data;
      if (typeof result === 'string') { try { result = JSON.parse(result); } catch { result = null; } }
    } else {
      const response = await fetch(origin + path, { method, headers, body: body === undefined ? undefined : JSON.stringify(body), cache: 'no-store', redirect: 'error', credentials: 'omit', signal: AbortSignal.timeout(20000) });
      status = response.status;
      result = await response.json().catch(() => null);
    }
  } catch {
    throw new ApiError(0, 'Could not reach your server. Check your connection and server address.');
  }
  if (status < 200 || status >= 300) {
    const message = result && typeof result === 'object' && 'error' in result && typeof result.error === 'string' ? result.error : `Server returned ${status}.`;
    throw new ApiError(status, message);
  }
  if (!result || typeof result !== 'object') throw new ApiError(502, 'The server did not return a Paiesta response.');
  return result as T;
}

export function api(session: Session) {
  const get = <T,>(path: string, body?: object) => request<T>(session.origin, path, session.token, body);
  return {
    catalog: () => get<Catalog>('/api/models'),
    spaces: () => get<{ workspaces: Space[] }>('/api/workspaces'),
    create: (name: string) => get<{ workspace: Space }>('/api/workspaces', { name }),
    detail: (id: string) => get<Detail>(workspacePath(id)),
    send: (id: string, prompt: string, model: string, roles: string[]) => get<Detail>(workspacePath(id, 'send'), { prompt, model, roles }),
    cancel: (id: string, run_id: string) => get<Detail>(workspacePath(id, 'cancel'), { run_id }),
    logout: () => get<{ ok: boolean }>('/api/logout', {}),
  };
}
