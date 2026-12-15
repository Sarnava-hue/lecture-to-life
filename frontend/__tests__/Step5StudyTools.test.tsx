import type { ReactNode } from "react";
import { fireEvent, render, screen, waitFor } from "@testing-library/react";
import { beforeEach, describe, expect, it, vi } from "vitest";
import MindMapsPage from "@/app/(workspace)/mind-maps/page";
import PlannerPage from "@/app/(workspace)/planner/page";
import FlashcardStudio from "@/components/flashcards/FlashcardStudio";
import ProgressDashboard from "@/components/progress/ProgressDashboard";
import QuizStudio from "@/components/quizzes/QuizStudio";
import * as apiClientModule from "@/lib/api-client";
import * as studyService from "@/lib/services/study-service";
import type { DashboardSummaryResponse, QuizAttemptHistoryItem } from "@/types/api";
import type {
  Flashcard,
  Lecture,
  Quiz,
  StudyPlanTask,
} from "@/types/study";

vi.mock("@/components/lectures/ConceptMap", () => ({
  default: ({
    nodesData,
  }: {
    nodesData: unknown[];
    edgesData: unknown[];
  }) => <div data-testid="concept-map-mock">Map nodes: {nodesData.length}</div>,
}));

vi.mock("recharts", () => ({
  ResponsiveContainer: ({ children }: { children: ReactNode }) => (
    <div>{children}</div>
  ),
  AreaChart: ({ children }: { children: ReactNode }) => <div>{children}</div>,
  BarChart: ({ children }: { children: ReactNode }) => <div>{children}</div>,
  Area: () => <div />,
  Bar: () => <div />,
  CartesianGrid: () => <div />,
  Tooltip: () => <div />,
  XAxis: () => <div />,
  YAxis: () => <div />,
}));

const sampleLecture: Lecture = {
  id: "11",
  title: "Distributed Consensus",
  subject: "Systems",
  duration: "12 pages",
  status: "ready",
  sourceType: "pdf",
  uploadedAt: "2026-11-30T00:00:00Z",
  summary: "Covers Raft leader election and log replication.",
  keyTakeaways: ["Split vote prevention with randomized timeouts."],
  segments: [],
  conceptNodes: [
    { id: "n1", label: "Raft Consensus", x: 120, y: 80, kind: "root" },
    { id: "n2", label: "Leader Election", x: 260, y: 180, kind: "branch" },
  ],
  conceptEdges: [{ id: "e1", source: "n1", target: "n2" }],
  flashcardCount: 2,
  quizCount: 1,
};

