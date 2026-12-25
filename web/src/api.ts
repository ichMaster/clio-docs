/** A request that did not succeed. `code` is from ACCESS.md §Errors, or `no_answer`. */
export class ApiFailure extends Error {
  constructor(
    readonly code: string,
    /** Seconds until the next sign-in attempt, only with `too_many_attempts`. */
    readonly retryAfter?: number,
  ) {
    super(code);
  }
}

export interface Device {
  id: number;
  device_name: string;
  created_at: string;
  last_used_at: string;
  current: boolean;
}

async function request(method: string, path: string, body?: unknown): Promise<unknown> {
  let response: Response;
  let answer: unknown;
  try {
    response = await fetch(path, {
      method,
      headers: body === undefined ? {} : { 'Content-Type': 'application/json' },
      body: body === undefined ? null : JSON.stringify(body),
    });
    answer = response.status === 204 ? undefined : await response.json();
  } catch {
    // No connection, or the reverse proxy answered instead of the service.
    throw new ApiFailure('no_answer');
  }
  if (response.ok) return answer;
  const { code, retry_after } = answer as { code?: string; retry_after?: number };
  throw new ApiFailure(code ?? 'no_answer', retry_after);
}

export const api = {
  signIn: (password: string) => request('POST', '/api/login', { password }),
  checkSession: () => request('GET', '/api/session'),
  signOutEverywhere: () => request('POST', '/api/logout-all'),
  devices: () => request('GET', '/api/sessions') as Promise<Device[]>,
  signOutDevice: (id: number) => request('DELETE', `/api/sessions/${id}`),
};
