import { expect, it } from "vitest";
import { recordingTime, transcriptDraft } from "@/lib/recording";

it("converts recording references into seek positions and ignores page numbers", () => {
  expect(recordingTime("01:00:05.125–01:00:10.000")).toBe(3605.125);
  expect(recordingTime("04:37")).toBe(277);
  expect(recordingTime("Page 9")).toBeUndefined();
  expect(recordingTime("99:60")).toBeUndefined();
});

it("keeps cue times when reopening captions in the editor", () => {
  const cue = {id:"c1",label:"Caption 1",reference:"00:01.000–00:03.000", text:"Rain falls."};
  expect(transcriptDraft([cue])).toBe("WEBVTT\n\n00:01.000 --> 00:03.000\nRain falls.");
  expect(transcriptDraft([{...cue,label:"Section 1"}])).toBe("Rain falls.");
});
