"use client";

import { useCallback, useEffect, useRef, useState, type FormEvent } from "react";
import {
  AlertTriangle,
  ArrowRight,
  Award,
  CheckCircle2,
  ClipboardCheck,
  Clock3,
  History,
  Loader2,
  Plus,
  RotateCcw,
  Sparkles,
  XCircle,
} from "lucide-react";
import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import {
  Card,
  CardContent,
  CardDescription,
  CardFooter,
  CardHeader,
  CardTitle,
} from "@/components/ui/card";
import { Input } from "@/components/ui/input";
import { Progress } from "@/components/ui/progress";
import { Textarea } from "@/components/ui/textarea";
import CourseExam from "./CourseExam";
import AnswerReview from "./AnswerReview";
import { apiClient, extractApiErrorMessage, isMockModeEnabled } from "@/lib/api-client";
import { quizzesData } from "@/lib/mock-data";
import {
  checkQuizQuestion,
  fetchLectures,
  fetchQuizAttempts,
  fetchQuizzes,
  generateQuiz,
  submitQuizAttempt,
  beginQuiz,
  saveQuizDraft,
} from "@/lib/services/study-service";
import type {
  QuizAttemptHistoryItem,
  QuizQuestionResult,
  SubmitQuizResponse,
} from "@/types/api";
import type { Lecture, Quiz, QuizQuestionType } from "@/types/study";

export interface QuizStudioProps {
  initialLectureId?: string;
}

type QuizAttemptMode = "practice" | "exam";

const QUESTION_TYPE_OPTIONS: { value: QuizQuestionType; label: string }[] = [
  { value: "mcq", label: "MCQ" },
  { value: "true_false", label: "True / False" },
  { value: "fill_blank", label: "Fill-in-the-Blank" },
  { value: "short_answer", label: "Short Answer" },
  { value: "long_answer", label: "Long Answer" },
  { value: "conceptual", label: "Conceptual" },
  { value: "numerical", label: "Numerical" },
];

function formatDuration(seconds: number): string {
  const safe = Math.max(0, seconds);
  const mins = Math.floor(safe / 60);
  const secs = safe % 60;
  return `${mins}:${secs.toString().padStart(2, "0")}`;
}

function setResumeUrl(id: string) {
  const url = new URL(window.location.href);
  url.searchParams.delete("attempt");
  if (id) url.searchParams.set("resumeQuiz", id);
  else url.searchParams.delete("resumeQuiz");
  window.history.replaceState(null, "", url);
}

