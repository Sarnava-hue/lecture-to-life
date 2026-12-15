"use client";

import SampleLesson from "@/components/lectures/SampleLesson";

import { useCallback, useEffect, useState } from "react";
import Link from "next/link";
import {
  AlertCircle,
  ArrowRight,
  BookOpen,
  CalendarClock,
  ClipboardCheck,
  Clock3,
  Compass,
  Flame,
  FolderKanban,
  Layers,
  NotebookPen,
  PlayCircle,
  RefreshCw,
  Sparkles,
  TrendingUp,
  Upload,
} from "lucide-react";
import QuickAction from "@/components/dashboard/QuickAction";
import RecentLecture from "@/components/dashboard/RecentLecture";
import StatCard from "@/components/dashboard/StatCard";
import WelcomeSection from "@/components/dashboard/WelcomeSection";
import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import {
  Card,
  CardContent,
  CardDescription,
  CardHeader,
  CardTitle,
} from "@/components/ui/card";
import { Progress } from "@/components/ui/progress";
import { Skeleton } from "@/components/ui/skeleton";
import { extractApiErrorMessage } from "@/lib/api-client";
import { fetchDashboardSummary } from "@/lib/services/study-service";
import type { DashboardSummaryResponse } from "@/types/api";

function formatStudyTime(totalMinutes: number): string {
  if (totalMinutes < 60) {
    return `${totalMinutes}m`;
  }
  const hours = totalMinutes / 60;
  return `${hours.toFixed(1)}h`;
}

function formatActivityLabel(activityType: string): string {
  switch (activityType) {
    case "flashcard_review":
      return "Flashcard review";
    case "quiz_attempt":
      return "Quiz completed";
    case "tutor_ask":
      return "AI Tutor session";
    case "lecture_processed":
      return "Lecture processed";
    default:
      return activityType.replaceAll("_", " ");
  }
}

function formatRelativeDate(isoValue: string): string {
  const parsed = Date.parse(isoValue);
  if (Number.isNaN(parsed)) {
    return isoValue;
  }
  return new Date(parsed).toLocaleDateString(undefined, {
    month: "short",
    day: "numeric",
  });
}

