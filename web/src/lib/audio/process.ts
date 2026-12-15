import { planCuts, type Cut } from "@/lib/engine";
import { encodeWav } from "./wav";

export const TARGET_SAMPLE_RATE = 16_000;

/** Reads duration from an <audio> element, falling back to a full decode for streams without a header duration. */
export async function probeDuration(file: Blob): Promise<number> {
  const url = URL.createObjectURL(file);
  try {
    const fromElement = await new Promise<number>((resolve) => {
      const audio = new Audio();
      audio.preload = "metadata";
      const done = (value: number) => {
        audio.removeAttribute("src");
        audio.load();
        resolve(value);
      };
      audio.addEventListener("loadedmetadata", () => done(audio.duration), { once: true });
      audio.addEventListener("error", () => done(Number.NaN), { once: true });
      audio.src = url;
    });
    if (Number.isFinite(fromElement) && fromElement > 0) return fromElement;
  } finally {
    URL.revokeObjectURL(url);
  }
  return (await decodeToMono16k(file)).length / TARGET_SAMPLE_RATE;
}

/** Decodes any browser-supported audio, resampled to 16 kHz and downmixed to mono. */
export async function decodeToMono16k(file: Blob): Promise<Float32Array> {
  // Decoding through a 16 kHz OfflineAudioContext resamples during decode, which keeps
  // memory to a fraction of decoding at the hardware rate for long recordings.
  const ctx = new OfflineAudioContext(1, 1, TARGET_SAMPLE_RATE);
  const decoded = await ctx.decodeAudioData(await file.arrayBuffer());
  if (decoded.sampleRate === TARGET_SAMPLE_RATE && decoded.numberOfChannels === 1) {
    return decoded.getChannelData(0);
  }
  const length = Math.ceil(decoded.duration * TARGET_SAMPLE_RATE);
  const offline = new OfflineAudioContext(1, length, TARGET_SAMPLE_RATE);
  const source = offline.createBufferSource();
  source.buffer = decoded;
  source.connect(offline.destination);
  source.start();
  const rendered = await offline.startRendering();
  return rendered.getChannelData(0);
}

export interface AudioPart {
  index: number;
  total: number;
  startOffset: number;
  length: number;
  blob: Blob;
  filename: string;
}

export function cutToWavParts(samples: Float32Array, cuts: Cut[], stem: string): AudioPart[] {
  return cuts.map(([start, length], i) => {
    const from = Math.floor(start * TARGET_SAMPLE_RATE);
    const to = Math.min(samples.length, Math.ceil((start + length) * TARGET_SAMPLE_RATE));
    return {
      index: i + 1,
      total: cuts.length,
      startOffset: start,
      length,
      blob: encodeWav(samples.subarray(from, to), TARGET_SAMPLE_RATE),
      filename: `${stem}.part${i + 1}.wav`,
    };
  });
}

export async function splitAudio(file: File, duration: number, chunkSeconds: number): Promise<AudioPart[]> {
  const samples = await decodeToMono16k(file);
  const stem = file.name.replace(/\.[^.]+$/, "") || "audio";
  return cutToWavParts(samples, planCuts(duration, chunkSeconds), stem);
}

export function blobToBase64(blob: Blob): Promise<string> {
  return blobToDataUrl(blob).then((url) => url.slice(url.indexOf(",") + 1));
}

export function blobToDataUrl(blob: Blob): Promise<string> {
  return new Promise((resolve, reject) => {
    const reader = new FileReader();
    reader.onload = () => resolve(String(reader.result));
    reader.onerror = () => reject(reader.error ?? new Error("Could not read file"));
    reader.readAsDataURL(blob);
  });
}
