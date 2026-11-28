"use client";

import { useEffect, useState } from "react";
import Link from "next/link";
import {
  AlertCircle,
  ArrowRight,
  CalendarDays,
  CheckCircle2,
  Clock3,
  Flame,
  Layers,
  Upload,
} from "lucide-react";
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

export default function PlannerPage() {
  const [dashboard, setDashboard] = useState<DashboardSummaryResponse | null>(
    null
  );
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState("");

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

  return (
    <div className="space-y-6">
      <div className="flex flex-col gap-4 sm:flex-row sm:items-center sm:justify-between">
        <div>
          <h1 className="text-3xl font-bold text-foreground">Study Planner</h1>
          <p className="mt-1.5 text-muted-foreground">
            Live revision schedule built from your due spaced-repetition flashcards, quiz scores, and recent study activity.
          </p>
        </div>

        <Button
          render={<Link href="/flashcards" />}
          nativeButton={false}
          className="h-10 rounded-xl px-4 text-sm font-semibold"
        >
          <Layers size={16} />
          Start Due Reviews
        </Button>
      </div>

      {error && (
        <div
          role="alert"
          className="flex items-center gap-2 rounded-xl border border-destructive/30 bg-destructive/10 px-4 py-3 text-sm text-destructive"
        >
          <AlertCircle size={16} />
          {error}
        </div>
      )}

      {loading ? (
        <div className="grid gap-6 lg:grid-cols-3">
          <Skeleton className="h-80 rounded-2xl lg:col-span-2" />
          <Skeleton className="h-80 rounded-2xl" />
        </div>
      ) : (
        <>
          <div className="grid gap-4 sm:grid-cols-3">
            <Card className="rounded-2xl py-4 shadow-xs">
              <CardContent className="flex items-center gap-3 px-5">
                <div className="flex h-10 w-10 items-center justify-center rounded-xl bg-primary/10 text-primary">
                  <Layers size={19} />
                </div>
                <div>
                  <p className="text-xs text-muted-foreground">Cards Due Today</p>
                  <p className="text-2xl font-bold text-foreground">
                    {dashboard?.flashcardsDue ?? 0}
                  </p>
                </div>
              </CardContent>
            </Card>

            <Card className="rounded-2xl py-4 shadow-xs">
              <CardContent className="flex items-center gap-3 px-5">
                <div className="flex h-10 w-10 items-center justify-center rounded-xl bg-primary/10 text-primary">
                  <Flame size={19} />
                </div>
                <div>
                  <p className="text-xs text-muted-foreground">Active Streak</p>
                  <p className="text-2xl font-bold text-foreground">
                    {dashboard?.streakDays ?? 0} days
                  </p>
                </div>
              </CardContent>
            </Card>

            <Card className="rounded-2xl py-4 shadow-xs">
              <CardContent className="flex items-center gap-3 px-5">
                <div className="flex h-10 w-10 items-center justify-center rounded-xl bg-primary/10 text-primary">
                  <Clock3 size={19} />
                </div>
                <div>
                  <p className="text-xs text-muted-foreground">Total Study Time</p>
                  <p className="text-2xl font-bold text-foreground">
                    {dashboard?.totalStudyMinutes ?? 0} min
                  </p>
                </div>
              </CardContent>
            </Card>
          </div>

          <div className="grid gap-6 lg:grid-cols-3">
            <Card className="rounded-2xl py-5 shadow-sm lg:col-span-2">
              <CardHeader className="px-5">
                <CardTitle className="flex items-center gap-2 text-base font-semibold">
                  <CalendarDays size={17} className="text-primary" />
                  Priority Revision Queue
                </CardTitle>
                <CardDescription>
                  Generated from actual SM-2 card schedules and unattempted or low-scoring quizzes.
                </CardDescription>
              </CardHeader>

              <CardContent className="space-y-3 px-5">
                {!dashboard || dashboard.upcomingRevisions.length === 0 ? (
                  <div className="space-y-3 py-8 text-center">
                    <CheckCircle2 size={28} className="mx-auto text-primary" />
                    <p className="text-sm font-medium text-foreground">
                      No urgent revisions queued
                    </p>
                    <p className="text-xs text-muted-foreground">
                      Upload a new lecture or browse your library to schedule more active recall.
                    </p>
                    <Button
                      render={<Link href="/lectures/upload" />}
                      nativeButton={false}
                      size="sm"
                    >
                      <Upload size={14} />
                      Upload Lecture
                    </Button>
                  </div>
                ) : (
                  dashboard.upcomingRevisions.map((item) => (
                    <Link
                      key={`${item.lectureId}-${item.reason}`}
                      href={item.href}
                      className="group flex items-center justify-between gap-4 rounded-xl border border-border bg-muted/20 p-4 transition hover:border-primary/40 hover:bg-muted/50"
                    >
                      <div className="min-w-0 space-y-1">
                        <div className="flex items-center gap-2">
                          <Badge variant="secondary">{item.subject}</Badge>
                          <span className="text-xs font-medium text-primary">
                            {item.dueCount} item{item.dueCount === 1 ? "" : "s"}
                          </span>
                        </div>
                        <p className="truncate font-semibold text-foreground">
                          {item.lectureTitle}
                        </p>
                        <p className="text-xs text-muted-foreground">
                          {item.reason}
                        </p>
                      </div>
                      <ArrowRight
                        size={17}
                        className="shrink-0 text-muted-foreground transition group-hover:translate-x-1 group-hover:text-primary"
                      />
                    </Link>
                  ))
                )}
              </CardContent>
            </Card>

            <Card className="rounded-2xl py-5 shadow-sm">
              <CardHeader className="px-5">
                <CardTitle className="text-base font-semibold">
                  Subject Mastery Focus
                </CardTitle>
                <CardDescription>
                  Prioritize lower-mastery subjects first.
                </CardDescription>
              </CardHeader>

              <CardContent className="space-y-4 px-5">
                {!dashboard || dashboard.subjectMastery.length === 0 ? (
                  <p className="text-sm text-muted-foreground">
                    Complete flashcard reviews or quizzes to see subject priorities.
                  </p>
                ) : (
                  dashboard.subjectMastery
                    .slice()
                    .sort((a, b) => a.mastery - b.mastery)
                    .map((subj) => (
                      <div key={subj.subject} className="space-y-1.5">
                        <div className="flex items-center justify-between text-xs">
                          <span className="font-medium text-foreground">
                            {subj.subject}
                          </span>
                          <span className="font-semibold text-primary">
                            {subj.mastery}%
                          </span>
                        </div>
                        <Progress value={subj.mastery} />
                      </div>
                    ))
                )}
              </CardContent>
            </Card>
          </div>
        </>
      )}
    </div>
  );
}