export default function DashboardPage() {
  const [dashboard, setDashboard] = useState<DashboardSummaryResponse | null>(
    null
  );
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState("");

  const retryLoad = useCallback(async () => {
    setLoading(true);
    setError("");
    try {
      const data = await fetchDashboardSummary();
      setDashboard(data);
    } catch (err) {
      setError(extractApiErrorMessage(err).message);
    } finally {
      setLoading(false);
    }
  }, []);

  useEffect(() => {
    let cancelled = false;
    void fetchDashboardSummary()
      .then((data) => {
        if (!cancelled) {
          setDashboard(data);
          setError("");
        }
      })
      .catch((err) => {
        if (!cancelled) {
          setError(extractApiErrorMessage(err).message);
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
  }, []);

  if (loading && !dashboard) {
    return (
      <div className="space-y-8">
        <Skeleton className="h-44 w-full rounded-2xl" />
        <div className="grid gap-4 sm:grid-cols-2 lg:grid-cols-4">
          {Array.from({ length: 8 }).map((_, idx) => (
            <Skeleton key={idx} className="h-36 rounded-2xl" />
          ))}
        </div>
        <div className="grid gap-6 lg:grid-cols-3">
          <Skeleton className="h-72 rounded-2xl lg:col-span-2" />
          <Skeleton className="h-72 rounded-2xl" />
        </div>
      </div>
    );
  }

  return (
    <div className="space-y-8">
      <WelcomeSection
        userName={dashboard?.userName}
        flashcardsDue={dashboard?.flashcardsDue ?? 0}
        streakDays={dashboard?.streakDays ?? 0}
        continueHref={dashboard?.continueLearning?.href}
        continueTitle={dashboard?.continueLearning?.title}
      />

      {error && (
        <div
          role="alert"
          className="flex flex-wrap items-center justify-between gap-3 rounded-xl border border-destructive/30 bg-destructive/10 px-4 py-3 text-sm text-destructive"
        >
          <span className="flex items-center gap-2">
            <AlertCircle size={17} />
            {error}
          </span>
          <Button
            type="button"
            variant="outline"
            size="sm"
            onClick={() => void retryLoad()}
          >
            <RefreshCw size={14} />
            Retry
          </Button>
        </div>
      )}

      {dashboard?.totalLectures === 0 && <SampleLesson />}
      {dashboard?.upcomingRevisions?.[0] && <Link href={dashboard.upcomingRevisions[0].href}
        className="block rounded-xl bg-primary p-5 text-primary-foreground">
        <span className="text-xs uppercase tracking-wider">Study next</span>
        <h2 className="text-xl font-semibold">{dashboard.upcomingRevisions[0].lectureTitle} →</h2>
        <p>{dashboard.upcomingRevisions[0].reason}</p>
      </Link>}
      <section>
        <div className="mb-4 flex flex-wrap items-end justify-between gap-2">
          <div>
            <h2 className="text-lg font-semibold text-foreground">
              Learning Overview
            </h2>
            <p className="mt-0.5 text-sm text-muted-foreground">
              Live metrics computed from your uploaded lectures, reviews, and quiz attempts.
            </p>
          </div>
          <Link
            href="/progress"
            className="text-sm font-medium text-primary hover:underline"
          >
            Detailed analytics →
          </Link>
        </div>

        <div className="grid gap-4 sm:grid-cols-2 lg:grid-cols-4">
          <StatCard
            title="Uploaded Lectures"
            value={dashboard ? String(dashboard.totalLectures) : "—"}
            description="Total lecture sessions"
            icon={BookOpen}
            href="/lectures"
          />
          <StatCard
            title="Study Materials"
            value={dashboard ? String(dashboard.totalMaterials) : "—"}
            description="Files & recordings stored"
            icon={FolderKanban}
            href="/materials"
          />
          <StatCard
            title="Total Study Time"
            value={dashboard ? formatStudyTime(dashboard.totalStudyMinutes) : "—"}
            description={`${dashboard?.totalStudyMinutes ?? 0} minutes logged`}
            icon={Clock3}
            href="/progress"
          />
          <StatCard
            title="Generated Notes"
            value={dashboard ? String(dashboard.generatedNotes) : "—"}
            description="Structured summaries ready"
            icon={NotebookPen}
            href="/notes"
          />
          <StatCard
            title="Flashcards Due"
            value={dashboard ? String(dashboard.flashcardsDue) : "—"}
            description={`${dashboard?.totalFlashcards ?? 0} total · ${dashboard?.masteredFlashcards ?? 0} mastered`}
            icon={Layers}
            href="/flashcards"
          />
          <StatCard
            title="Quiz Performance"
            value={
              dashboard
                ? dashboard.averageQuizScore !== null
                  ? `${dashboard.averageQuizScore}%`
                  : "—"
                : "—"
            }
            description={
              dashboard && dashboard.totalQuizAttempts > 0
                ? `${dashboard.totalQuizAttempts} attempt${dashboard.totalQuizAttempts === 1 ? "" : "s"} across ${dashboard.totalQuizzes} quiz${dashboard.totalQuizzes === 1 ? "" : "zes"}`
                : `${dashboard?.totalQuizzes ?? 0} quizzes available`
            }
            icon={ClipboardCheck}
            href="/quizzes"
          />
          <StatCard
            title="Learning Streak"
            value={dashboard ? `${dashboard.streakDays}d` : "—"}
            description="Consecutive active UTC days"
            icon={Flame}
            href="/progress"
          />
          <StatCard
            title="Learning Progress"
            value={dashboard ? `${dashboard.learningProgressPercent}%` : "—"}
            description="Overall mastery & completion"
            icon={TrendingUp}
            href="/progress"
          />
        </div>
      </section>

      {dashboard && (
        <section>
          <Card className="rounded-2xl py-5 shadow-sm">
            <CardHeader className="flex flex-row flex-wrap items-center justify-between gap-2 px-5">
              <div>
                <CardTitle className="text-base font-semibold">
                  Daily Study Goals
                </CardTitle>
                <CardDescription className="mt-1">
                  Measured today (UTC) against the targets configured in Settings.
                </CardDescription>
              </div>
              <Link
                href="/settings"
                className="text-sm font-medium text-primary hover:underline"
              >
                Adjust goals →
              </Link>
            </CardHeader>

            <CardContent className="grid gap-5 px-5 sm:grid-cols-2">
              <div className="space-y-2 rounded-xl border border-border bg-muted/20 p-4">
                <div className="flex items-center justify-between text-xs">
                  <span className="font-medium text-muted-foreground">
                    Flashcards Reviewed Today
                  </span>
                  <span className="font-semibold text-foreground">
                    {dashboard.cardsReviewedToday ?? 0} / {dashboard.dailyCardsGoal ?? 20} cards
                  </span>
                </div>
                <Progress aria-label="Daily flashcard goal"
                  value={Math.min(
                    100,
                    Math.round(
                      ((dashboard.cardsReviewedToday ?? 0) /
                        Math.max(1, dashboard.dailyCardsGoal ?? 20)) *
                        100
                    )
                  )}
                />
              </div>

              <div className="space-y-2 rounded-xl border border-border bg-muted/20 p-4">
                <div className="flex items-center justify-between text-xs">
                  <span className="font-medium text-muted-foreground">
                    Study Time Logged Today
                  </span>
                  <span className="font-semibold text-foreground">
                    {dashboard.studyMinutesToday ?? 0} / {dashboard.dailyStudyMinutesGoal ?? 45} min
                  </span>
                </div>
                <Progress aria-label="Daily study time goal"
                  value={Math.min(
                    100,
                    Math.round(
                      ((dashboard.studyMinutesToday ?? 0) /
                        Math.max(1, dashboard.dailyStudyMinutesGoal ?? 45)) *
                        100
                    )
                  )}
                />
              </div>
            </CardContent>
          </Card>
        </section>
      )}

      <section className="grid gap-6 lg:grid-cols-3">
        <Card className="rounded-2xl py-5 shadow-sm lg:col-span-2">
          <CardHeader className="flex flex-row items-center justify-between px-5">
            <div>
              <CardTitle className="text-base font-semibold">
                Continue Learning
              </CardTitle>
              <CardDescription className="mt-1">
                Pick up right where your last study session left off.
              </CardDescription>
            </div>
            {dashboard?.continueLearning && (
              <Badge variant="secondary" className="uppercase">
                {dashboard.continueLearning.sourceType}
              </Badge>
            )}
          </CardHeader>

          <CardContent className="px-5">
            {dashboard?.continueLearning ? (
              <div className="space-y-5 rounded-xl border border-border bg-muted/25 p-5">
                <div className="flex flex-col justify-between gap-4 sm:flex-row sm:items-start">
                  <div className="space-y-1.5">
                    <div className="flex flex-wrap items-center gap-2">
                      <Badge variant="secondary">
                        {dashboard.continueLearning.subject}
                      </Badge>
                      <span className="text-xs text-muted-foreground">
                        {dashboard.continueLearning.duration} · Last active{" "}
                        {formatRelativeDate(dashboard.continueLearning.lastActivityAt)}
                      </span>
                    </div>
                    <h3 className="text-xl font-semibold text-foreground">
                      {dashboard.continueLearning.title}
                    </h3>
                  </div>

                  <Button
                    render={<Link href={dashboard.continueLearning.href} />}
                    nativeButton={false}
                    className="shrink-0 rounded-xl"
                  >
                    <PlayCircle size={16} />
                    Open Session
                  </Button>
                </div>

                <div className="space-y-2">
                  <div className="flex items-center justify-between text-xs text-muted-foreground">
                    <span>Lecture mastery</span>
                    <span className="font-semibold text-foreground">
                      {dashboard.continueLearning.progressPercent}%
                    </span>
                  </div>
                  <Progress aria-label="Lecture progress" value={dashboard.continueLearning.progressPercent} />
                </div>

                <div className="flex flex-wrap gap-2">
                  <Button
                    render={
                      <Link
                        href={`/flashcards?lectureId=${dashboard.continueLearning.lectureId}`}
                      />
                    }
                    nativeButton={false}
                    variant="outline"
                    size="sm"
                  >
                    Review Cards
                  </Button>
                  <Button
                    render={
                      <Link
                        href={`/quizzes?lectureId=${dashboard.continueLearning.lectureId}`}
                      />
                    }
                    nativeButton={false}
                    variant="outline"
                    size="sm"
                  >
                    Practice Quiz
                  </Button>
                  <Button
                    render={
                      <Link
                        href={`/tutor?lectureId=${dashboard.continueLearning.lectureId}`}
                      />
                    }
                    nativeButton={false}
                    variant="outline"
                    size="sm"
                  >
                    Ask AI Tutor
                  </Button>
                </div>
              </div>
            ) : (
              <div className="space-y-3 py-8 text-center">
                <p className="text-sm text-muted-foreground">
                  Upload your first lecture document or recording to begin tracking progress.
                </p>
                <Button
                  render={<Link href="/lectures/upload" />}
                  nativeButton={false}
                  size="sm"
                >
                  <Upload size={15} />
                  Upload Lecture
                </Button>
              </div>
            )}
          </CardContent>
        </Card>

        <Card className="rounded-2xl py-5 shadow-sm">
          <CardHeader className="px-5">
            <CardTitle className="flex items-center gap-2 text-base font-semibold">
              <Compass size={17} className="text-primary" />
              Recommended Activities
            </CardTitle>
            <CardDescription className="mt-1">
              Personalized next steps based on your actual performance.
            </CardDescription>
          </CardHeader>

          <CardContent className="space-y-2.5 px-5">
            {(dashboard?.recommendedActivities ?? []).map((item) => (
              <Link
                key={item.id}
                href={item.href}
                className="group flex items-start justify-between gap-3 rounded-xl border border-border bg-muted/20 p-3.5 transition hover:border-primary/40 hover:bg-muted/50"
              >
                <div className="min-w-0 space-y-1">
                  <div className="flex items-center gap-2">
                    <Badge
                      variant={item.priority === "high" ? "default" : "secondary"}
                      className="text-[10px]"
                    >
                      {item.category}
                    </Badge>
                  </div>
                  <p className="text-sm font-semibold text-foreground">
                    {item.title}
                  </p>
                  <p className="line-clamp-2 text-xs text-muted-foreground">
                    {item.description}
                  </p>
                </div>
                <ArrowRight
                  size={16}
                  className="mt-1 shrink-0 text-muted-foreground transition group-hover:translate-x-0.5 group-hover:text-primary"
                />
              </Link>
            ))}
          </CardContent>
        </Card>
      </section>

      <section className="grid gap-6 lg:grid-cols-3">
        <Card className="rounded-2xl py-5 shadow-sm">
          <CardHeader className="flex flex-row items-center justify-between px-5">
            <div>
              <CardTitle className="text-base font-semibold">
                Recent Lectures
              </CardTitle>
              <CardDescription className="mt-1">
                Newest materials in your workspace.
              </CardDescription>
            </div>
            <Link
              href="/lectures"
              className="text-sm font-medium text-primary hover:underline"
            >
              View all
            </Link>
          </CardHeader>

          <CardContent className="px-5">
            {dashboard && dashboard.recentLectures.length === 0 ? (
              <p className="py-6 text-center text-sm text-muted-foreground">
                No lectures uploaded yet.
              </p>
            ) : (
              <div className="divide-y divide-border">
                {(dashboard?.recentLectures ?? []).map((lecture) => (
                  <RecentLecture
                    key={lecture.id}
                    id={lecture.id}
                    title={lecture.title}
                    subject={lecture.subject}
                    duration={lecture.duration}
                  />
                ))}
              </div>
            )}
          </CardContent>
        </Card>

        <Card className="rounded-2xl py-5 shadow-sm">
          <CardHeader className="flex flex-row items-center justify-between px-5">
            <div>
              <CardTitle className="flex items-center gap-2 text-base font-semibold">
                <CalendarClock size={17} className="text-primary" />
                Upcoming Revision Tasks
              </CardTitle>
              <CardDescription className="mt-1">
                Due flashcards and quizzes needing attention.
              </CardDescription>
            </div>
            <Link
              href="/planner"
              className="text-sm font-medium text-primary hover:underline"
            >
              Planner
            </Link>
          </CardHeader>

          <CardContent className="space-y-2.5 px-5">
            {dashboard && dashboard.upcomingRevisions.length === 0 ? (
              <p className="py-6 text-center text-sm text-muted-foreground">
                No pending revisions right now. Upload a lecture or explore your notes.
              </p>
            ) : (
              (dashboard?.upcomingRevisions ?? []).map((task) => (
                <Link
                  key={`${task.lectureId}-${task.reason}`}
                  href={task.href}
                  className="flex items-center justify-between gap-3 rounded-xl border border-border bg-muted/20 p-3.5 transition hover:border-primary/40 hover:bg-muted/50"
                >
                  <div className="min-w-0">
                    <p className="truncate text-sm font-medium text-foreground">
                      {task.lectureTitle}
                    </p>
                    <p className="mt-0.5 text-xs text-muted-foreground">
                      {task.subject} · {task.reason}
                    </p>
                  </div>
                  <Badge variant="outline">{task.dueCount}</Badge>
                </Link>
              ))
            )}
          </CardContent>
        </Card>

        <Card className="rounded-2xl py-5 shadow-sm">
          <CardHeader className="px-5">
            <CardTitle className="flex items-center gap-2 text-base font-semibold">
              <Sparkles size={17} className="text-primary" />
              Recently Studied Topics
            </CardTitle>
            <CardDescription className="mt-1">
              Your latest recorded study activity.
            </CardDescription>
          </CardHeader>

          <CardContent className="space-y-3 px-5">
            {dashboard && dashboard.recentlyStudiedTopics.length === 0 ? (
              <div className="space-y-3 pt-1">
                <QuickAction
                  href="/lectures/upload"
                  title="Upload lecture"
                  description="Add your first study file"
                  icon={Upload}
                />
                <QuickAction
                  href="/tutor"
                  title="Open AI Tutor"
                  description="Ask lecture questions"
                  icon={Sparkles}
                />
              </div>
            ) : (
              (dashboard?.recentlyStudiedTopics ?? []).map((topic) => (
                <Link
                  key={`${topic.lectureId}-${topic.studiedAt}`}
                  href={`/lectures/${topic.lectureId}`}
                  className="flex items-center justify-between gap-3 rounded-xl border border-border bg-muted/20 p-3.5 transition hover:border-primary/40 hover:bg-muted/50"
                >
                  <div className="min-w-0">
                    <p className="truncate text-sm font-medium text-foreground">
                      {topic.lectureTitle}
                    </p>
                    <p className="mt-0.5 text-xs text-muted-foreground">
                      {topic.subject} · {formatActivityLabel(topic.activityType)}
                    </p>
                  </div>
                  <span className="shrink-0 text-xs text-muted-foreground">
                    {formatRelativeDate(topic.studiedAt)}
                  </span>
                </Link>
              ))
            )}
          </CardContent>
        </Card>
      </section>
    </div>
  );
}
