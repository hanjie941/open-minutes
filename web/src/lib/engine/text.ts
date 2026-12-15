const MAX_RUN = 3;

export interface CollapseResult {
  text: string;
  /** Number of runs that were truncated. */
  loops: number;
}

export function collapseWithStats(text: string): CollapseResult {
  const kept: string[] = [];
  let run = 0;
  let loops = 0;
  let truncatedThisRun = false;
  for (const word of text.split(/\s+/)) {
    if (!word) continue;
    const prev = kept[kept.length - 1];
    if (prev !== undefined && word.toLowerCase() === prev.toLowerCase()) {
      run += 1;
      if (run >= MAX_RUN) {
        if (!truncatedThisRun) {
          loops += 1;
          truncatedThisRun = true;
        }
        continue;
      }
    } else {
      run = 0;
      truncatedThisRun = false;
    }
    kept.push(word);
  }
  return { text: kept.join(" "), loops };
}

/** Caps runs of the same word (case-insensitive) at three consecutive copies. */
export function collapseRepeatedTokens(text: string): string {
  return collapseWithStats(text).text;
}
