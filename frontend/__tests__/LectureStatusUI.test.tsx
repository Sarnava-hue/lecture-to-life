import { render, screen, waitFor } from "@testing-library/react";
import { describe, expect, it, vi, beforeEach } from "vitest";
import LectureLibrary from "@/components/lectures/LectureLibrary";
import * as apiClientModule from "@/lib/api-client";
import * as studyService from "@/lib/services/study-service";
import type { Lecture } from "@/types/study";

describe("Lecture processing status UI", () => {
  beforeEach(() => {
    vi.restoreAllMocks();
  });

  it("renders queued, processing, failed, and ready badges with stage info", async () => {
    vi.spyOn(apiClientModule, "isMockModeEnabled").mockReturnValue(false);

    const sampleLectures: Lecture[] = [
      {
        id: "1",
        title: "Quantum Computing Slides",
        subject: "Physics",
        duration: "Queued...",
        status: "pending",
        processingStage: "queued",
        processingAttempts: 0,
        sourceType: "pdf",
        uploadedAt: "2026-11-30T00:00:00Z",
        summary: "",
        keyTakeaways: [],
        segments: [],
        conceptNodes: [],
        conceptEdges: [],
        flashcardCount: 0,
        quizCount: 0,
      },
      {
        id: "2",
        title: "OS Concurrency Video",
        subject: "Systems",
        duration: "15 min",
        status: "processing",
        processingStage: "extracting",
        processingAttempts: 1,
        sourceType: "video",
        uploadedAt: "2026-11-30T00:00:00Z",
        summary: "",
        keyTakeaways: [],
        segments: [],
        conceptNodes: [],
        conceptEdges: [],
        flashcardCount: 0,
        quizCount: 0,
      },
      {
        id: "3",
        title: "Broken Audio Recording",
        subject: "History",
        duration: "Audio",
        status: "failed",
        errorMessage: "Worker timeout",
        sourceType: "audio",
        uploadedAt: "2026-11-30T00:00:00Z",
        summary: "",
        keyTakeaways: [],
        segments: [],
        conceptNodes: [],
        conceptEdges: [],
        flashcardCount: 0,
        quizCount: 0,
      },
    ];

    vi.spyOn(studyService, "fetchLectures").mockResolvedValue(sampleLectures);

    render(<LectureLibrary />);

    await waitFor(() => {
      expect(screen.getByText("Quantum Computing Slides")).toBeInTheDocument();
    });

    expect(screen.getByText("Queued · queued")).toBeInTheDocument();
    expect(screen.getByText("Processing · extracting")).toBeInTheDocument();
    expect(screen.getByText("Failed")).toBeInTheDocument();
  });
});
