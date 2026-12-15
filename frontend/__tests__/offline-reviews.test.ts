import { afterEach, expect, it, vi } from "vitest";
import { pendingReviews, queueReview, syncReviews } from "@/lib/offline-reviews";
import { clearAccessToken, setAuthTokens } from "@/lib/api-client";
import * as study from "@/lib/services/study-service";

afterEach(() => { clearAccessToken(); vi.restoreAllMocks(); });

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
