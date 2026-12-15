import { workspaceKey } from "./api-client";
import { reviewFlashcard } from "./services/study-service";
import type { ReviewFlashcardRequest } from "@/types/api";
import type { Flashcard } from "@/types/study";

export function pendingReviews() {
  const prefix = workspaceKey("review-");
  return Object.keys(localStorage).filter(key=>key.startsWith(prefix));
}

export function queueReview(payload: ReviewFlashcardRequest) {
  // One record per event. Never cache lecture content, prompts, answers or tokens.
  localStorage.setItem(workspaceKey("review-"+payload.eventId),JSON.stringify(payload));
}

export async function syncReviews(onSaved:(card:Flashcard)=>void) {
  const owner = workspaceKey("");
  for(const key of pendingReviews()) {
    if (workspaceKey("") !== owner) return;
    const raw = localStorage.getItem(key);
    if (!raw) continue;
    const event:ReviewFlashcardRequest = JSON.parse(raw);
    const saved = await reviewFlashcard(event);
    if (workspaceKey("") !== owner) return;
    if (saved) onSaved(saved);
    localStorage.removeItem(key);
  }
}
