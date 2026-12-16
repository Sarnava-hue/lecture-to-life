"use client";

import { useEffect, useState, useSyncExternalStore } from "react";
import Link from "next/link";
import {
  Area,
  AreaChart,
  Bar,
  BarChart,
  CartesianGrid,
  ResponsiveContainer,
  Tooltip,
  XAxis,
  YAxis,
} from "recharts";
import { AlertTriangle, Award, BookOpen, Clock3, Flame, Loader2 } from "lucide-react";
import DelayedRecall from "./DelayedRecall";
import StatCard from "@/components/dashboard/StatCard";
import { Badge } from "@/components/ui/badge";
import {
  Card,
  CardContent,
  CardDescription,
  CardHeader,
  CardTitle,
} from "@/components/ui/card";
import { Progress } from "@/components/ui/progress";
import { extractApiErrorMessage, isMockModeEnabled } from "@/lib/api-client";
import {
  flashcardsData,
  lecturesData,
  quizzesData,
  quizScoreTrendData,
  subjectMasteryData,
  weeklyStudyData,
} from "@/lib/mock-data";
import { fetchProgressAnalytics } from "@/lib/services/study-service";
import type { ProgressAnalyticsResponse } from "@/types/api";

const emptySubscribe = () => () => {};

const mockAnalytics: ProgressAnalyticsResponse = {
  weeklyStudy: weeklyStudyData,
  quizTrend: quizScoreTrendData,
  subjectMastery: subjectMasteryData,
  recentLectures: lecturesData,
  totalFlashcards: flashcardsData.length,
  totalQuizzes: quizzesData.length,
};

