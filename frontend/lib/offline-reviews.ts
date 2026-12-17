import { ApiError, workspaceKey } from "./api-client";
import { reviewFlashcard } from "./services/study-service";
import type { ReviewFlashcardRequest } from "@/types/api";
import type { Flashcard } from "@/types/study";

export function pendingReviews() {
  const prefix = workspaceKey("review-");
  return Object.keys(localStorage).filter(key => key.startsWith(prefix));
}

export interface PendingReview {
  key: string;
  event: ReviewFlashcardRequest;
  sequence: number;
}

export function queuedRatings(): PendingReview[] {
  const rows: PendingReview[] = [];
  for (const key of pendingReviews()) {
    const raw = localStorage.getItem(key);
    if (!raw) continue;
    try {
      const {sequence = 0, ...event} = JSON.parse(raw);
      if (key === workspaceKey("review-" + event.eventId) && /^[1-9]\d*$/.test(event.flashcardId))
        rows.push({key, event, sequence});
    } catch { /* Leave unreadable records for explicit removal. */ }
  }
  return rows.sort((a,b) => a.sequence - b.sequence);
}

export function queueReview(payload: ReviewFlashcardRequest) {
  if (!payload.eventId) throw new Error("A rating needs a unique ID.");
  const key = workspaceKey("review-" + payload.eventId);
  if (localStorage.getItem(key)) return;
  const previous = queuedRatings();
  const prior = previous.filter(row => row.event.flashcardId === payload.flashcardId).at(-1);
  // Whitelist fields so an accidental caller cannot persist lecture text or credentials.
  const {eventId, flashcardId, rating, expectedUpdate, taskId} = payload;
  localStorage.setItem(key, JSON.stringify({
    eventId, flashcardId, rating, expectedUpdate, taskId,
    previousEvent: prior?.event.eventId,
    reviewedAt: payload.reviewedAt ?? new Date().toISOString(),
    sequence: (previous.at(-1)?.sequence ?? 0) + 1,
  }));
}

export async function syncReviews(onSaved: (card:Flashcard) => void, historyOnlyKey?: string) {
  const owner = workspaceKey("");
  const conflicts: PendingReview[] = [];
  const blocked = new Set<string>();
  for (const row of queuedRatings()) {
    if (workspaceKey("") !== owner) return [];
    const {key,event} = row;
    if (!localStorage.getItem(key) || blocked.has(event.flashcardId)) continue;
    try {
      const saved = await reviewFlashcard({...event, historyOnly: key === historyOnlyKey});
      if (workspaceKey("") !== owner) return [];
      if (saved) onSaved(saved);
      localStorage.removeItem(key);
    } catch (err) {
      if (err instanceof ApiError && [404,409,422].includes(err.status)) {
        blocked.add(event.flashcardId);
        conflicts.push(row);
      } else throw err;
    }
  }
  return conflicts;
}
