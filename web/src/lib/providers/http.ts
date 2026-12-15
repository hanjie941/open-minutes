export class ProviderError extends Error {
  override name = "ProviderError";
  constructor(
    message: string,
    readonly status: number | null,
    readonly retryable: boolean,
  ) {
    super(message);
  }
}

function errorMessage(body: unknown): string | null {
  if (!body || typeof body !== "object") return null;
  const err = (body as { error?: unknown }).error;
  if (typeof err === "string") return err;
  if (err && typeof err === "object" && typeof (err as { message?: unknown }).message === "string") {
    return (err as { message: string }).message;
  }
  return null;
}

/** POSTs and returns parsed JSON; maps failures onto ProviderError with retryability. */
export async function postJson(
  provider: string,
  url: string,
  init: RequestInit,
  networkErrorHint?: string,
): Promise<unknown> {
  let res: Response;
  try {
    res = await fetch(url, { method: "POST", referrerPolicy: "no-referrer", ...init });
  } catch (err) {
    if ((err as Error).name === "AbortError") throw err;
    const hint = networkErrorHint ? ` ${networkErrorHint}` : "";
    throw new ProviderError(`${provider}: request failed (${(err as Error).message}).${hint}`, null, true);
  }
  const text = await res.text();
  let body: unknown = null;
  try {
    body = text ? JSON.parse(text) : null;
  } catch {
    body = null;
  }
  if (!res.ok) {
    const detail = errorMessage(body) ?? (text.slice(0, 300) || res.statusText);
    throw new ProviderError(`${provider} ${res.status}: ${detail}`, res.status, res.status === 429 || res.status >= 500);
  }
  return body;
}

export interface RetryOptions {
  attempts?: number;
  baseDelayMs?: number;
  signal?: AbortSignal;
  onRetry?: (attempt: number, delayMs: number, error: Error) => void;
}

function sleep(ms: number, signal?: AbortSignal): Promise<void> {
  return new Promise((resolve, reject) => {
    const timer = setTimeout(resolve, ms);
    signal?.addEventListener(
      "abort",
      () => {
        clearTimeout(timer);
        reject(new DOMException("Aborted", "AbortError"));
      },
      { once: true },
    );
  });
}

/** Retries 429/5xx/network failures with exponential backoff (5 s, 10 s, ...). */
export async function withRetry<T>(fn: () => Promise<T>, opts: RetryOptions = {}): Promise<T> {
  const attempts = opts.attempts ?? 3;
  const base = opts.baseDelayMs ?? 5000;
  for (let attempt = 0; ; attempt++) {
    try {
      return await fn();
    } catch (err) {
      const retryable = err instanceof ProviderError && err.retryable;
      if (!retryable || attempt >= attempts - 1) throw err;
      const delay = base * 2 ** attempt;
      opts.onRetry?.(attempt + 1, delay, err);
      await sleep(delay, opts.signal);
    }
  }
}

/** Runs `tasks` with at most `limit` in flight; rejects on the first failure. */
export async function runPool<T>(tasks: (() => Promise<T>)[], limit: number): Promise<T[]> {
  const results = new Array<T>(tasks.length);
  let next = 0;
  const worker = async () => {
    while (next < tasks.length) {
      const i = next++;
      results[i] = await tasks[i]!();
    }
  };
  await Promise.all(Array.from({ length: Math.min(limit, tasks.length) }, worker));
  return results;
}