describe("Step 5 study tools UI", () => {
  beforeEach(() => {
    vi.restoreAllMocks();
    vi.spyOn(apiClientModule.apiClient, "get").mockResolvedValue({data: []});
    vi.spyOn(apiClientModule, "isMockModeEnabled").mockReturnValue(false);
  });

  it("supports FlashcardStudio Next/Previous navigation, bookmarking, and due filter", async () => {
    const cards: Flashcard[] = [
      {
        id: "c1",
        lectureId: "11",
        lectureTitle: "Distributed Consensus",
        subject: "Systems",
        front: "What triggers a Raft election?",
        back: "Election timeout expires without heartbeat.",
        topic: "Raft",
        difficulty: "Medium",
        sourceRef: "Page 2",
        isBookmarked: false,
        isKnown: false,
        mastery: "new",
        nextReviewLabel: "New card",
        isDue: true,
      },
      {
        id: "c2",
        lectureId: "11",
        lectureTitle: "Distributed Consensus",
        subject: "Systems",
        front: "How is log safety enforced?",
        back: "Leader completeness and log matching.",
        topic: "Safety",
        difficulty: "Hard",
        sourceRef: "Page 5",
        isBookmarked: true,
        isKnown: true,
        mastery: "mastered",
        nextReviewLabel: "In 7 days",
        isDue: false,
      },
    ];

    vi.spyOn(studyService, "fetchFlashcards").mockResolvedValue(cards);
    vi.spyOn(studyService, "fetchLectures").mockResolvedValue([sampleLecture]);
    const patchSpy = vi
      .spyOn(studyService, "updateFlashcard")
      .mockResolvedValue({ ...cards[0], isBookmarked: true });

    render(<FlashcardStudio />);

    expect(
      await screen.findByText("What triggers a Raft election?")
    ).toBeInTheDocument();
    expect(screen.getByText("Card 1 of 2")).toBeInTheDocument();

    fireEvent.click(screen.getByLabelText("Bookmark flashcard"));
    await waitFor(() => {
      expect(patchSpy).toHaveBeenCalledWith("c1", { isBookmarked: true });
    });

    fireEvent.click(screen.getByRole("button", { name: /^Next$/i }));
    expect(screen.getByText("How is log safety enforced?")).toBeInTheDocument();
    expect(screen.getByText("Card 2 of 2")).toBeInTheDocument();

    fireEvent.click(screen.getByRole("button", { name: /^Previous$/i }));
    expect(
      screen.getByText("What triggers a Raft election?")
    ).toBeInTheDocument();

    fireEvent.click(screen.getByRole("button", { name: /^Due Review$/i }));
    expect(screen.getByText("Card 1 of 1")).toBeInTheDocument();
  });

  it("supports QuizStudio Custom Quiz Builder, open-text evaluation, and attempt history", async () => {
    const generatedQuiz: Quiz = {
      id: "q-new",
      lectureId: "11",
      lectureTitle: "Distributed Consensus",
      subject: "Systems",
      title: "Distributed Consensus — Raft",
      difficulty: "Hard",
      topic: "Raft",
      quizMode: "practice",
      timeLimitSeconds: 600,
      estimatedMinutes: 10,
      attemptCount: 0,
      bestScore: null,
      questions: [
        {
          id: "qq-open",
          questionType: "short_answer",
          topic: "Leader Election",
          question: "Briefly explain split votes in Raft.",
          options: [],
          sourceRef: "Page 3",
        },
      ],
    };
    const history: QuizAttemptHistoryItem[] = [
      {
        id: "att-1",
        quizId: "q-old",
        quizTitle: "Raft Basics",
        lectureId: "11",
        subject: "Systems",
        mode: "exam",
        scorePercent: 60,
        correctCount: 3,
        totalQuestions: 5,
        elapsedSeconds: 120,
        weakTopics: ["Leader Election"],
        createdAt: "2026-11-30T00:00:00Z",
      },
    ];

    vi.spyOn(studyService, "fetchQuizzes").mockResolvedValue([]);
    vi.spyOn(studyService, "fetchLectures").mockResolvedValue([sampleLecture]);
    vi.spyOn(studyService, "fetchQuizAttempts").mockResolvedValue(history);
    vi.spyOn(studyService, "beginQuiz").mockResolvedValue({runId: "run-1", mode: "practice", elapsedSeconds: 10});
    vi.spyOn(studyService, "saveQuizDraft").mockResolvedValue(1);
    const genQuizSpy = vi
      .spyOn(studyService, "generateQuiz")
      .mockResolvedValue(generatedQuiz);
    const checkSpy = vi
      .spyOn(studyService, "checkQuizQuestion")
      .mockResolvedValue({
        questionId: "qq-open",
        questionType: "short_answer",
        topic: "Leader Election",
        answerText: "Randomized election timeouts prevent repeated split votes.",
        correctIndex: 0,
        correctAnswer: "Randomized election timeouts break symmetry.",
        isCorrect: true,
        explanation: "Verified on Page 3.",
        sourceRef: "Page 3",
      });

    render(<QuizStudio />);

    expect(
      await screen.findByText(/Recent Performance History & Weak Topics/i)
    ).toBeInTheDocument();
    expect(screen.getByText("Leader Election")).toBeInTheDocument();

    fireEvent.click(
      screen.getByRole("button", { name: /Custom Quiz Builder/i })
    );
    fireEvent.click(
      screen.getByRole("button", { name: /Generate Assessment/i })
    );

    await waitFor(() => {
      expect(genQuizSpy).toHaveBeenCalledTimes(1);
    });

    const textarea = await screen.findByLabelText("Your Written Answer");
    fireEvent.change(textarea, {
      target: {
        value: "Randomized election timeouts prevent repeated split votes.",
      },
    });
    fireEvent.click(screen.getByRole("button", { name: /Check Answer/i }));

    await waitFor(() => {
      expect(checkSpy).toHaveBeenCalledWith({
        quizId: "q-new",
        questionId: "qq-open",
        selectedIndex: null,
        answerText: "Randomized election timeouts prevent repeated split votes.",
      });
    });
    expect(await screen.findByText("Correct!")).toBeInTheDocument();
  });

  it("supports MindMapsPage regeneration", async () => {
    const regenerated: Lecture = {
      ...sampleLecture,
      conceptNodes: [
        ...sampleLecture.conceptNodes,
        {
          id: "n3",
          label: "Log Replication",
          x: 400,
          y: 260,
          kind: "leaf",
        },
      ],
    };

    vi.spyOn(studyService, "fetchLectures").mockResolvedValue([sampleLecture]);
    const regenSpy = vi
      .spyOn(studyService, "regenerateMindMap")
      .mockResolvedValue(regenerated);

    render(<MindMapsPage />);

    expect(await screen.findByText("Map nodes: 2")).toBeInTheDocument();
    fireEvent.click(screen.getByRole("button", { name: /Regenerate Map/i }));

    await waitFor(() => {
      expect(regenSpy).toHaveBeenCalledWith("11");
    });
    expect(await screen.findByText("Map nodes: 3")).toBeInTheDocument();
  });

  it("supports PlannerPage manual task CRUD and Auto-Schedule Smart Plan", async () => {
    const createdTask: StudyPlanTask = {
      id: "task-1",
      lectureId: "11",
      title: "Review Quorum Proofs",
      subject: "Systems",
      taskType: "revision",
      scheduledDate: "2026-12-01",
      durationMinutes: 30,
      priority: "high",
      status: "pending",
      notes: "",
      createdAt: "2026-11-30T00:00:00Z",
    };

    const dashboardSummary: DashboardSummaryResponse = {
      userName: "Sarnava",
      totalLectures: 1,
      totalMaterials: 1,
      totalStudyMinutes: 30,
      generatedNotes: 1,
      flashcardsDue: 2,
      totalFlashcards: 2,
      masteredFlashcards: 0,
      totalQuizzes: 1,
      totalQuizAttempts: 1,
      averageQuizScore: 70,
      streakDays: 3,
      learningProgressPercent: 50,
      recentLectures: [sampleLecture],
      recentlyStudiedTopics: [],
      recommendedActivities: [],
      upcomingRevisions: [],
      continueLearning: null,
      weeklyStudy: [],
      subjectMastery: [{ subject: "Systems", mastery: 70, lectures: 1 }],
      weakAreas: [
        {
          topic: "Leader Election",
          lectureId: "11",
          lectureTitle: "Distributed Consensus",
          subject: "Systems",
          masteryPercent: 45,
          reason: "Missed 1 quiz question",
          href: "/quizzes?lectureId=11",
        },
      ],
    };

    vi.spyOn(studyService, "fetchDashboardSummary").mockResolvedValue(
      dashboardSummary
    );
    vi.spyOn(studyService, "fetchPlannerTasks").mockResolvedValue([]);
    vi.spyOn(studyService, "fetchLectures").mockResolvedValue([sampleLecture]);
    const createSpy = vi
      .spyOn(studyService, "createPlannerTask")
      .mockResolvedValue(createdTask);
    const updateSpy = vi
      .spyOn(studyService, "updatePlannerTask")
      .mockResolvedValue({ ...createdTask, status: "completed" });
    const autoSpy = vi
      .spyOn(studyService, "autoScheduleStudyPlan")
      .mockResolvedValue([
        {
          ...createdTask,
          id: "task-2",
          title: "Reinforce weak topic: Leader Election",
        },
      ]);

    const confirm = vi.spyOn(window, "confirm").mockReturnValue(true);
    render(<PlannerPage />);

    const titleInput = await screen.findByPlaceholderText(
      "Study goal (e.g. Revise Backpropagation)"
    );
    fireEvent.change(titleInput, { target: { value: "Review Quorum Proofs" } });
    fireEvent.click(screen.getByRole("button", { name: /^Add$/i }));

    await waitFor(() => {
      expect(createSpy).toHaveBeenCalledTimes(1);
    });
    expect(await screen.findByText("Review Quorum Proofs")).toBeInTheDocument();

    fireEvent.click(screen.getByLabelText("Toggle Review Quorum Proofs"));
    await waitFor(() => {
      expect(updateSpy).toHaveBeenCalledWith("task-1", {
        status: "completed",
      });
    });

    fireEvent.click(
      screen.getByRole("button", { name: /Auto-Schedule Smart Plan/i })
    );
    await waitFor(() => {
      expect(autoSpy).toHaveBeenNthCalledWith(1, true);
      expect(confirm).toHaveBeenCalledWith(expect.stringContaining("Leader Election"));
      expect(autoSpy).toHaveBeenNthCalledWith(2);
    });
    expect(
      await screen.findByText("Reinforce weak topic: Leader Election")
    ).toBeInTheDocument();
  });

  it("renders Detected Weak Areas in ProgressDashboard", async () => {
    vi.spyOn(studyService, "fetchProgressAnalytics").mockResolvedValue({
      weeklyStudy: [{ day: "Mon", minutes: 35, cards: 5 }],
      quizTrend: [{ attempt: "Attempt 1", score: 65 }],
      subjectMastery: [{ subject: "Systems", mastery: 65, lectures: 1 }],
      recentLectures: [sampleLecture],
      totalLectures: 1,
      totalStudyMinutes: 35,
      totalFlashcards: 2,
      flashcardsDue: 1,
      totalQuizzes: 1,
      averageQuizScore: 65,
      streakDays: 2,
      weakAreas: [
        {
          topic: "Leader Election",
          lectureId: "11",
          lectureTitle: "Distributed Consensus",
          subject: "Systems",
          masteryPercent: 40,
          reason: "Low score on election timeout mechanism",
          href: "/quizzes?lectureId=11",
        },
      ],
    });

    render(<ProgressDashboard />);

    expect(
      await screen.findByText("Detected Weak Areas")
    ).toBeInTheDocument();
    expect(screen.getByText("Leader Election")).toBeInTheDocument();
    expect(screen.getByText("40%")).toBeInTheDocument();
  });
});
