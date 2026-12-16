"use client";

import { useEffect, useState, useSyncExternalStore, type FormEvent } from "react";
import Link from "next/link";
import {
  AlertCircle,
  AlertTriangle,
  ArrowRight,
  CalendarDays,
  CheckCircle2,
  Circle,
  Clock3,
  Flame,
  Layers,
  Loader2,
  Plus,
  Sparkles,
  Trash2,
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
import { Input } from "@/components/ui/input";
import { Progress } from "@/components/ui/progress";
import { Skeleton } from "@/components/ui/skeleton";
import Availability from "@/components/Availability";
import { extractApiErrorMessage, isMockModeEnabled } from "@/lib/api-client";
import {
  autoScheduleStudyPlan,
  createPlannerTask,
  deletePlannerTask,
  fetchDashboardSummary,
  fetchLectures,
  fetchPlannerTasks,
  updatePlannerTask,
} from "@/lib/services/study-service";
import type { DashboardSummaryResponse } from "@/types/api";
import type { Lecture, StudyPlanTask } from "@/types/study";

const emptySubscribe = () => () => {};

function getTodayIsoDate(): string {
  const now = new Date();
  return new Date(now.getTime() - now.getTimezoneOffset() * 60000).toISOString().slice(0, 10);
}

export default function PlannerPage() {
  const mockMode = isMockModeEnabled();
  const clientToday = useSyncExternalStore(
    emptySubscribe,
    getTodayIsoDate,
    () => ""
  );
  const [dashboard, setDashboard] = useState<DashboardSummaryResponse | null>(
    null
  );
  const [tasks, setTasks] = useState<StudyPlanTask[]>([]);
  const [lectures, setLectures] = useState<Lecture[]>([]);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState("");

  const [newTitle, setNewTitle] = useState("");
  const [newLectureId, setNewLectureId] = useState("");
  const [newTaskType, setNewTaskType] =
    useState<StudyPlanTask["taskType"]>("revision");
  const [customDate, setCustomDate] = useState<string | null>(null);
  const newDate = customDate ?? clientToday;
  const [newMinutes, setNewMinutes] = useState(30);
  const [newPriority, setNewPriority] =
    useState<StudyPlanTask["priority"]>("medium");
  const [savingTask, setSavingTask] = useState(false);
  const [autoScheduling, setAutoScheduling] = useState(false);

  useEffect(() => {
    let cancelled = false;
    void Promise.all([
      fetchDashboardSummary(),
      fetchPlannerTasks(),
      fetchLectures(),
    ])
      .then(([dashData, taskList, lectureList]) => {
        if (cancelled) {
          return;
        }
        setDashboard(dashData);
        setTasks(taskList);
        setLectures(lectureList.filter((l) => l.status === "ready"));
        setError("");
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

  async function handleCreateTask(e: FormEvent<HTMLFormElement>) {
    e.preventDefault();
    if (!newTitle.trim() || savingTask || mockMode) {
      return;
    }
    setSavingTask(true);
    setError("");
    try {
      const selectedLec = lectures.find((l) => l.id === newLectureId);
      const created = await createPlannerTask({
        title: newTitle.trim(),
        subject: selectedLec?.subject || "General",
        lectureId: newLectureId || null,
        taskType: newTaskType,
        scheduledDate: newDate || undefined,
        durationMinutes: newMinutes,
        priority: newPriority,
      });
      setTasks((prev) => [...prev, created].sort((a,b)=>a.scheduledDate.localeCompare(b.scheduledDate)));
      setNewTitle("");
    } catch (err) {
      setError(extractApiErrorMessage(err).message);
    } finally {
      setSavingTask(false);
    }
  }

  async function handleAutoSchedule() {
    if (autoScheduling || mockMode) {
      return;
    }
    setAutoScheduling(true);
    setError("");
    try {
      const plan = await autoScheduleStudyPlan(true);
      if (!plan.length) {
        setError("No new tasks fit. Check your available time, exam date and pending tasks.");
        return;
      }
      const preview = plan.map(task =>
        `${task.scheduledDate} · ${task.durationMinutes} min · ${task.title}\n${task.notes}`
      ).join("\n\n");
      if (!window.confirm("Add these tasks to your plan?\n\n" + preview)) return;
      const added = await autoScheduleStudyPlan();
      if (added.length > 0) {
        setTasks((prev) => [...prev, ...added].sort((a,b)=>a.scheduledDate.localeCompare(b.scheduledDate)));
      }
    } catch (err) {
      setError(extractApiErrorMessage(err).message);
    } finally {
      setAutoScheduling(false);
    }
  }

  async function handleToggleTask(task: StudyPlanTask) {
    if (mockMode) {
      return;
    }
    const nextStatus = task.status === "completed" ? "pending" : "completed";
    try {
      const updated = await updatePlannerTask(task.id, { status: nextStatus });
      setTasks((prev) =>
        prev.map((item) => (item.id === updated.id ? updated : item))
      );
    } catch (err) {
      setError(extractApiErrorMessage(err).message);
    }
  }

  async function reschedule(task: StudyPlanTask, changes: {scheduledDate?: string; status?: "pending" | "skipped"}) {
    try {
      const updated = await updatePlannerTask(task.id, changes);
      setTasks(list => list.map(t => t.id === task.id ? updated : t).sort((a,b) => a.scheduledDate.localeCompare(b.scheduledDate)));
    } catch (err) { setError(extractApiErrorMessage(err).message); }
  }

  async function handleDeleteTask(taskId: string) {
    if (mockMode) {
      return;
    }
    const prev = tasks;
    setTasks((list) => list.filter((t) => t.id !== taskId));
    try {
      await deletePlannerTask(taskId);
    } catch (err) {
      setTasks(prev);
      setError(extractApiErrorMessage(err).message);
    }
  }

  return (
    <div className="space-y-6">
      <div className="flex flex-col gap-4 sm:flex-row sm:items-center sm:justify-between">
        <div>
          <h1 className="text-3xl font-bold text-foreground">Study Planner</h1>
          <p className="mt-1.5 text-muted-foreground">
            Schedule study sessions, auto-plan weak-topic revisions, and sync spaced-repetition due queues.
          </p>
        </div>

        <div className="flex flex-wrap gap-2">
          <Button
            type="button"
            variant="outline"
            disabled={autoScheduling || mockMode}
            onClick={() => void handleAutoSchedule()}
          >
            {autoScheduling ? (
              <Loader2 size={15} className="animate-spin" />
            ) : (
              <Sparkles size={15} />
            )}
            Auto-Schedule Smart Plan
          </Button>
          <Button
            render={<Link href="/flashcards?due=1" />}
            nativeButton={false}
            className="h-10 rounded-xl px-4 text-sm font-semibold"
          >
            <Layers size={16} />
            Start Due Reviews
          </Button>
        </div>
      </div>

      {!mockMode && <Availability />}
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
                    {dashboard?.streakDays ?? 0} {dashboard?.streakDays === 1 ? "day" : "days"}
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

          <Card className="rounded-2xl py-5 shadow-sm">
            <CardHeader className="px-5">
              <CardTitle className="flex items-center gap-2 text-base font-semibold">
                <CalendarDays size={17} className="text-primary" />
                My Scheduled Study Tasks ({tasks.length})
              </CardTitle>
              <CardDescription>
                Add personal study blocks or auto-generate tasks from weak areas and due cards.
              </CardDescription>
            </CardHeader>

            <CardContent className="space-y-4 px-5">
              <form
                onSubmit={handleCreateTask}
                className="grid gap-2.5 rounded-xl border border-border bg-muted/25 p-3.5 md:grid-cols-6"
              >
                <Input
                  value={newTitle}
                  onChange={(e) => setNewTitle(e.target.value)}
                  placeholder="Study goal (e.g. Revise Backpropagation)"
                  className="md:col-span-2"
                  required
                />
                <select
                  aria-label="Linked Lecture"
                  value={newLectureId}
                  onChange={(e) => setNewLectureId(e.target.value)}
                  className="h-9 rounded-lg border border-input bg-background px-2.5 text-sm text-foreground"
                >
                  <option value="">General Study</option>
                  {lectures.map((lec) => (
                    <option key={lec.id} value={lec.id}>
                      {lec.title}
                    </option>
                  ))}
                </select>
                <Input
                  type="date"
                  value={newDate}
                  onChange={(e) => setCustomDate(e.target.value)}
                  aria-label="Scheduled Date"
                />
                <div className="flex gap-2">
                  <select
                    aria-label="Task Type"
                    value={newTaskType}
                    onChange={(e) =>
                      setNewTaskType(
                        e.target.value as StudyPlanTask["taskType"]
                      )
                    }
                    className="h-9 flex-1 rounded-lg border border-input bg-background px-2 text-xs text-foreground"
                  >
                    <option value="revision">Revision</option>
                    <option value="flashcards">Flashcards</option>
                    <option value="quiz">Quiz</option>
                    <option value="reading">Reading</option>
                    <option value="custom">Custom</option>
                  </select>
                  <Input
                    type="number"
                    min={5}
                    max={480}
                    value={newMinutes}
                    onChange={(e) =>
                      setNewMinutes(Math.max(5, Number(e.target.value) || 30))
                    }
                    className="w-16"
                    title="Duration (minutes)"
                  />
                </div>
                <div className="flex gap-2">
                  <select
                    aria-label="Task Priority"
                    value={newPriority}
                    onChange={(e) =>
                      setNewPriority(
                        e.target.value as StudyPlanTask["priority"]
                      )
                    }
                    className="h-9 rounded-lg border border-input bg-background px-2 text-xs text-foreground"
                  >
                    <option value="high">High</option>
                    <option value="medium">Medium</option>
                    <option value="low">Low</option>
                  </select>
                  <Button type="submit" disabled={savingTask || !newTitle.trim()}>
                    <Plus size={15} />
                    Add
                  </Button>
                </div>
              </form>

              {tasks.length === 0 ? (
                <p className="py-4 text-center text-sm text-muted-foreground">
                  No scheduled tasks yet — add a task above or click Auto-Schedule Smart Plan.
                </p>
              ) : (
                <div className="space-y-2">
                  {tasks.map((task) => {
                    const completed = task.status === "completed";
                    return (
                      <div
                        key={task.id}
                        className="flex flex-wrap items-center justify-between gap-3 rounded-xl border border-border bg-card p-3.5"
                      >
                        <div className="flex items-start gap-3">
                          <button
                            type="button"
                            onClick={() => void handleToggleTask(task)}
                            aria-label={`Toggle ${task.title}`}
                            className="mt-0.5 text-primary transition hover:opacity-80"
                          >
                            {completed ? (
                              <CheckCircle2 size={19} className="text-emerald-600 dark:text-emerald-400" />
                            ) : (
                              <Circle size={19} />
                            )}
                          </button>
                          <div className="space-y-1">
                            <p
                              className={`text-sm font-semibold ${
                                completed
                                  ? "line-through text-muted-foreground"
                                  : "text-foreground"
                              }`}
                            >
                              {task.title}
                            </p>
                            <div className="flex flex-wrap items-center gap-2 text-xs text-muted-foreground">
                              <Badge variant="secondary">{task.subject}</Badge>
                              <Badge variant="outline" className="capitalize">
                                {task.taskType}
                              </Badge>
                              <Badge
                                variant={
                                  task.priority === "high"
                                    ? "destructive"
                                    : "outline"
                                }
                                className="capitalize"
                              >
                                {task.priority}
                              </Badge>
                              <span>
                                <input aria-label={`Reschedule ${task.title}`} type="date" className="rounded border bg-background p-1" value={task.scheduledDate}
                                  onChange={event => { if (event.target.value) void reschedule(task, {scheduledDate: event.target.value}); }} /> · {task.durationMinutes} min
                                {task.status !== "completed" && <button className="ml-3 underline" onClick={() => reschedule(task, {status: task.status === "skipped" ? "pending" : "skipped"})}>
                                  {task.status === "skipped" ? "Skipped · restore" : "Skip"}
                                </button>}
                              </span>
                            </div>
                          </div>
                        </div>

                        <div className="flex items-center gap-1.5">
                          {task.lectureId && (
                            <Button
                              render={<Link href={task.taskType === "quiz" ? `/quizzes?lectureId=${task.lectureId}&taskId=${task.id}${task.quizId ? "&quizId=" + task.quizId : ""}` : task.taskType === "flashcards" ? `/flashcards?lectureId=${task.lectureId}&due=1&taskId=${task.id}` : `/lectures/${task.lectureId}`} />}
                              nativeButton={false}
                              size="xs"
                              variant="outline"
                            >
                              {task.taskType === 'quiz' ? 'Start quiz' : task.taskType === 'flashcards' ? 'Review cards' : 'Open Lecture'}
                            </Button>
                          )}
                          <Button
                            type="button"
                            size="icon-xs"
                            variant="ghost"
                            onClick={() => void handleDeleteTask(task.id)}
                            aria-label={`Delete ${task.title}`}
                          >
                            <Trash2 size={13} />
                          </Button>
                        </div>
                      </div>
                    );
                  })}
                </div>
              )}
            </CardContent>
          </Card>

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
                <CardTitle className="flex items-center gap-2 text-base font-semibold">
                  <AlertTriangle size={16} className="text-amber-500" />
                  Weak Areas &amp; Subject Focus
                </CardTitle>
                <CardDescription>
                  Prioritize lower-mastery subjects and missed quiz topics first.
                </CardDescription>
              </CardHeader>

              <CardContent className="space-y-4 px-5">
                {dashboard?.weakAreas && dashboard.weakAreas.length > 0 && (
                  <div className="space-y-2 border-b border-border pb-3">
                    {dashboard.weakAreas.slice(0, 3).map((area, idx) => (
                      <Link
                        key={`${area.topic}-${idx}`}
                        href={area.href}
                        className="block rounded-lg border border-amber-500/30 bg-amber-500/10 p-2.5 text-xs transition hover:bg-amber-500/15"
                      >
                        <p className="font-semibold text-foreground">
                          {area.topic}
                        </p>
                        <p className="text-foreground">{area.reason}</p>
                      </Link>
                    ))}
                  </div>
                )}

                {!dashboard?.subjectMastery?.length ? (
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
                        <Progress aria-label={subj.subject + " mastery"} value={subj.mastery} />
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
