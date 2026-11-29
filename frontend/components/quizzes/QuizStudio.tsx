"use client";

import { useEffect, useState } from "react";
import {
  ArrowRight,
  Award,
  CheckCircle2,
  ClipboardCheck,
  Clock3,
  Loader2,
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
import { Progress } from "@/components/ui/progress";
import { extractApiErrorMessage, isMockModeEnabled } from "@/lib/api-client";
import { quizzesData } from "@/lib/mock-data";
import {
  checkQuizQuestion,
  fetchQuizzes,
  submitQuizAttempt,
} from "@/lib/services/study-service";
import type { QuizQuestionResult, SubmitQuizResponse } from "@/types/api";
import type { Quiz } from "@/types/study";

export interface QuizStudioProps {
  initialLectureId?: string;
}

type QuizAttemptMode = "practice" | "exam";

function formatDuration(seconds: number): string {
  const mins = Math.floor(seconds / 60);
  const secs = seconds % 60;
  return `${mins}:${secs.toString().padStart(2, "0")}`;
}

export default function QuizStudio({ initialLectureId }: QuizStudioProps) {
  const mockMode = isMockModeEnabled();

  const [quizzes, setQuizzes] = useState<Quiz[]>(() =>
    mockMode ? quizzesData : []
  );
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
  const [checkedResult, setCheckedResult] = useState<QuizQuestionResult | null>(
    null
  );
  const [checking, setChecking] = useState(false);
  const [submitting, setSubmitting] = useState(false);
  const [submitError, setSubmitError] = useState("");
  const [answers, setAnswers] = useState<Record<string, number>>({});
  const [attemptResult, setAttemptResult] = useState<SubmitQuizResponse | null>(
    null
  );
  const [elapsedSeconds, setElapsedSeconds] = useState(0);
  const [bestScores, setBestScores] = useState<Record<string, number>>({});

  useEffect(() => {
    if (mockMode) {
      return;
    }

    let cancelled = false;
    void fetchQuizzes()
      .then((loadedQuizzes) => {
        if (cancelled) {
          return;
        }
        setQuizzes(loadedQuizzes);
        if (initialLectureId) {
          const match = loadedQuizzes.find(
            (q) => q.lectureId === initialLectureId
          );
          if (match) {
            setActiveQuiz(match);
          }
        }
        setLoadError("");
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
  }, [initialLectureId, mockMode]);

  useEffect(() => {
    if (!activeQuiz || attemptResult) {
      return;
    }

    const interval = setInterval(() => {
      setElapsedSeconds((prev) => prev + 1);
    }, 1000);

    return () => clearInterval(interval);
  }, [activeQuiz, attemptResult]);

  function startQuiz(quiz: Quiz, mode: QuizAttemptMode = quizMode) {
    setQuizMode(mode);
    setActiveQuiz(quiz);
    setQuestionIndex(0);
    setSelectedOption(null);
    setCheckedResult(null);
    setChecking(false);
    setSubmitting(false);
    setSubmitError("");
    setAnswers({});
    setAttemptResult(null);
    setElapsedSeconds(0);
  }

  async function handleCheckAnswer() {
    if (!activeQuiz || selectedOption === null || checking) {
      return;
    }
    const currentQuestion = activeQuiz.questions[questionIndex];
    setSubmitError("");

    if (
      mockMode &&
      currentQuestion.correctIndex !== undefined &&
      currentQuestion.correctIndex !== null
    ) {
      setAnswers((prev) => ({ ...prev, [currentQuestion.id]: selectedOption }));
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
        selectedIndex: selectedOption,
      });
      setAnswers((prev) => ({ ...prev, [currentQuestion.id]: selectedOption }));
      setCheckedResult(result);
    } catch (err) {
      setSubmitError(extractApiErrorMessage(err).message);
    } finally {
      setChecking(false);
    }
  }

  async function submitFinalAnswers(finalAnswers: Record<string, number>) {
    if (!activeQuiz || submitting) {
      return;
    }
    setSubmitting(true);
    setSubmitError("");
    try {
      const result = await submitQuizAttempt({
        quizId: activeQuiz.id,
        answers: finalAnswers,
        elapsedSeconds,
      });
      setBestScores((prev) => ({
        ...prev,
        [activeQuiz.id]: Math.max(prev[activeQuiz.id] ?? 0, result.scorePercent),
      }));
      setAttemptResult(result);
    } catch (err) {
      setSubmitError(extractApiErrorMessage(err).message);
    } finally {
      setSubmitting(false);
    }
  }

  async function handleNextQuestion() {
    if (!activeQuiz) {
      return;
    }

    let updatedAnswers = answers;
    if (quizMode === "exam" && selectedOption !== null) {
      const currentQuestion = activeQuiz.questions[questionIndex];
      updatedAnswers = { ...answers, [currentQuestion.id]: selectedOption };
      setAnswers(updatedAnswers);
    }

    if (questionIndex + 1 >= activeQuiz.questions.length) {
      await submitFinalAnswers(updatedAnswers);
      return;
    }

    setQuestionIndex((prev) => prev + 1);
    setSelectedOption(null);
    setCheckedResult(null);
    setSubmitError("");
  }

  if (!activeQuiz) {
    return (
      <div className="space-y-6">
        <div>
          <h1 className="text-3xl font-bold text-foreground">Quizzes</h1>
          <p className="mt-1.5 text-muted-foreground">
            Test your comprehension with AI-generated practice quizzes and instant explanations.
          </p>
        </div>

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
                Upload a lecture with Quiz generation enabled to create practice quizzes.
              </p>
            </CardContent>
          </Card>
        ) : (
          <div className="grid gap-5 md:grid-cols-2 xl:grid-cols-3">
            {quizzes.map((quiz) => {
              const best = bestScores[quiz.id];
              return (
                <Card
                  key={quiz.id}
                  className="flex flex-col justify-between rounded-2xl py-5 shadow-sm transition hover:ring-primary/40 hover:shadow-md"
                >
                  <CardHeader className="space-y-2.5 px-5">
                    <div className="flex items-center justify-between gap-2">
                      <Badge variant="secondary">{quiz.subject}</Badge>
                      <Badge variant="outline">{quiz.difficulty}</Badge>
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
                        ~{quiz.estimatedMinutes} min
                      </span>
                      {best !== undefined && (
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
      </div>
    );
  }

  if (attemptResult) {
    const correctCount = attemptResult.correctCount;
    const totalCount = attemptResult.totalQuestions || activeQuiz.questions.length;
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
            </div>

            <div className="flex flex-wrap justify-center gap-3 pt-2">
              <Button type="button" onClick={() => startQuiz(activeQuiz, quizMode)}>
                <RotateCcw size={15} />
                Retake Quiz
              </Button>
              <Button
                type="button"
                variant="outline"
                onClick={() => setActiveQuiz(null)}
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
            const userChoice = graded?.selectedIndex ?? answers[question.id];
            const resolvedCorrectIndex =
              graded?.correctIndex ?? question.correctIndex ?? 0;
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
                      {userChoice !== undefined && userChoice !== null
                        ? question.options[userChoice]
                        : "Unanswered"}
                    </span>{" "}
                    · Correct:{" "}
                    <span className="font-medium text-emerald-600 dark:text-emerald-400">
                      {question.options[resolvedCorrectIndex]}
                    </span>
                  </p>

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
  const isChecked = checkedResult !== null;
  const progressValue = Math.round(
    ((questionIndex + (isChecked || quizMode === "exam" ? 1 : 0)) /
      activeQuiz.questions.length) *
      100
  );

  return (
    <div className="mx-auto max-w-3xl space-y-6">
      <div className="flex flex-wrap items-center justify-between gap-3">
        <div>
          <div className="flex flex-wrap items-center gap-2">
            <Badge variant="secondary">{activeQuiz.lectureTitle}</Badge>
            <Badge variant="outline">
              {quizMode === "exam" ? "Exam Mode" : "Practice Mode"}
            </Badge>
          </div>
          <h1 className="mt-2 text-2xl font-bold text-foreground">
            {activeQuiz.title}
          </h1>
        </div>

        <div className="flex items-center gap-3">
          <Badge variant="outline" className="gap-1.5 px-3 py-1">
            <Clock3 size={14} />
            {formatDuration(elapsedSeconds)}
          </Badge>
          <Button
            type="button"
            variant="ghost"
            size="sm"
            onClick={() => setActiveQuiz(null)}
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
        </div>
        <Progress value={progressValue} />
      </div>

      <Card className="rounded-2xl py-6 shadow-sm">
        <CardContent className="space-y-5 px-6">
          <h2 className="text-lg font-semibold leading-snug text-foreground">
            {currentQuestion.question}
          </h2>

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
                  disabled={isChecked || submitting}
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
                  disabled={selectedOption === null || checking}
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
                disabled={selectedOption === null || submitting}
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