export default function ProgressDashboard() {
  const mockMode = isMockModeEnabled();
  const isClient = useSyncExternalStore(
    emptySubscribe,
    () => true,
    () => false
  );

  const [analytics, setAnalytics] = useState<ProgressAnalyticsResponse | null>(
    () => (mockMode ? mockAnalytics : null)
  );
  const [loading, setLoading] = useState(!mockMode);
  const [loadError, setLoadError] = useState("");

  useEffect(() => {
    if (mockMode) {
      return;
    }

    let cancelled = false;
    void fetchProgressAnalytics()
      .then((data) => {
        if (!cancelled) {
          setAnalytics(data);
          setLoadError("");
        }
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
  }, [mockMode]);

  const weeklyStudy = analytics?.weeklyStudy ?? [];
  const recall = analytics?.delayedRecall;
  const quizTrend = analytics?.quizTrend ?? [];
  const [difficulty, setDifficulty] = useState("");
  const [firstOnly, setFirstOnly] = useState(false);
  const visibleScores = quizTrend.filter(point =>
    (!difficulty || point.difficulty === difficulty) && (!firstOnly || point.firstAttempt));
  const subjectMastery = analytics?.subjectMastery ?? [];

  const totalWeeklyMinutes = weeklyStudy.reduce(
    (sum, item) => sum + item.minutes,
    0
  );
  const totalWeeklyCards = weeklyStudy.reduce(
    (sum, item) => sum + item.cards,
    0
  );
  const latestQuizScore =
    quizTrend.length > 0 ? `${quizTrend[quizTrend.length - 1].score}%` : "—";
  const activeDays = weeklyStudy.filter(
    (item) => item.minutes > 0 || item.cards > 0
  ).length;

  return (
    <div className="space-y-8">
      <div>
        <h1 className="text-3xl font-bold text-foreground">
          Learning Progress
        </h1>
        <p className="mt-1.5 text-muted-foreground">
          Study minutes count focused study after a click, scroll, or keystroke. Timing pauses after a minute of inactivity.
          Uploads and planned minutes do not count. Quiz accuracy averages submitted attempts.
          Subject mastery combines the latest score on each quiz with reviewed cards.
        </p>
      </div>

      {!isMockModeEnabled() && <DelayedRecall />}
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
            Loading analytics...
          </CardContent>
        </Card>
      ) : (
        <>
          <div className="grid gap-4 sm:grid-cols-2 xl:grid-cols-4">
            <StatCard
              title="Study Time (7d)"
              value={`${(totalWeeklyMinutes / 60).toFixed(1)} hrs`}
              description={`${totalWeeklyMinutes} minutes total`}
              icon={Clock3}
            />
            <StatCard
              title="Cards Reviewed"
              value={String(totalWeeklyCards)}
              description={`${analytics?.totalFlashcards ?? 0} total flashcards`}
              icon={BookOpen}
              href="/flashcards"
            />
            <StatCard
              title="Latest Quiz Score"
              value={latestQuizScore}
              description={`${analytics?.totalQuizAttempts ?? quizTrend.length} completed attempts`}
              icon={Award}
              href="/quizzes"
            />
            <StatCard
              title="Active Days (7d)"
              value={`${activeDays} days`}
              description={`${analytics?.totalQuizzes ?? 0} total quizzes`}
              icon={Flame}
            />
          </div>

          <div className="grid gap-6 lg:grid-cols-2">
            <Card className="rounded-2xl py-5 shadow-sm">
              <CardHeader className="px-5">
                <CardTitle className="text-base font-semibold">
                  Weekly Study Minutes &amp; Flashcards
                </CardTitle>
                <CardDescription>
                  Daily learning minutes vs. cards reviewed over the past 7 days.
                </CardDescription>
              </CardHeader>

              <CardContent className="px-5">
                <div className="h-72 w-full">
                  {isClient ? (
                    <ResponsiveContainer width="100%" height="100%">
                      <BarChart data={weeklyStudy}>
                        <CartesianGrid strokeDasharray="3 3" opacity={0.25} />
                        <XAxis dataKey="day" fontSize={12} />
                        <YAxis fontSize={12} />
                        <Tooltip />
                        <Bar
                          dataKey="minutes"
                          name="Study Minutes"
                          fill="#4f46e5"
                          radius={[6, 6, 0, 0]}
                        />
                        <Bar
                          dataKey="cards"
                          name="Flashcards"
                          fill="#818cf8"
                          radius={[6, 6, 0, 0]}
                        />
                      </BarChart>
                    </ResponsiveContainer>
                  ) : (
                    <div className="h-full w-full animate-pulse rounded-xl bg-muted/50" />
                  )}
                </div>
              </CardContent>
            </Card>

            <Card className="rounded-2xl py-5 shadow-sm">
              <CardHeader className="px-5">
                <CardTitle className="text-base font-semibold">
                  Quiz Accuracy Trend
                </CardTitle>
                <CardDescription>
                  Showing {visibleScores.length} of the last {quizTrend.length} counted scores (up to 20).
                  Difficulty is the quiz setting. Filters apply only to this chart.
                </CardDescription>
                {!mockMode && <div className="col-span-full flex flex-wrap items-center gap-3 text-sm">
                  <select aria-label="Quiz trend difficulty" value={difficulty}
                    onChange={event => setDifficulty(event.target.value)}
                    className="h-10 rounded-lg border bg-background px-2">
                    <option value="">All difficulties</option>
                    {Array.from(new Set(quizTrend.map(point => point.difficulty).filter(Boolean))).map(level =>
                      <option key={level}>{level}</option>)}
                  </select>
                  <label className="flex items-center gap-2">
                    <input type="checkbox" checked={firstOnly} onChange={event => setFirstOnly(event.target.checked)} />
                    First counted attempt per quiz
                  </label>
                </div>}
              </CardHeader>

              <CardContent className="px-5">
                <div className="h-72 w-full">
                  {!visibleScores.length ? (
                    <p role="status" className="py-6 text-sm text-muted-foreground">No matching scores in the recent attempts.</p>
                  ) : isClient ? (
                    <ResponsiveContainer width="100%" height="100%">
                      <AreaChart data={visibleScores}>
                        <CartesianGrid strokeDasharray="3 3" opacity={0.25} />
                        <XAxis dataKey="attempt" fontSize={12} />
                        <YAxis domain={[0, 100]} fontSize={12} />
                        <Tooltip />
                        <Area
                          type="monotone"
                          dataKey="score"
                          name="Score (%)"
                          stroke="#4f46e5"
                          fill="#6366f1"
                          fillOpacity={0.2}
                          strokeWidth={2.5}
                        />
                      </AreaChart>
                    </ResponsiveContainer>
                  ) : (
                    <div className="h-full w-full animate-pulse rounded-xl bg-muted/50" />
                  )}
                </div>
                <details className="mt-3 text-sm">
                  <summary className="cursor-pointer font-medium">Read chart values</summary>
                  <ul className="mt-2 space-y-1">
                    {weeklyStudy.map(day => <li key={day.day}>{day.day} · {day.minutes} minutes · {day.cards} cards</li>)}
                    {visibleScores.map(point => <li key={point.attempt}>{point.attempt} · {point.score}%
                      {point.difficulty && ` · ${point.difficulty} · ${point.firstAttempt ? "First" : "Retry"}`}</li>)}
                  </ul>
                </details>
              </CardContent>
            </Card>
          </div>

          <Card className="rounded-2xl py-5 shadow-sm">
            <CardHeader className="px-5">
              <CardTitle className="text-base">Recall after a day</CardTitle>
              <CardDescription>
                Compare your first score on each quiz with your first retry after at least 24 hours.
                Each quiz counts once. Familiar questions can make a retry easier.
              </CardDescription>
            </CardHeader>
            <CardContent className="px-5 text-sm">
              {recall?.quizzes ? (
                <p>Across {recall.quizzes} {recall.quizzes === 1 ? "quiz" : "quizzes"}, you averaged{" "}
                  <strong>{recall.first}%</strong> on the first try and <strong>{recall.later}%</strong> on the delayed retry.
                </p>
              ) : <p>Retake a completed quiz after a day to see your comparison.</p>}
            </CardContent>
          </Card>

          <Card className="rounded-2xl py-5 shadow-sm">
            <CardHeader className="px-5">
              <CardTitle className="text-base font-semibold">
                Subject Mastery Breakdown
              </CardTitle>
              <CardDescription>
                Combined mastery estimated from flashcard recall and quiz performance.
              </CardDescription>
            </CardHeader>

            <CardContent className="space-y-5 px-5">
              {subjectMastery.length === 0 ? (
                <p className="text-sm text-muted-foreground">
                  Upload lectures and complete quizzes or flashcard reviews to see subject mastery.
                </p>
              ) : (
                subjectMastery.map((item) => (
                  <div key={item.subject} className="space-y-2">
                    <div className="flex flex-wrap items-center justify-between gap-2 text-sm">
                      <div className="flex items-center gap-2">
                        <span className="font-medium text-foreground">
                          {item.subject}
                        </span>
                        <Badge variant="secondary">
                          {item.lectures} lecture{item.lectures === 1 ? "" : "s"}
                        </Badge>
                      </div>
                      <span className="font-semibold text-primary">
                        {item.observations === 0 ? "Unassessed" : `${item.mastery}%`}
                      </span>
                    </div>

                    {item.observations !== 0 && <Progress aria-label={`${item.subject} mastery`} value={item.mastery} />}
                    {!!item.observations && <p className="text-xs text-muted-foreground">
                      Based on {item.observations} {item.observations === 1 ? "reviewed card or quiz" : "reviewed cards and quizzes"}.
                    </p>}
                  </div>
                ))
              )}
            </CardContent>
          </Card>

          <Card className="rounded-2xl py-5 shadow-sm">
            <CardHeader className="px-5">
              <CardTitle className="flex items-center gap-2 text-base font-semibold">
                <AlertTriangle size={17} className="text-amber-500" />
                Detected Weak Areas
              </CardTitle>
              <CardDescription>
                Topics flagged from quiz misses and low-ease SM-2 flashcards.
              </CardDescription>
            </CardHeader>

            <CardContent className="space-y-3 px-5">
              {!analytics?.weakAreas || analytics.weakAreas.length === 0 ? (
                <p className="text-sm text-muted-foreground">
                  No weak areas flagged. Complete a quiz or review cards to check your recall.
                </p>
              ) : (
                <div className="grid gap-3 md:grid-cols-2">
                  {analytics.weakAreas.map((area, idx) => (
                    <Link
                      key={`${area.topic}-${idx}`}
                      href={area.href}
                      className="flex items-start justify-between gap-3 rounded-xl border border-border bg-muted/20 p-4 transition hover:border-primary/40 hover:bg-muted/40"
                    >
                      <div className="min-w-0 space-y-1">
                        <div className="flex flex-wrap items-center gap-2">
                          <Badge variant="secondary">{area.subject}</Badge>
                          <Badge variant="outline">{area.masteryPercent}%</Badge>
                        </div>
                        <p className="truncate font-semibold text-foreground">
                          {area.topic}
                        </p>
                        <p className="text-xs text-muted-foreground">
                          {area.reason}
                        </p>
                      </div>
                    </Link>
                  ))}
                </div>
              )}
            </CardContent>
          </Card>
        </>
      )}
    </div>
  );
}
