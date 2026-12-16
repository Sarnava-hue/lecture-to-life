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
