import { expect, it } from "vitest";
import { recordingTime, replaceTranscriptSection, transcriptDraft } from "@/lib/recording";

it("restores earlier text without overwriting a caption header, identifier or timing", () => {
  const vtt = "WEBVTT\n\nNOTE weather\n\nfirst\n00:01.000 --> 00:03.000 align:start\nRain falls.\n\n00:04.000 --> 00:06.000\nSnow.";
  expect(replaceTranscriptSection(vtt, 0, "Water\n\nfalls.")).toBe(vtt.replace("Rain falls.", "Water falls."));
  expect(replaceTranscriptSection(vtt, 2, "No cue")).toBeUndefined();
  const srt = "1\r\n00:00:01,000 --> 00:00:03,000\r\nRain";
  expect(replaceTranscriptSection(srt, 0, "Snow")).toBe("1\n00:00:01,000 --> 00:00:03,000\nSnow");
  expect(replaceTranscriptSection("A\n\nB", 1, "C")).toBe("A\n\nC");
});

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
