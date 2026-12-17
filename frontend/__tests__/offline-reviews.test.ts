import { afterEach, expect, it, vi } from "vitest";
import { pendingReviews, queuedRatings, queueReview, syncReviews } from "@/lib/offline-reviews";
import { ApiError, clearAccessToken, setAuthTokens } from "@/lib/api-client";
import * as study from "@/lib/services/study-service";

afterEach(() => { clearAccessToken(); vi.restoreAllMocks(); });

it("orders repeated ratings and lets unrelated cards sync past a conflict", async () => {
  setAuthTokens("fake", "separate");
  const payload = {eventId:"rating-001", flashcardId:"1", rating:"good", nextMastery:"learning",
    nextReviewLabel:"tomorrow", front:"never store private text"} as const;
  queueReview(payload);
  queueReview({...payload, eventId:"rating-002", rating:"again"});
  queueReview({...payload, eventId:"rating-003", flashcardId:"2"});
  expect(JSON.stringify(localStorage)).not.toContain(payload.front);
  expect(queuedRatings()[1].event.previousEvent).toBe(payload.eventId);
  const save = vi.spyOn(study,"reviewFlashcard").mockRejectedValueOnce(new ApiError("Changed",409))
    .mockResolvedValue(undefined);
  const blocked = await syncReviews(vi.fn());
  expect(blocked).toHaveLength(1);
  expect(save.mock.calls[1][0].flashcardId).toBe("2");
  expect(pendingReviews()).toHaveLength(2);
  await syncReviews(vi.fn(), blocked[0].key);
  expect(save.mock.calls[2][0].historyOnly).toBe(true);
  expect(pendingReviews()).toHaveLength(0);
});

it("retries only unsaved reviews and clears pending records on sign-out", async () => {
  setAuthTokens("fake-for-test", "demo");
  const event = { eventId:"event-001", flashcardId:"1", rating:"good", nextMastery:"learning", nextReviewLabel:"Tomorrow" } as const;
  queueReview(event);
  queueReview(event);
  queueReview({...event, eventId:"event-002", flashcardId:"2"});
  expect(pendingReviews()).toHaveLength(2);
  expect(JSON.stringify(localStorage)).not.toContain("fake-for-test");
  const save = vi.spyOn(study, "reviewFlashcard").mockResolvedValueOnce(undefined)
    .mockRejectedValueOnce(new Error("Offline")).mockResolvedValue(undefined);
  await expect(syncReviews(vi.fn())).rejects.toThrow("Offline");
  expect(pendingReviews()).toHaveLength(1);
  await syncReviews(vi.fn());
  await syncReviews(vi.fn());
  expect(save).toHaveBeenCalledTimes(3);
  expect(pendingReviews()).toHaveLength(0);
  queueReview(event);
  const key = pendingReviews()[0];
  clearAccessToken();
  expect(localStorage.getItem(key)).toBeNull();
});
