import { ProviderError } from "./http";

const verified = new Set<string>();

// OpenAI's POST endpoints omit CORS headers on error responses, so the browser reports a bad key
// as an opaque network failure. GET /v1/models does send them, so check the key there first.
export async function verifyOpenAIKey(apiKey: string, signal?: AbortSignal): Promise<void> {
  if (verified.has(apiKey)) return;
  let res: Response;
  try {
    res = await fetch("https://api.openai.com/v1/models", {
      headers: { Authorization: `Bearer ${apiKey}` },
      referrerPolicy: "no-referrer",
      signal,
    });
  } catch (err) {
    if ((err as Error).name === "AbortError") throw err;
    throw new ProviderError(`OpenAI: could not reach api.openai.com (${(err as Error).message})`, null, false);
  }
  if (!res.ok) {
    let detail = res.statusText;
    try {
      detail = ((await res.json()) as { error?: { message?: string } }).error?.message ?? detail;
    } catch {
      // keep statusText
    }
    throw new ProviderError(`OpenAI ${res.status}: ${detail}`, res.status, false);
  }
  verified.add(apiKey);
}

export const OPENAI_OPAQUE_ERROR_HINT =
  "OpenAI does not expose error details to browsers on this endpoint. Check that your key has access to the model, has quota left, and that the file is a supported format.";
