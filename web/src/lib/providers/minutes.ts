import { stripMarkdownFence } from "@/lib/markdown/parse";
import { geminiText } from "./transcribe";
import { postJson } from "./http";
import { OPENAI_OPAQUE_ERROR_HINT, verifyOpenAIKey } from "./openai";

export type MinutesProvider = "openai" | "anthropic" | "gemini";

export const MINUTES_PROVIDERS: { id: MinutesProvider; label: string; defaultModel: string }[] = [
  { id: "openai", label: "OpenAI", defaultModel: "gpt-4.1" },
  { id: "anthropic", label: "Anthropic", defaultModel: "claude-sonnet-4-5" },
  { id: "gemini", label: "Google Gemini", defaultModel: "gemini-2.5-pro" },
];

const TEMPERATURE = 0.2;

export interface MinutesRequest {
  provider: MinutesProvider;
  apiKey: string;
  model: string;
  system: string;
  user: string;
  signal?: AbortSignal;
}

/** Reasoning models reject a custom temperature. */
function openAISupportsTemperature(model: string): boolean {
  return !/^(o\d|gpt-5)/i.test(model);
}

export async function generateMinutes(req: MinutesRequest): Promise<string> {
  const { apiKey, model, system, user, signal } = req;
  let text = "";
  if (req.provider === "openai") {
    await verifyOpenAIKey(apiKey, signal);
    const res = (await postJson(
      "OpenAI",
      "https://api.openai.com/v1/chat/completions",
      {
        headers: { Authorization: `Bearer ${apiKey}`, "Content-Type": "application/json" },
        body: JSON.stringify({
          model,
          ...(openAISupportsTemperature(model) && { temperature: TEMPERATURE }),
          messages: [
            { role: "system", content: system },
            { role: "user", content: user },
          ],
        }),
        signal,
      },
      OPENAI_OPAQUE_ERROR_HINT,
    )) as { choices?: { message?: { content?: string } }[] };
    text = res.choices?.[0]?.message?.content ?? "";
  } else if (req.provider === "anthropic") {
    const res = (await postJson("Anthropic", "https://api.anthropic.com/v1/messages", {
      headers: {
        "x-api-key": apiKey,
        "anthropic-version": "2023-06-01",
        "anthropic-dangerous-direct-browser-access": "true",
        "Content-Type": "application/json",
      },
      body: JSON.stringify({
        model,
        max_tokens: 8000,
        temperature: TEMPERATURE,
        system,
        messages: [{ role: "user", content: user }],
      }),
      signal,
    })) as { content?: { type: string; text?: string }[] };
    text = (res.content ?? []).filter((b) => b.type === "text").map((b) => b.text ?? "").join("");
  } else {
    const res = await postJson(
      "Gemini",
      `https://generativelanguage.googleapis.com/v1beta/models/${encodeURIComponent(model)}:generateContent`,
      {
        headers: { "x-goog-api-key": apiKey, "Content-Type": "application/json" },
        body: JSON.stringify({
          systemInstruction: { parts: [{ text: system }] },
          contents: [{ role: "user", parts: [{ text: user }] }],
          generationConfig: { temperature: TEMPERATURE },
        }),
        signal,
      },
    );
    text = geminiText(res);
  }
  const minutes = stripMarkdownFence(text);
  if (!minutes) throw new Error("The model returned an empty response.");
  return minutes;
}
