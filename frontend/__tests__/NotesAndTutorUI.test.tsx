import { fireEvent, render, screen, waitFor } from "@testing-library/react";
import { beforeEach, describe, expect, it, vi } from "vitest";
import NotesPage from "@/app/(workspace)/notes/page";
import TutorWorkspace from "@/components/tutor/TutorWorkspace";
import * as apiClientModule from "@/lib/api-client";
import * as studyService from "@/lib/services/study-service";
import type { Lecture, StudyNote } from "@/types/study";

describe("Notes Studio and AI Tutor mode UI", () => {
  beforeEach(() => {
    vi.restoreAllMocks();
  });

  it("supports searching notes, adding highlights, and triggering PDF export", async () => {
    const sampleLecture: Lecture = {
      id: "10",
      title: "Convex Optimization",
      subject: "Mathematics",
      duration: "5 pages",
      status: "ready",
      sourceType: "pdf",
      uploadedAt: "2026-11-30T00:00:00Z",
      summary: "Covers gradient descent and convexity.",
      keyTakeaways: ["Check positive semidefinite Hessian."],
      segments: [],
      conceptNodes: [],
      conceptEdges: [],
      flashcardCount: 0,
      quizCount: 0,
    };

    const sampleNotes: StudyNote[] = [
      {
        id: "100",
        lectureId: "10",
        lectureTitle: "Convex Optimization",
        subject: "Mathematics",
        title: "Convex Optimization — Study Notes",
        summaryMode: "detailed",
        explanationLevel: "Intermediate",
        summaryText: "A twice-differentiable function is convex iff its Hessian is PSD.",
        sections: [
          {
            heading: "First-Order Conditions",
            subheading: "Page 1",
            explanation: "Tangent hyperplanes underestimate convex functions globally.",
            sourceRef: "Page 1",
          },
        ],
        definitions: [
          {
            term: "Convex Set",
            definition: "Contains line segments between any two points.",
            sourceRef: "Page 1",
          },
        ],
        importantConcepts: ["Convexity"],
        formulas: [
          {
            name: "First-Order Condition",
            expression: "f(y) >= f(x) + grad f(x)^T (y - x)",
            explanation: "Global underestimator",
            sourceRef: "Page 1",
          },
        ],
        examples: [],
        comparisons: [],
        advantagesDisadvantages: [],
        keyFacts: ["Every local minimum of a convex problem is global."],
        examPoints: ["Define Convex Set: Contains line segments between any two points."],
        revisionPoints: ["[Page 1] First-Order Conditions"],
        sourceReferences: ["Page 1"],
        highlights: [],
        annotations: [],
        customMarkdown: "",
        createdAt: "2026-11-30T00:00:00Z",
        updatedAt: "2026-11-30T00:00:00Z",
      },
    ];

    vi.spyOn(studyService, "fetchStudyNotes").mockResolvedValue(sampleNotes);
    vi.spyOn(studyService, "fetchLectures").mockResolvedValue([sampleLecture]);
    const exportSpy = vi
      .spyOn(studyService, "downloadStudyNoteExport")
      .mockResolvedValue();
    const updateSpy = vi
      .spyOn(studyService, "updateStudyNote")
      .mockImplementation(async (_id, payload) => ({
        ...sampleNotes[0],
        highlights: payload.highlights ?? sampleNotes[0].highlights,
      }));

    render(<NotesPage />);

    await waitFor(() => {
      expect(
        screen.getAllByText("Convex Optimization — Study Notes").length
      ).toBeGreaterThan(0);
    });

    expect(
      screen.getByText("f(y) >= f(x) + grad f(x)^T (y - x)", { selector: "annotation" }).closest(".katex")
    ).toBeInTheDocument();

    fireEvent.click(screen.getByRole("button", { name: /highlight/i }));
    await waitFor(() => {
      expect(updateSpy).toHaveBeenCalledTimes(1);
    });

    fireEvent.click(screen.getByRole("button", { name: /^pdf$/i }));
    await waitFor(() => {
      expect(exportSpy).toHaveBeenCalledWith(
        "100",
        "pdf",
        "convex-optimization-study-notes", false
      );
    });
  });

  it("sends selected grounding mode and response style from TutorWorkspace", async () => {
    vi.spyOn(apiClientModule.apiClient, "get").mockResolvedValue({data: []});
    vi.spyOn(apiClientModule, "isMockModeEnabled").mockReturnValue(false);
    vi.spyOn(studyService, "fetchLectures").mockResolvedValue([]);
    vi.spyOn(studyService, "fetchThreads").mockResolvedValue([]);
    vi.spyOn(studyService, "fetchTutorHistory").mockResolvedValue([]);
    const askSpy = vi.spyOn(studyService, "askTutor").mockResolvedValue({
      answer: "[General Knowledge Context] Explained step-by-step.",
      citations: [],
      mode: "general",
      responseStyle: "step_by_step",
    });

    render(<TutorWorkspace />);
    await waitFor(() => expect(screen.getByRole("textbox")).toBeEnabled());

    fireEvent.click(screen.getByRole("button", { name: /general mode/i }));
    fireEvent.change(screen.getByLabelText(/answer style/i), {
      target: { value: "step_by_step" },
    });
    fireEvent.change(
      screen.getByPlaceholderText(/ask a question about your lectures/i),
      { target: { value: "Walk me through Bayes theorem step by step." } }
    );
    fireEvent.click(screen.getByRole("button", { name: /send message/i }));

    await waitFor(() => {
      expect(askSpy).toHaveBeenCalledWith(
        expect.objectContaining({
          question: "Walk me through Bayes theorem step by step.",
          mode: "general",
          responseStyle: "step_by_step",
        }),
        expect.any(AbortSignal)
      );
    });
  });
});
