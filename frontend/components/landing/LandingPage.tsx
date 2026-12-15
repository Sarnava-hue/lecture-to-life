"use client";

import SampleLesson from "@/components/lectures/SampleLesson";

import { useSyncExternalStore } from "react";
import Link from "next/link";
import {
  ArrowRight,
  BookOpen,
  CalendarDays,
  CheckCircle2,
  ClipboardCheck,
  FileAudio,
  FileText,
  GraduationCap,
  Layers,
  MessageCircle,
  Moon,
  Network,
  NotebookPen,
  ShieldCheck,
  Sparkles,
  Sun,
  TrendingUp,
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
import { hasBrowserSession } from "@/lib/api-client";

const emptySubscribe = () => () => {};

function subscribeThemeChange(callback: () => void): () => void {
  window.addEventListener("theme-change", callback);
  window.addEventListener("storage", callback);
  return () => {
    window.removeEventListener("theme-change", callback);
    window.removeEventListener("storage", callback);
  };
}

function getThemeSnapshot(): boolean {
  return document.documentElement.classList.contains("dark");
}

function subscribeAuthChange(callback: () => void): () => void {
  window.addEventListener("auth:updated", callback);
  window.addEventListener("storage", callback);
  return () => {
    window.removeEventListener("auth:updated", callback);
    window.removeEventListener("storage", callback);
  };
}

function getSessionSnapshot(): boolean {
  return Boolean(hasBrowserSession());
}

const modules = [
  {
    icon: NotebookPen,
    title: "Structured Study Notes",
    description:
      "Turn dense PDFs, slides, and transcripts into organized executive summaries, key takeaways, and searchable sections.",
  },
  {
    icon: Layers,
    title: "SM-2 Spaced Repetition",
    description:
      "Review auto-generated and custom flashcards scheduled around recall confidence so difficult concepts stick before exams.",
  },
  {
    icon: ClipboardCheck,
    title: "Exam & Practice Quizzes",
    description:
      "Test comprehension with server-graded practice quizzes, detailed explanations, and exact lecture source citations.",
  },
  {
    icon: MessageCircle,
    title: "Citation-Backed AI Tutor",
    description:
      "Ask deep follow-up questions across a single lecture or your full library with hybrid semantic + lexical RAG citations.",
  },
  {
    icon: Network,
    title: "Interactive Mind Maps",
    description:
      "Inspect concept hierarchies and topic relationships visually on an interactive canvas built for rapid revision.",
  },
  {
    icon: TrendingUp,
    title: "Mastery & Study Planner",
    description:
      "Track real study time, quiz score trajectories, learning streaks, and weak topics across every course.",
  },
];

const pipelineSteps = [
  {
    step: "01",
    title: "Upload Any Lecture Material",
    detail:
      "Drop PDFs, Word documents, text notes, or lecture audio/video recordings into your private course workspace.",
  },
  {
    step: "02",
    title: "Extract, OCR & Index",
    detail:
      "Text layers, scanned pages via OCR, and spoken lectures are segmented, chunked, and embedded for accurate retrieval.",
  },
  {
    step: "03",
    title: "Learn & Revise Actively",
    detail:
      "Study generated summaries, concept maps, spaced-repetition flashcards, quizzes, and cited AI Tutor explanations.",
  },
];

export default function LandingPage() {
  const isClient = useSyncExternalStore(
    emptySubscribe,
    () => true,
    () => false
  );
  const isDark = useSyncExternalStore(
    subscribeThemeChange,
    getThemeSnapshot,
    () => false
  );
  const hasSession = useSyncExternalStore(
    subscribeAuthChange,
    getSessionSnapshot,
    () => false
  );

  function toggleTheme() {
    const nextIsDark = !document.documentElement.classList.contains("dark");
    document.documentElement.classList.toggle("dark", nextIsDark);
    try {
      localStorage.setItem("theme", nextIsDark ? "dark" : "light");
    } catch {
      // Ignore storage errors.
    }
    window.dispatchEvent(new Event("theme-change"));
  }

  return (
    <div className="min-h-screen bg-background text-foreground">
      <header className="sticky top-0 z-40 border-b border-border/80 bg-background/85 backdrop-blur-md">
        <div className="mx-auto flex h-16 max-w-6xl items-center justify-between gap-4 px-4 sm:px-6">
          <Link href="/" className="flex items-center gap-2.5">
            <div className="flex h-9 w-9 items-center justify-center rounded-xl bg-primary text-primary-foreground shadow-xs">
              <GraduationCap size={20} />
            </div>
            <span className="text-base font-bold tracking-tight">
              Lecture to Life
            </span>
          </Link>

          <nav className="hidden items-center gap-6 text-sm font-medium text-muted-foreground md:flex">
            <a href="#modules" className="transition hover:text-foreground">
              Study Modules
            </a>
            <a href="#workflow" className="transition hover:text-foreground">
              How It Works
            </a>
            <a href="#privacy" className="transition hover:text-foreground">
              Privacy &amp; Grounding
            </a>
          </nav>

          <div className="flex items-center gap-2">
            {isClient && (
              <Button
                type="button"
                variant="ghost"
                size="icon"
                onClick={toggleTheme}
                aria-label={isDark ? "Switch to light mode" : "Switch to dark mode"}
              >
                {isDark ? <Sun size={18} /> : <Moon size={18} />}
              </Button>
            )}

            {hasSession ? (
              <Button render={<Link href="/dashboard" />} nativeButton={false}>
                Open Workspace
                <ArrowRight size={15} />
              </Button>
            ) : (
              <>
                <Button
                  render={<Link href="/login" />}
                  nativeButton={false}
                  variant="ghost"
                >
                  Sign In
                </Button>
                <Button render={<Link href="/register" />} nativeButton={false}>
                  Get Started
                  <ArrowRight size={15} />
                </Button>
              </>
            )}
          </div>
        </div>
      </header>

      <main>
        <section className="relative overflow-hidden border-b border-border/70">
          <div className="bg-dot-grid absolute inset-0 opacity-60" />
          <div className="relative mx-auto grid max-w-6xl items-center gap-10 px-4 py-16 sm:px-6 md:py-24 lg:grid-cols-12">
            <div className="space-y-6 lg:col-span-7">
              <Badge variant="secondary" className="gap-1.5 px-3 py-1 text-xs">
                <Sparkles size={13} className="text-primary" />
                AI-Powered Personalized Learning Companion
              </Badge>

              <h1 className="text-4xl font-bold tracking-tight text-foreground sm:text-5xl lg:text-[3.35rem] lg:leading-[1.1]">
                Turn raw lectures into structured, exam-ready mastery.
              </h1>

              <p className="max-w-xl text-base leading-7 text-muted-foreground sm:text-lg">
                Upload PDFs, documents, and lecture recordings. Lecture-to-Life transforms your course materials into summaries, concept maps, spaced-repetition flashcards, quizzes, and a citation-backed AI Tutor.
              </p>

              <div className="flex flex-wrap items-center gap-3 pt-1">
                <Button
                  render={<Link href={hasSession ? "/dashboard" : "/register"} />}
                  nativeButton={false}
                  size="lg"
                  className="h-11 rounded-xl px-6 text-sm font-semibold"
                >
                  {hasSession ? "Go to Dashboard" : "Create Free Workspace"}
                  <ArrowRight size={16} />
                </Button>

                <Button
                  render={<Link href="/login" />}
                  nativeButton={false}
                  variant="outline"
                  size="lg"
                  className="h-11 rounded-xl px-6 text-sm font-medium"
                >
                  Sign In
                </Button>
              </div>

              <div className="flex flex-wrap items-center gap-x-5 gap-y-2 pt-2 text-xs font-medium text-muted-foreground">
                <span className="inline-flex items-center gap-1.5">
                  <FileText size={14} className="text-primary" />
                  PDF, DOCX, PPTX, PPT, Images &amp; TXT
                </span>
                <span className="inline-flex items-center gap-1.5">
                  <FileAudio size={14} className="text-primary" />
                  MP3, WAV, M4A, MP4, MOV &amp; WEBM
                </span>
                <span className="inline-flex items-center gap-1.5">
                  <ShieldCheck size={14} className="text-primary" />
                  Private Per-User Isolation
                </span>
              </div>
            </div>

            <div className="lg:col-span-5">
              <Card className="rounded-2xl border-border/90 bg-card/95 py-5 shadow-xl">
                <CardHeader className="border-b border-border/70 px-5 pb-4">
                  <div className="flex items-center justify-between">
                    <div className="flex items-center gap-2">
                      <div className="flex h-8 w-8 items-center justify-center rounded-lg bg-primary/10 text-primary">
                        <Upload size={16} />
                      </div>
                      <div>
                        <CardTitle className="text-sm font-semibold">
                          Lecture Processing Pipeline
                        </CardTitle>
                        <CardDescription className="text-xs">
                          From upload to interactive study session
                        </CardDescription>
                      </div>
                    </div>
                    <Badge variant="outline">RAG + SM-2</Badge>
                  </div>
                </CardHeader>

                <CardContent className="space-y-3 px-5 pt-4">
                  {[
                    {
                      icon: BookOpen,
                      title: "Extraction & OCR",
                      detail: "Page-level PDF, DOCX, TXT, OCR & audio timestamps",
                      tag: "Stage 1",
                    },
                    {
                      icon: Network,
                      title: "Structured Study Bundle",
                      detail: "Summary, key takeaways & hierarchical concept map",
                      tag: "Stage 2",
                    },
                    {
                      icon: Layers,
                      title: "Active Recall & Quizzes",
                      detail: "SM-2 flashcards + source-referenced MCQs",
                      tag: "Stage 3",
                    },
                    {
                      icon: MessageCircle,
                      title: "Cited AI Tutor",
                      detail: "Hybrid vector + lexical retrieval grounded in your notes",
                      tag: "Stage 4",
                    },
                  ].map((row) => {
                    const Icon = row.icon;
                    return (
                      <div
                        key={row.title}
                        className="flex items-start gap-3 rounded-xl border border-border/80 bg-muted/35 p-3"
                      >
                        <div className="flex h-8 w-8 shrink-0 items-center justify-center rounded-lg bg-primary/10 text-primary">
                          <Icon size={16} />
                        </div>
                        <div className="min-w-0 flex-1">
                          <div className="flex items-center justify-between gap-2">
                            <p className="text-xs font-semibold text-foreground">
                              {row.title}
                            </p>
                            <span className="text-[11px] font-medium text-primary">
                              {row.tag}
                            </span>
                          </div>
                          <p className="mt-0.5 text-xs text-muted-foreground">
                            {row.detail}
                          </p>
                        </div>
                      </div>
                    );
                  })}
                </CardContent>
              </Card>
            </div>
          </div>
        </section>

        <SampleLesson />
        <section id="modules" className="mx-auto max-w-6xl px-4 py-16 sm:px-6 md:py-20">
          <div className="max-w-2xl">
            <p className="text-xs font-semibold uppercase tracking-wider text-primary">
              Complete Learning Ecosystem
            </p>
            <h2 className="mt-2 text-3xl font-bold tracking-tight text-foreground">
              Everything you need to understand, practice, and retain.
            </h2>
            <p className="mt-3 text-sm leading-6 text-muted-foreground sm:text-base">
              Built as a cohesive workspace—not a disconnected chat wrapper—so every flashcard, quiz, mind map, and tutor answer traces directly back to your lectures.
            </p>
          </div>

          <div className="mt-10 grid gap-5 sm:grid-cols-2 lg:grid-cols-3">
            {modules.map((mod) => {
              const Icon = mod.icon;
              return (
                <Card
                  key={mod.title}
                  className="rounded-2xl py-5 shadow-xs transition hover:-translate-y-0.5 hover:ring-primary/40 hover:shadow-md"
                >
                  <CardContent className="space-y-3 px-5">
                    <div className="flex h-10 w-10 items-center justify-center rounded-xl bg-primary/10 text-primary">
                      <Icon size={20} />
                    </div>
                    <h3 className="text-base font-semibold text-foreground">
                      {mod.title}
                    </h3>
                    <p className="text-sm leading-6 text-muted-foreground">
                      {mod.description}
                    </p>
                  </CardContent>
                </Card>
              );
            })}
          </div>
        </section>

        <section
          id="workflow"
          className="border-y border-border/70 bg-muted/30 py-16 md:py-20"
        >
          <div className="mx-auto max-w-6xl px-4 sm:px-6">
            <div className="max-w-2xl">
              <p className="text-xs font-semibold uppercase tracking-wider text-primary">
                Workflow
              </p>
              <h2 className="mt-2 text-3xl font-bold tracking-tight text-foreground">
                Three steps from raw lecture files to focused revision.
              </h2>
            </div>

            <div className="mt-10 grid gap-6 md:grid-cols-3">
              {pipelineSteps.map((item) => (
                <Card key={item.step} className="rounded-2xl py-6 shadow-xs">
                  <CardContent className="space-y-3 px-6">
                    <span className="inline-flex rounded-lg bg-primary/10 px-2.5 py-1 font-mono text-xs font-semibold text-primary">
                      Step {item.step}
                    </span>
                    <h3 className="text-lg font-semibold text-foreground">
                      {item.title}
                    </h3>
                    <p className="text-sm leading-6 text-muted-foreground">
                      {item.detail}
                    </p>
                  </CardContent>
                </Card>
              ))}
            </div>
          </div>
        </section>

        <section id="privacy" className="mx-auto max-w-6xl px-4 py-16 sm:px-6 md:py-20">
          <Card className="overflow-hidden rounded-3xl bg-gradient-to-br from-primary/10 via-card to-secondary/40 py-8 shadow-sm">
            <CardContent className="grid items-center gap-8 px-6 md:grid-cols-12 md:px-10">
              <div className="space-y-4 md:col-span-8">
                <div className="inline-flex items-center gap-2 text-xs font-semibold uppercase tracking-wider text-primary">
                  <CalendarDays size={15} />
                  Grounded &amp; Private By Design
                </div>
                <h2 className="text-2xl font-bold tracking-tight text-foreground sm:text-3xl">
                  Built for real coursework, citations, and measurable progress.
                </h2>
                <ul className="grid gap-2.5 text-sm text-muted-foreground sm:grid-cols-2">
                  {[
                    "Every user's lectures and analytics stay isolated",
                    "Tutor answers cite exact pages or timestamps",
                    "Server-side SM-2 spacing and quiz grading",
                    "Real DB-backed mastery and streak tracking",
                  ].map((point) => (
                    <li key={point} className="flex items-start gap-2">
                      <CheckCircle2
                        size={16}
                        className="mt-0.5 shrink-0 text-primary"
                      />
                      <span>{point}</span>
                    </li>
                  ))}
                </ul>
              </div>

              <div className="flex flex-col gap-3 md:col-span-4 md:items-end">
                <Button
                  render={<Link href={hasSession ? "/dashboard" : "/register"} />}
                  nativeButton={false}
                  size="lg"
                  className="h-11 w-full rounded-xl px-6 text-sm font-semibold md:w-auto"
                >
                  {hasSession ? "Open Dashboard" : "Start Studying Now"}
                  <ArrowRight size={16} />
                </Button>
                <Button
                  render={<Link href="/login" />}
                  nativeButton={false}
                  variant="outline"
                  className="w-full rounded-xl md:w-auto"
                >
                  Sign In to Existing Account
                </Button>
              </div>
            </CardContent>
          </Card>
        </section>
      </main>

      <footer className="border-t border-border/80 py-8">
        <div className="mx-auto flex max-w-6xl flex-col items-center justify-between gap-4 px-4 text-xs text-muted-foreground sm:flex-row sm:px-6">
          <div className="flex items-center gap-2 font-medium text-foreground">
            <GraduationCap size={16} className="text-primary" />
            Lecture to Life
          </div>
          <div className="flex items-center gap-5">
            <Link href="/login" className="hover:text-foreground">
              Sign In
            </Link>
            <Link href="/register" className="hover:text-foreground">
              Register
            </Link>
            <Link href="/dashboard" className="hover:text-foreground">
              Workspace
            </Link>
          </div>
        </div>
      </footer>
    </div>
  );
}
