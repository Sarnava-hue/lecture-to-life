import type { Lecture } from "@/types/study";

export function recordingTime(reference: string): number | undefined {
  const match = /^(?:(\d{1,4}):)?([0-5]\d):([0-5]\d(?:[.,]\d+)?)(?=$|\s|–|-)/.exec(reference);
  if (!match) return;
  return Number(match[1] || 0) * 3600 + Number(match[2]) * 60 + Number(match[3].replace(",", "."));
}

export function transcriptDraft(segments: Lecture["segments"]) {
  // Keep timing when the student returns to correct an imported caption.
  if (segments.length && segments.every(item => /^Caption \d+$/.test(item.label)
    && item.reference.includes("–") && recordingTime(item.reference) !== undefined)) {
    return "WEBVTT\n\n" + segments.map(item =>
      item.reference.replace("–", " --> ") + "\n" + item.text
    ).join("\n\n");
  }
  return segments.map(item => item.text).join("\n\n");
}

export function replaceTranscriptSection(draft: string, index: number, text: string) {
  const blocks = draft.replace(/\r\n?/g, "\n").split(/\n[ \t]*\n+/);
  if (!draft.includes("-->") && !/^\uFEFF?WEBVTT\b/.test(draft)) {
    blocks.splice(index, 1, text);
    return blocks.join("\n\n");
  }
  // The section number counts cues, excluding the header and metadata blocks.
  const cues = blocks.flatMap((block, position) => {
    if (/^(?:NOTE|STYLE|REGION)(?:\s|$)/.test(block)) return [];
    const lines = block.split("\n");
    const timing = lines.findIndex(line => /^\s*[\d:.,]+\s+-->\s+[\d:.,]+/.test(line));
    return timing >= 0 ? [{position, prefix: lines.slice(0, timing + 1)}] : [];
  });
  const cue = cues[index];
  if (!cue || text.includes("-->") || !text.trim()) return;
  blocks[cue.position] = [...cue.prefix, text.trim().replace(/\s*\n\s*/g, " ")].join("\n");
  return blocks.join("\n\n");
}