export default function QuizStudio({ initialLectureId }: QuizStudioProps) {
  const mockMode = isMockModeEnabled();

  const [quizzes, setQuizzes] = useState<Quiz[]>(() =>
    mockMode ? quizzesData : []
  );
  const [lectures, setLectures] = useState<Lecture[]>([]);
  const [historyLimit,setHistoryLimit] = useState(6);
  const [attempts, setAttempts] = useState<QuizAttemptHistoryItem[]>([]);
  const [loading, setLoading] = useState(!mockMode);
  const [loadError, setLoadError] = useState("");

  const [activeQuiz, setActiveQuiz] = useState<Quiz | null>(() => {
    if (!mockMode || !initialLectureId) {
      return null;
    }
    return quizzesData.find((q) => q.lectureId === initialLectureId) ?? null;
  });
  const [questionIndex, setQuestionIndex] = useState(0);
  const [quizMode, setQuizMode] = useState<QuizAttemptMode>("practice");
  const [selectedOption, setSelectedOption] = useState<number | null>(null);
  const [textAnswer, setTextAnswer] = useState("");
  const [checkedResult, setCheckedResult] = useState<QuizQuestionResult | null>(
    null
  );
  const [checking, setChecking] = useState(false);
  const [submitting, setSubmitting] = useState(false);
  const [submitError, setSubmitError] = useState("");
  const [answers, setAnswers] = useState<Record<string, number>>({});
  const [textAnswers, setTextAnswers] = useState<Record<string, string>>({});
  const [attemptResult, setAttemptResult] = useState<SubmitQuizResponse | null>(
    null
  );
  const [runId, setRunId] = useState("");
  const [draftWarning, setDraftWarning] = useState("");
  const draftVersion = useRef(Promise.resolve(0));
  const startedAt = useRef(0);
  const [elapsedSeconds, setElapsedSeconds] = useState(0);
  const [bestScores, setBestScores] = useState<Record<string, number>>({});

  const [builderOpen, setBuilderOpen] = useState(false);
  const [genLectureId, setGenLectureId] = useState("");
  const [genTopic, setGenTopic] = useState("");
  const [genDifficulty, setGenDifficulty] = useState<"Easy" | "Medium" | "Hard">(
    "Medium"
  );
  const [genCount, setGenCount] = useState(5);
  const [genTimeMinutes, setGenTimeMinutes] = useState<string>("");
  const [genMode, setGenMode] = useState<QuizAttemptMode>("practice");
  const [genTypes, setGenTypes] = useState<QuizQuestionType[]>([
    "mcq",
    "true_false",
  ]);
  const [generatingQuiz, setGeneratingQuiz] = useState(false);
  const autoSubmittedRef = useRef(false);

  const startQuiz = useCallback(async (quiz: Quiz, mode: QuizAttemptMode = quiz.quizMode ?? "practice") => {
    try {
      const run = isMockModeEnabled() ? undefined : await beginQuiz(quiz.id, mode);
      if (run) setResumeUrl(quiz.id);
      autoSubmittedRef.current = false;
      startedAt.current = Date.now() - (run?.elapsedSeconds ?? 0) * 1000;
      draftVersion.current = Promise.resolve(run?.version ?? 0);
      setDraftWarning("");
      setRunId(run?.runId ?? "");
      setQuizMode(run?.mode ?? mode);
      setActiveQuiz(quiz);
      const index = Math.min(run?.index ?? 0, Math.max(0, quiz.questions.length - 1));
      const qid = quiz.questions[index]?.id;
      setQuestionIndex(index);
      setSelectedOption(run?.answers?.[qid] ?? null);
      setTextAnswer(run?.textAnswers?.[qid] ?? "");
      setCheckedResult(null);
      setChecking(false);
      setSubmitting(false);
      setSubmitError("");
      setAnswers(run?.answers ?? {});
      setTextAnswers(run?.textAnswers ?? {});
      setAttemptResult(null);
      setElapsedSeconds(run?.elapsedSeconds ?? 0);
    } catch (error) {
      setLoadError(extractApiErrorMessage(error).message);
      setActiveQuiz(null);
    }
  }, []);

  useEffect(() => {
    if (mockMode) {
      return;
    }

    let cancelled = false;
    void Promise.all([fetchQuizzes(), fetchLectures().catch(()=>[]), fetchQuizAttempts().catch(()=>[])])
      .then(([loadedQuizzes, loadedLectures, loadedAttempts]) => {
        if (cancelled) {
          return;
        }
        const readyLectures = loadedLectures.filter((l) => l.status === "ready");
        setQuizzes(loadedQuizzes);
        setLectures(readyLectures);
        setAttempts(loadedAttempts);
        setGenLectureId(initialLectureId || readyLectures[0]?.id || "");
        setLoadError("");
        const params = new URL(window.location.href).searchParams;
        const historic = params.get("attempt");
        if (historic && /^\d+$/.test(historic)) {
          void apiClient.get<SubmitQuizResponse>("/api/v1/quizzes/attempts/"+historic).then(({data})=>{
            if (cancelled) return;
            const quiz = loadedQuizzes.find(q => q.id === data.quizId);
            if (!quiz) {setLoadError("This quiz is unavailable.");return;}
            setActiveQuiz(quiz);
            setAttemptResult(data);
            const prior = loadedAttempts.find(a=>a.id===historic);
            setElapsedSeconds(prior?.elapsedSeconds ?? 0);
            setQuizMode(prior?.mode === "exam" ? "exam" : "practice");
          }).catch(err=>{if (!cancelled) setLoadError(extractApiErrorMessage(err).message);});
          return;
        }
        const resume = params.get("resumeQuiz") || params.get("quizId");
        const match = loadedQuizzes.find(q => resume ? q.id === resume : q.lectureId === initialLectureId);
        if (match) void startQuiz(match);
      })
      .catch((err) => {
        if (!cancelled) {
          setLoadError(extractApiErrorMessage(err).message);
        }
      })
      .finally(() => {
        if (!cancelled) {
          setLoading(false);
        }
      });

    return () => {
      cancelled = true;
    };
  }, [initialLectureId, mockMode, startQuiz]);

  const submitFinalAnswers = useCallback(
    async (
      finalAnswers: Record<string, number>,
      finalTextAnswers: Record<string, string>
    ) => {
      if (!activeQuiz || submitting) {
        return;
      }
      setSubmitting(true);
      setSubmitError("");
      try {
        const result = await submitQuizAttempt({
          quizId: activeQuiz.id,
          runId: runId || undefined,
          taskId: Number(new URLSearchParams(location.search).get("taskId")) || undefined,
          answers: finalAnswers,
          textAnswers: finalTextAnswers,
          elapsedSeconds,
          mode: quizMode,
        });
        if (result.counted !== false) setBestScores((prev) => ({
          ...prev,
          [activeQuiz.id]: Math.max(
            prev[activeQuiz.id] ?? activeQuiz.bestScore ?? 0,
            result.scorePercent
          ),
        }));
        setAttemptResult(result);
        if (!mockMode) {
          setResumeUrl("");
          if(result.attemptId) window.history.replaceState(null, "", "/quizzes?attempt="+result.attemptId);
        }
        if (!mockMode) {
          void fetchQuizAttempts()
            .then((rows) => setAttempts(rows))
            .catch(() => {});
        }
      } catch (err) {
        setSubmitError(extractApiErrorMessage(err).message);
      } finally {
        setSubmitting(false);
      }
    },
    [activeQuiz, elapsedSeconds, mockMode, quizMode, submitting, runId]
  );

  useEffect(() => {
    if (!activeQuiz || attemptResult) {
      return;
    }

    const interval = setInterval(() => {
      setElapsedSeconds(Math.max(0, Math.floor((Date.now() - startedAt.current) / 1000)));
    }, 1000);

    return () => clearInterval(interval);
  }, [activeQuiz, attemptResult]);

  const timeLimitSeconds = activeQuiz?.timeLimitSeconds ?? null;
  useEffect(() => {
    if (
      !activeQuiz ||
      attemptResult ||
      !timeLimitSeconds ||
      elapsedSeconds < timeLimitSeconds ||
      submitting ||
      autoSubmittedRef.current
    ) {
      return;
    }

    const currentQuestion = activeQuiz.questions[questionIndex];
    let mergedAnswers = answers;
    let mergedTextAnswers = textAnswers;
    if (currentQuestion) {
      const hasOpts = currentQuestion.options.length > 0;
      if (hasOpts && selectedOption !== null) {
        mergedAnswers = { ...answers, [currentQuestion.id]: selectedOption };
      } else if (!hasOpts && textAnswer.trim()) {
        mergedTextAnswers = {
          ...textAnswers,
          [currentQuestion.id]: textAnswer.trim(),
        };
      }
    }
    const timer = window.setTimeout(() => {
      autoSubmittedRef.current = true;
      void submitFinalAnswers(mergedAnswers, mergedTextAnswers);
    }, 0);
    return () => window.clearTimeout(timer);
  }, [
    activeQuiz,
    answers,
    attemptResult,
    elapsedSeconds,
    questionIndex,
    selectedOption,
    submitFinalAnswers,
    submitting,
    textAnswer,
    textAnswers,
    timeLimitSeconds,
  ]);

  useEffect(() => {
    if (!runId || !activeQuiz || submitting || attemptResult) return;
    const question = activeQuiz.questions[questionIndex];
    if (!question) return;
    const timer = window.setTimeout(() => {
      draftVersion.current = draftVersion.current.then(async version => {
        try {
          const next = await saveQuizDraft(activeQuiz.id, {
            runId, mode: quizMode, elapsedSeconds: 0, version, index: questionIndex,
            answers: selectedOption === null ? answers : {...answers, [question.id]: selectedOption},
            textAnswers: question.options.length ? textAnswers : {...textAnswers, [question.id]: textAnswer}
          });
          setDraftWarning("");
          return next;
        } catch (error) {
          setDraftWarning("Draft not saved. " + extractApiErrorMessage(error).message);
          return version;
        }
      });
    }, selectedOption === null ? 250 : 0);
    return () => window.clearTimeout(timer);
  }, [answers, textAnswers, questionIndex, selectedOption, textAnswer, activeQuiz, quizMode, runId, submitting, attemptResult]);



  function exitQuiz() {
    setActiveQuiz(null);
    if (!mockMode) setResumeUrl("");
  }



  function toggleQuestionType(qtype: QuizQuestionType) {
    setGenTypes((prev) =>
      prev.includes(qtype)
        ? prev.length > 1
          ? prev.filter((item) => item !== qtype)
          : prev
        : [...prev, qtype]
    );
  }

  async function handleGenerateCustomQuiz(e: FormEvent<HTMLFormElement>) {
    e.preventDefault();
    if (!genLectureId || generatingQuiz) {
      return;
    }
    setGeneratingQuiz(true);
    setLoadError("");
    try {
      const parsedTime = Number.parseInt(genTimeMinutes, 10);
      const created = await generateQuiz({
        lectureId: genLectureId,
        topic: genTopic.trim() || undefined,
        difficulty: genDifficulty,
        questionCount: genCount,
        questionTypes: genTypes,
        timeLimitMinutes:
          !Number.isNaN(parsedTime) && parsedTime > 0 ? parsedTime : null,
        mode: genMode,
      });
      setQuizzes((prev) => [created, ...prev]);
      setBuilderOpen(false);
      startQuiz(created, genMode);
    } catch (err) {
      setLoadError(extractApiErrorMessage(err).message);
    } finally {
      setGeneratingQuiz(false);
    }
  }

  async function handleCheckAnswer() {
    if (!activeQuiz || checking) {
      return;
    }
    const currentQuestion = activeQuiz.questions[questionIndex];
    const hasOptions = currentQuestion.options.length > 0;
    if (hasOptions && selectedOption === null) {
      return;
    }
    if (!hasOptions && !textAnswer.trim()) {
      return;
    }

    setSubmitError("");

    if (
      mockMode &&
      hasOptions &&
      currentQuestion.correctIndex !== undefined &&
      currentQuestion.correctIndex !== null
    ) {
      setAnswers((prev) => ({
        ...prev,
        [currentQuestion.id]: selectedOption!,
      }));
      setCheckedResult({
        questionId: currentQuestion.id,
        selectedIndex: selectedOption,
        correctIndex: currentQuestion.correctIndex,
        isCorrect: selectedOption === currentQuestion.correctIndex,
        explanation: currentQuestion.explanation ?? "",
        sourceRef: currentQuestion.sourceRef,
      });
      return;
    }

    setChecking(true);
    try {
      const result = await checkQuizQuestion({
        quizId: activeQuiz.id,
        questionId: currentQuestion.id,
        selectedIndex: hasOptions ? selectedOption : null,
        answerText: !hasOptions ? textAnswer.trim() : null,
      });
      if (hasOptions && selectedOption !== null) {
        setAnswers((prev) => ({
          ...prev,
          [currentQuestion.id]: selectedOption,
        }));
      } else {
        setTextAnswers((prev) => ({
          ...prev,
          [currentQuestion.id]: textAnswer.trim(),
        }));
      }
      setCheckedResult(result);
    } catch (err) {
      setSubmitError(extractApiErrorMessage(err).message);
    } finally {
      setChecking(false);
    }
  }

  async function handleNextQuestion() {
    if (!activeQuiz) {
      return;
    }

    const currentQuestion = activeQuiz.questions[questionIndex];
    const hasOptions = currentQuestion.options.length > 0;
    let updatedAnswers = answers;
    let updatedTextAnswers = textAnswers;

    if (quizMode === "exam") {
      if (hasOptions && selectedOption !== null) {
        updatedAnswers = { ...answers, [currentQuestion.id]: selectedOption };
        setAnswers(updatedAnswers);
      } else if (!hasOptions && textAnswer.trim()) {
        updatedTextAnswers = {
          ...textAnswers,
          [currentQuestion.id]: textAnswer.trim(),
        };
        setTextAnswers(updatedTextAnswers);
      }
    }

    if (questionIndex + 1 >= activeQuiz.questions.length) {
      await submitFinalAnswers(updatedAnswers, updatedTextAnswers);
      return;
    }

    setQuestionIndex((prev) => prev + 1);
    setSelectedOption(null);
    setTextAnswer("");
    setCheckedResult(null);
    setSubmitError("");
  }

  if (!activeQuiz) {
    return (
      <div className="space-y-6">
        <div className="flex flex-col gap-3 sm:flex-row sm:items-center sm:justify-between">
          <div>
            <h1 className="text-3xl font-bold text-foreground">Quizzes</h1>
            <p className="mt-1.5 text-muted-foreground">
              Practice on your own or try a timed self-test. Opening an unfinished quiz resumes its saved mode and timer.
            </p>
          </div>

          {!mockMode && lectures.length > 0 && (
            <Button
              type="button"
              variant={builderOpen ? "secondary" : "default"}
              onClick={() => setBuilderOpen((prev) => !prev)}
            >
              <Plus size={16} />
              Custom Quiz Builder
            </Button>
          )}
        </div>

        {!mockMode && lectures.length > 0 && <CourseExam lectures={lectures} onCreated={quiz=>setQuizzes(old=>[quiz,...old])} />}
        {builderOpen && (
          <Card className="rounded-2xl py-5 shadow-sm">
            <CardHeader className="px-5">
              <CardTitle className="text-base font-semibold">
                Configure Custom Quiz or Timed Exam
              </CardTitle>
              <CardDescription>
                Choose lecture, topic focus, question types, difficulty, and optional time limit.
              </CardDescription>
            </CardHeader>
            <CardContent className="px-5">
              <form onSubmit={handleGenerateCustomQuiz} className="space-y-4">
                <div className="grid gap-3 md:grid-cols-3">
                  <div className="space-y-1">
                    <label
                      htmlFor="quiz-gen-lecture"
                      className="text-xs font-medium text-muted-foreground"
                    >
                      Lecture
                    </label>
                    <select
                      id="quiz-gen-lecture"
                      value={genLectureId}
                      onChange={(e) => setGenLectureId(e.target.value)}
                      className="h-9 w-full rounded-lg border border-input bg-background px-3 text-sm"
                    >
                      {lectures.map((lec) => (
                        <option key={lec.id} value={lec.id}>
                          {lec.title}
                        </option>
                      ))}
                    </select>
                  </div>

                  <div className="space-y-1">
                    <label
                      htmlFor="quiz-gen-topic"
                      className="text-xs font-medium text-muted-foreground"
                    >
                      Topic Focus (Optional)
                    </label>
                    <Input
                      id="quiz-gen-topic"
                      value={genTopic}
                      onChange={(e) => setGenTopic(e.target.value)}
                      placeholder="e.g. Backpropagation"
                    />
                  </div>

                  <div className="grid grid-cols-3 gap-2">
                    <div className="space-y-1">
                      <label
                        htmlFor="quiz-gen-diff"
                        className="text-xs font-medium text-muted-foreground"
                      >
                        Difficulty
                      </label>
                      <select
                        id="quiz-gen-diff"
                        value={genDifficulty}
                        onChange={(e) =>
                          setGenDifficulty(
                            e.target.value as "Easy" | "Medium" | "Hard"
                          )
                        }
                        className="h-9 w-full rounded-lg border border-input bg-background px-2 text-xs"
                      >
                        <option value="Easy">Easy</option>
                        <option value="Medium">Medium</option>
                        <option value="Hard">Hard</option>
                      </select>
                    </div>

                    <div className="space-y-1">
                      <label
                        htmlFor="quiz-gen-count"
                        className="text-xs font-medium text-muted-foreground"
                      >
                        Questions
                      </label>
                      <Input
                        id="quiz-gen-count"
                        type="number"
                        min={1}
                        max={20}
                        value={genCount}
                        onChange={(e) =>
                          setGenCount(
                            Math.min(20, Math.max(1, Number(e.target.value) || 5))
                          )
                        }
                      />
                    </div>

                    <div className="space-y-1">
                      <label
                        htmlFor="quiz-gen-time"
                        className="text-xs font-medium text-muted-foreground"
                      >
                        Minutes
                      </label>
                      <Input
                        id="quiz-gen-time"
                        type="number"
                        min={1}
                        max={180}
                        placeholder="No limit"
                        value={genTimeMinutes}
                        onChange={(e) => setGenTimeMinutes(e.target.value)}
                      />
                    </div>
                  </div>
                </div>

                <div className="flex flex-wrap items-center justify-between gap-3">
                  <div className="flex flex-wrap items-center gap-2">
                    <span className="text-xs font-medium text-muted-foreground">
                      Types:
                    </span>
                    {QUESTION_TYPE_OPTIONS.map((opt) => (
                      <Button
                        key={opt.value}
                        type="button"
                        size="xs"
                        variant={
                          genTypes.includes(opt.value) ? "default" : "outline"
                        }
                        onClick={() => toggleQuestionType(opt.value)}
                      >
                        {opt.label}
                      </Button>
                    ))}
                  </div>

                  <div className="flex items-center gap-2">
                    <select
                      aria-label="Generated Assessment Format"
                      value={genMode}
                      onChange={(e) =>
                        setGenMode(e.target.value as QuizAttemptMode)
                      }
                      className="h-9 rounded-lg border border-input bg-background px-2.5 text-xs"
                    >
                      <option value="practice">Practice Format</option>
                      <option value="exam">Timed Exam Format</option>
                    </select>
                    <Button type="submit" disabled={generatingQuiz}>
                      {generatingQuiz && (
                        <Loader2 size={14} className="animate-spin" />
                      )}
                      Generate Assessment
                    </Button>
                  </div>
                </div>
              </form>
            </CardContent>
          </Card>
        )}

        {loadError && (
          <p
            role="alert"
            className="rounded-xl border border-destructive/30 bg-destructive/10 px-4 py-3 text-sm text-destructive"
          >
            {loadError}
          </p>
        )}

        {loading ? (
          <Card className="rounded-2xl py-12 text-center shadow-sm">
            <CardContent className="flex items-center justify-center gap-2 text-sm text-muted-foreground">
              <Loader2 size={18} className="animate-spin text-primary" />
              Loading practice quizzes...
            </CardContent>
          </Card>
        ) : quizzes.length === 0 ? (
          <Card className="rounded-2xl py-12 text-center shadow-sm">
            <CardContent className="space-y-3 px-6">
              <Sparkles size={28} className="mx-auto text-primary" />
              <h2 className="text-lg font-semibold text-foreground">
                No quizzes generated yet
              </h2>
              <p className="text-sm text-muted-foreground">
                Upload a lecture with Quiz generation enabled or use Custom Quiz Builder above.
              </p>
            </CardContent>
          </Card>
        ) : (
          <div className="grid gap-5 md:grid-cols-2 xl:grid-cols-3">
            {quizzes.map((quiz) => {
              const best = bestScores[quiz.id] ?? quiz.bestScore ?? undefined;
              return (
                <Card
                  key={quiz.id}
                  className="flex flex-col justify-between rounded-2xl py-5 shadow-sm transition hover:ring-primary/40 hover:shadow-md"
                >
                  <CardHeader className="space-y-2.5 px-5">
                    <div className="flex items-center justify-between gap-2">
                      <Badge variant="secondary">{quiz.subject}</Badge>
                      <div className="flex items-center gap-1.5">
                        {quiz.topic && (
                          <Badge variant="outline">{quiz.topic}</Badge>
                        )}
                        <Badge variant="outline">{quiz.difficulty}</Badge>
                      </div>
                    </div>

                    <CardTitle className="text-lg font-semibold">
                      {quiz.title}
                    </CardTitle>
                    <CardDescription>{quiz.lectureTitle}</CardDescription>
                  </CardHeader>

                  <CardContent className="px-5">
                    <div className="flex flex-wrap items-center gap-4 text-xs text-muted-foreground">
                      <span className="inline-flex items-center gap-1">
                        <ClipboardCheck size={14} className="text-primary" />
                        {quiz.questions.length} questions
                      </span>
                      <span className="inline-flex items-center gap-1">
                        <Clock3 size={14} className="text-primary" />
                        {quiz.timeLimitSeconds
                          ? `${Math.round(quiz.timeLimitSeconds / 60)} min timed`
                          : `~${quiz.estimatedMinutes} min`}
                      </span>
                      {best !== undefined && best !== null && (
                        <Badge variant="default">Best: {best}%</Badge>
                      )}
                    </div>
                  </CardContent>

                  <CardFooter className="flex gap-2 bg-transparent px-5 pt-3">
                    <Button
                      type="button"
                      onClick={() => startQuiz(quiz, "practice")}
                      className="flex-1 rounded-xl"
                    >
                      Practice
                      <ArrowRight size={15} />
                    </Button>
                    <Button
                      type="button"
                      variant="outline"
                      onClick={() => startQuiz(quiz, "exam")}
                      className="rounded-xl"
                    >
                      Exam Mode
                    </Button>
                  </CardFooter>
                </Card>
              );
            })}
          </div>
        )}

        {attempts.length > 0 && (
          <Card className="rounded-2xl py-5 shadow-sm">
            <CardHeader className="px-5">
              <CardTitle className="flex items-center gap-2 text-base font-semibold">
                <History size={16} className="text-primary" />
                Recent Performance History &amp; Weak Topics
              </CardTitle>
            </CardHeader>
            <CardContent className="space-y-2.5 px-5">
              {historyLimit < attempts.length && <Button variant="outline" onClick={()=>setHistoryLimit(n=>n+10)}>Show more attempts</Button>}
              {attempts.slice(0, historyLimit).map((item) => (
                <div
                  key={item.id}
                  className="flex flex-wrap items-center justify-between gap-2 rounded-xl border border-border bg-muted/20 p-3 text-sm"
                >
                  <div>
                    <p className="font-medium text-foreground">
                      {item.quizTitle}
                    </p>
                    <p className="text-xs text-muted-foreground">
                      {item.subject} · {item.mode} · {item.correctCount}/
                      {item.totalQuestions} correct · {formatDuration(item.elapsedSeconds)}
                    </p>
                    {!mockMode && <a className="text-primary underline" href={"/quizzes?attempt="+item.id}>Review this attempt</a>}
                    {item.counted === false && <p>Excluded from automatic progress</p>}
                    {item.missed?.map(result => {
                      const quiz = quizzes.find(q => q.id === item.quizId);
                      const question = quiz?.questions.find(q => q.id === result.questionId);
                      if (!quiz || !question) return null;
                      return <details key={result.questionId} className="mt-2 max-w-xl">
                        <summary className="cursor-pointer">Review missed question · {result.sourceRef}</summary>
                        <p>{question.question}</p>
                        <p className="mt-2">Your answer was {result.answerText || question.options[result.selectedIndex ?? -1] || "blank"}</p>
                        <p>Expected {result.correctAnswer}</p>
                        <p>{result.explanation}</p>
                        <Button variant="outline" size="sm" onClick={() => startQuiz(quiz, "practice")}>Retry this quiz</Button>
                      </details>;
                    })}
                    {item.weakTopics.length > 0 && (
                      <div className="mt-1 flex flex-wrap items-center gap-1.5">
                        <span className="inline-flex items-center gap-1 text-[11px] text-amber-600 dark:text-amber-400">
                          <AlertTriangle size={11} />
                          Review:
                        </span>
                        {item.weakTopics.map((wt) => (
                          <Badge key={`${item.id}-${wt}`} variant="outline" className="text-[10px]">
                            {wt}
                          </Badge>
                        ))}
                      </div>
                    )}
                  </div>
                  <Badge
                    variant={item.scorePercent >= 75 ? "default" : "secondary"}
                  >
                    {item.scorePercent}%
                  </Badge>
                </div>
              ))}
            </CardContent>
          </Card>
        )}
      </div>
    );
  }

  if (attemptResult) {
    const correctCount = attemptResult.correctCount;
    const totalCount =
      attemptResult.totalQuestions || activeQuiz.questions.length;
    const scorePercent = attemptResult.scorePercent;
    const resultMap = new Map(
      (attemptResult.results ?? []).map((item) => [item.questionId, item])
    );

    return (
      <div className="mx-auto max-w-3xl space-y-6">
        <Card className="rounded-2xl py-8 text-center shadow-sm">
          <CardContent className="space-y-4 px-6">
            <div className="mx-auto flex h-14 w-14 items-center justify-center rounded-2xl bg-primary/10 text-primary">
              <Award size={28} />
            </div>

            <div>
              <div className="flex items-center justify-center gap-2">
                <Badge variant="secondary">{activeQuiz.lectureTitle}</Badge>
                <Badge variant="outline">
                  {quizMode === "exam" ? "Exam Mode" : "Practice Mode"}
                </Badge>
              </div>
              <h1 className="mt-3 text-3xl font-bold text-foreground">
                You scored {scorePercent}%
              </h1>
              <p className="mt-1 text-sm text-muted-foreground">
                {correctCount} of {totalCount} correct · Completed in{" "}
                {formatDuration(elapsedSeconds)}
              </p>

              {attemptResult.counted === false && <p className="mt-2 text-sm" role="status">This score is excluded from automatic progress. Review written responses or flagged items below.</p>}
              {attemptResult.weakTopics && attemptResult.weakTopics.length > 0 && (
                <div className="mt-3 flex flex-wrap items-center justify-center gap-1.5">
                  <span className="text-xs text-muted-foreground">
                    Weak areas identified:
                  </span>
                  {attemptResult.weakTopics.map((topic) => (
                    <Badge key={topic} variant="destructive">
                      {topic}
                    </Badge>
                  ))}
                </div>
              )}
            </div>

            <div className="flex flex-wrap justify-center gap-3 pt-2">
              <Button type="button" onClick={() => startQuiz(activeQuiz, quizMode)}>
                <RotateCcw size={15} />
                Retake Quiz
              </Button>
              <Button
                type="button"
                variant="outline"
                onClick={exitQuiz}
              >
                All Quizzes
              </Button>
            </div>
          </CardContent>
        </Card>

        <div className="space-y-3">
          <h2 className="text-lg font-semibold text-foreground">
            Answer Breakdown
          </h2>

          {activeQuiz.questions.map((question, idx) => {
            const graded = resultMap.get(question.id);
            const hasOptions = question.options.length > 0;
            const userChoice = graded ? graded.selectedIndex : answers[question.id];
            const userText = graded ? graded.answerText : textAnswers[question.id];
            const resolvedCorrectIndex =
              graded?.correctIndex ?? question.correctIndex ?? 0;
            const resolvedCorrectAnswer =
              graded?.correctAnswer ??
              (hasOptions ? question.options[resolvedCorrectIndex] : "");
            const resolvedExplanation =
              graded?.explanation ?? question.explanation ?? "";
            const isCorrect =
              graded?.isCorrect ?? userChoice === resolvedCorrectIndex;

            return (
              <Card key={question.id} className="rounded-2xl py-4 shadow-sm">
                <CardContent className="space-y-2 px-5">
                  <div className="flex items-start justify-between gap-3">
                    <p className="font-medium text-foreground">
                      {idx + 1}. {question.question}
                    </p>
                    {isCorrect ? (
                      <CheckCircle2
                        size={18}
                        className="shrink-0 text-emerald-600 dark:text-emerald-400"
                      />
                    ) : (
                      <XCircle
                        size={18}
                        className="shrink-0 text-destructive"
                      />
                    )}
                  </div>

                  <p className="text-xs text-muted-foreground">
                    Your answer:{" "}
                    <span className="font-medium text-foreground">
                      {hasOptions
                        ? userChoice !== undefined && userChoice !== null
                          ? question.options[userChoice]
                          : "Unanswered"
                        : userText || "Unanswered"}
                    </span>{" "}
                    · Correct:{" "}
                    <span className="font-medium text-emerald-600 dark:text-emerald-400">
                      {resolvedCorrectAnswer}
                    </span>
                  </p>

                  {!hasOptions && !isCorrect && userText && question.questionType !== "numerical" && (
                    <p className="text-sm text-muted-foreground">
                      No exact match. Compare the ideas in your answer with the source. Different wording can still be valid.
                    </p>
                  )}
                  {graded && !mockMode && attemptResult.attemptId && <AnswerReview result={graded} question={question} attempt={attemptResult}
                    onPractice={quiz => {setQuizzes(items=>[quiz,...items]); void startQuiz(quiz,"practice");}}
                    onChange={updated=>{
                      setAttemptResult(updated);
                      void fetchQuizAttempts().then(setAttempts).catch(()=>{});
                      void fetchQuizzes().then(items=>{
                        setQuizzes(items);
                        setBestScores({});
                      }).catch(()=>{});
                    }} />}
                  {resolvedExplanation && (
                    <p className="rounded-lg bg-muted/50 p-3 text-xs leading-5 text-muted-foreground">
                      {resolvedExplanation}
                    </p>
                  )}
                </CardContent>
              </Card>
            );
          })}
        </div>
      </div>
    );
  }

  const currentQuestion = activeQuiz.questions[questionIndex];
  if (!currentQuestion) {
    return (
      <Card className="mx-auto max-w-xl rounded-2xl py-10 text-center shadow-sm">
        <CardContent className="space-y-4 px-6">
          <p className="text-sm text-muted-foreground">
            This quiz does not contain any questions yet.
          </p>
          <Button
            type="button"
            variant="outline"
            onClick={exitQuiz}
          >
            All Quizzes
          </Button>
        </CardContent>
      </Card>
    );
  }
  const hasOptions = currentQuestion.options.length > 0;
  const isChecked = checkedResult !== null;
  const canCheckOrProceed = hasOptions
    ? selectedOption !== null
    : textAnswer.trim().length > 0;
  const progressValue = Math.round(
    ((questionIndex + (isChecked || quizMode === "exam" ? 1 : 0)) /
      activeQuiz.questions.length) *
      100
  );
  const remainingSeconds =
    timeLimitSeconds !== null
      ? Math.max(0, timeLimitSeconds - elapsedSeconds)
      : null;

  return (
    <div className="mx-auto max-w-3xl space-y-6">
      <div className="flex flex-wrap items-center justify-between gap-3">
        <div>
          <div className="flex flex-wrap items-center gap-2">
            <Badge variant="secondary">{activeQuiz.lectureTitle}</Badge>
            <Badge variant="outline">
              {quizMode === "exam" ? "Exam Mode" : "Practice Mode"}
            </Badge>
            {currentQuestion.questionType && (
              <Badge variant="outline" className="uppercase">
                {currentQuestion.questionType.replace("_", " ")}
              </Badge>
            )}
          </div>
          <h1 className="mt-2 text-2xl font-bold text-foreground">
            {activeQuiz.title}
          </h1>
        </div>

        <div className="flex items-center gap-3">
          <Badge
            variant={
              remainingSeconds !== null && remainingSeconds <= 30
                ? "destructive"
                : "outline"
            }
            className="gap-1.5 px-3 py-1"
          >
            <Clock3 size={14} />
            {remainingSeconds !== null
              ? `Remaining ${formatDuration(remainingSeconds)}`
              : formatDuration(elapsedSeconds)}
          </Badge>
          <Button
            type="button"
            variant="ghost"
            size="sm"
            onClick={exitQuiz}
          >
            Exit
          </Button>
        </div>
      </div>

      <div className="space-y-2">
        <div className="flex items-center justify-between text-xs text-muted-foreground">
          <span>
            Question {questionIndex + 1} of {activeQuiz.questions.length}
          </span>
          <span>Source: {currentQuestion.sourceRef}</span>
          {currentQuestion.sourceRevision != null && lectures.some(item =>
            item.id === currentQuestion.sourceDocumentId && item.sourceRevision != null &&
            currentQuestion.sourceRevision !== item.sourceRevision
          ) && <span role="status">This question uses an earlier transcript. Check its source after answering.</span>}
        </div>
        <Progress aria-label="Quiz progress" value={progressValue} />
      </div>

      <Card className="rounded-2xl py-6 shadow-sm">
        <CardContent className="space-y-5 px-6">
          <h2 className="text-lg font-semibold leading-snug text-foreground">
            {currentQuestion.question}
          </h2>

          {hasOptions ? (
            <div className="space-y-2.5">
              {currentQuestion.options.map((option, idx) => {
                const isSelected = selectedOption === idx;
                const isCorrectOption =
                  isChecked && idx === checkedResult.correctIndex;

                let optionStyle =
                  "border-border bg-card hover:border-primary/50 hover:bg-muted/40";
                if (isChecked) {
                  if (isCorrectOption) {
                    optionStyle =
                      "border-emerald-500 bg-emerald-500/10 text-emerald-700 dark:text-emerald-300";
                  } else if (isSelected) {
                    optionStyle =
                      "border-destructive bg-destructive/10 text-destructive";
                  }
                } else if (isSelected) {
                  optionStyle = "border-primary bg-primary/10 text-foreground";
                }

                return (
                  <button
                    key={`${currentQuestion.id}-opt-${idx}`}
                    type="button"
                    disabled={isChecked || submitting || remainingSeconds === 0}
                    onClick={() => setSelectedOption(idx)}
                    className={`flex w-full items-center gap-3 rounded-xl border p-4 text-left text-sm transition ${optionStyle}`}
                  >
                    <span className="flex h-7 w-7 shrink-0 items-center justify-center rounded-lg border border-current/25 text-xs font-semibold">
                      {String.fromCharCode(65 + idx)}
                    </span>
                    <span className="flex-1 font-medium">{option}</span>
                  </button>
                );
              })}
            </div>
          ) : (
            <div className="space-y-2">
              <label
                htmlFor="open-answer-input"
                className="text-xs font-medium text-muted-foreground"
              >
                Your Written Answer
              </label>
              <Textarea
                id="open-answer-input"
                rows={currentQuestion.questionType === "long_answer" ? 5 : 3}
                disabled={isChecked || submitting || remainingSeconds === 0}
                value={textAnswer}
                onChange={(e) => setTextAnswer(e.target.value)}
                placeholder="Type your response grounded in the lecture..."
              />
            </div>
          )}

          {isChecked && (
            <div className="rounded-xl border border-border bg-muted/40 p-4 text-sm">
              <p className="font-semibold text-foreground">
                {checkedResult.isCorrect ? "Correct!" : "Not quite"}
              </p>
              <p className="mt-1 text-xs leading-5 text-muted-foreground">
                {checkedResult.explanation}
              </p>
            </div>
          )}

          {draftWarning && !submitError && <p role="alert">{draftWarning}</p>}
          {remainingSeconds === 0 && submitError && <Button onClick={() => submitFinalAnswers(answers, textAnswers)}>Retry submission</Button>}
          {submitError && (
            <p
              role="alert"
              className="rounded-lg border border-destructive/30 bg-destructive/10 px-3 py-2 text-xs text-destructive"
            >
              {submitError}
            </p>
          )}

          <div className="flex justify-end pt-1">
            {quizMode === "practice" ? (
              !isChecked ? (
                <Button
                  type="button"
                  disabled={!canCheckOrProceed || checking}
                  onClick={() => void handleCheckAnswer()}
                  className="rounded-xl px-5"
                >
                  {checking && <Loader2 size={15} className="animate-spin" />}
                  Check Answer
                </Button>
              ) : (
                <Button
                  type="button"
                  disabled={submitting}
                  onClick={() => void handleNextQuestion()}
                  className="rounded-xl px-5"
                >
                  {submitting && <Loader2 size={15} className="animate-spin" />}
                  {questionIndex + 1 >= activeQuiz.questions.length
                    ? "Finish Quiz"
                    : "Next Question"}
                  <ArrowRight size={15} />
                </Button>
              )
            ) : (
              <Button
                type="button"
                disabled={!canCheckOrProceed || submitting}
                onClick={() => void handleNextQuestion()}
                className="rounded-xl px-5"
              >
                {submitting && <Loader2 size={15} className="animate-spin" />}
                {questionIndex + 1 >= activeQuiz.questions.length
                  ? "Submit Exam"
                  : "Save & Next"}
                <ArrowRight size={15} />
              </Button>
            )}
          </div>
        </CardContent>
      </Card>
    </div>
  );
}
