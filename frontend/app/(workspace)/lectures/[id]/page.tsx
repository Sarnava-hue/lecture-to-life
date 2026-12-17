"use client";

import { useCallback, useEffect, useState } from "react";
import Link from "next/link";
import { useParams } from "next/navigation";
import {
  AlertTriangle,
  ArrowLeft,
  BookOpen,
  BookX,
  ClipboardCheck,
  Clock3,
  Eye,
  Layers,
  Loader2,
  MessageCircle,
  RefreshCw,
  Upload,
} from "lucide-react";
import LectureDetailTabs from "@/components/lectures/LectureDetailTabs";
import RevisionCompare from "@/components/lectures/RevisionCompare";
import StudyUpdate from "@/components/lectures/StudyUpdate";
import SharePanel from "@/components/lectures/SharePanel";
import MaterialPreviewDialog from "@/components/lectures/MaterialPreviewDialog";
import { transcriptDraft } from "@/lib/recording";
import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import { Card, CardContent } from "@/components/ui/card";
import { extractApiErrorMessage, isMockModeEnabled } from "@/lib/api-client";
import { flashcardsData, lecturesData } from "@/lib/mock-data";
import {
  fetchFlashcards,
  fetchLectureById,
  fetchLectureJobs,
  fetchLectureStatus,
  reprocessLecture,
} from "@/lib/services/study-service";
import type { Flashcard, Lecture, ProcessingJob } from "@/types/study";

export default function LectureDetailPage() {
  const params = useParams<{ id: string }>();
  const id = params?.id ?? "";
  const mockMode = isMockModeEnabled();

  const [lecture, setLecture] = useState<Lecture | null>(() =>
    mockMode ? lecturesData.find((item) => item.id === id) ?? null : null
  );
  const [lectureFlashcards, setLectureFlashcards] = useState<Flashcard[]>(() =>
    mockMode ? flashcardsData.filter((card) => card.lectureId === id) : []
  );
  const [jobs, setJobs] = useState<ProcessingJob[]>([]);
  const [loading, setLoading] = useState(!mockMode);
  const [previewOpen, setPreviewOpen] = useState(false);
  const [startAt, setStartAt] = useState<number>();
  const [retrying, setRetrying] = useState(false);
  const [loadError, setLoadError] = useState("");
  const [actionError, setActionError] = useState("");

  const reloadSession = useCallback(async () => {
    if (mockMode || !id) {
      return;
    }
    const [loadedLecture, loadedCards, loadedJobs] = await Promise.all([
      fetchLectureById(id),
      fetchFlashcards(id).catch(() => []),
      fetchLectureJobs(id).catch(() => [] as ProcessingJob[]),
    ]);
    setLecture(loadedLecture);
    setLectureFlashcards(loadedCards);
    setJobs(loadedJobs);
  }, [id, mockMode]);

  useEffect(() => {
    if (mockMode || !id) {
      return;
    }

    let cancelled = false;
    void Promise.all([
      fetchLectureById(id),
      fetchFlashcards(id).catch(() => []),
      fetchLectureJobs(id).catch(() => [] as ProcessingJob[]),
    ])
      .then(([loadedLecture, loadedCards, loadedJobs]) => {
        if (!cancelled) {
          setLecture(loadedLecture);
          setLectureFlashcards(loadedCards);
          setJobs(loadedJobs);
        }
      })
      .catch((err) => {
        if (!cancelled) {
          const problem = extractApiErrorMessage(err);
          setLoadError(problem.status === 404 ? "" : problem.message);
          setLecture(null);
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
  }, [id, mockMode]);

  const activeStatus = lecture?.status;
  useEffect(() => {
    if (
      mockMode ||
      !id ||
      (activeStatus !== "pending" && activeStatus !== "processing")
    ) {
      return;
    }

    let cancelled = false;
    let checking = false;
    const timer = window.setInterval(() => {
      if (checking || document.hidden) return;
      checking = true;
      void fetchLectureStatus(id)
        .then((statusRes) => {
          if (cancelled) {
            return;
          }
          if (statusRes.status === "ready" || statusRes.status === "failed") {
            return reloadSession();
          } else {
            setLecture((prev) =>
              prev
                ? {
                    ...prev,
                    status: statusRes.status,
                    latestJob: prev.latestJob ? { ...prev.latestJob, canRecover: statusRes.can_recover, progress: statusRes.progress ?? prev.latestJob.progress, attempts: statusRes.attempts ?? prev.latestJob.attempts } : null,
                    processingStage: statusRes.stage ?? prev.processingStage,
                    processingAttempts:
                      statusRes.attempts ?? prev.processingAttempts,
                  }
                : prev
            );
          }
        })
        .catch(() => {
          // Keep polling until next tick.
        }).finally(() => { checking = false; });
    }, 2500);

    return () => {
      cancelled = true;
      window.clearInterval(timer);
    };
  }, [activeStatus, id, mockMode, reloadSession]);

  async function handleRetry(transcript?: string | null) {
    if (!lecture) {
      return;
    }
    setRetrying(true);
    setActionError("");
    try {
      const job = await reprocessLecture(lecture.id, undefined, transcript, lecture.status === "ready");
      setLecture(current => current && current.id === lecture.id
        ? {...current, status:"pending", progress:0, processingStage:"queued", latestJob:null}
        : current);
      if (job.status === "ready" || job.status === "failed") await reloadSession();
    } catch (err) {
      setActionError(extractApiErrorMessage(err).message);
    } finally {
      setRetrying(false);
    }
  }

  if (loading) {
    return (
      <Card className="mx-auto mt-10 max-w-lg rounded-2xl py-10 text-center shadow-sm">
        <CardContent className="flex items-center justify-center gap-2 text-sm text-muted-foreground">
          <Loader2 size={18} className="animate-spin text-primary" />
          Loading study session...
        </CardContent>
      </Card>
    );
  }

  if (!lecture) {
    return (
      <Card className="mx-auto mt-10 max-w-lg rounded-2xl py-8 text-center shadow-sm">
        <CardContent className="space-y-4 px-6">
          <div className="mx-auto flex h-12 w-12 items-center justify-center rounded-xl bg-primary/10 text-primary">
            <BookX size={24} />
          </div>

          <div>
            <h1 className="text-xl font-bold text-foreground">
              {loadError ? "Could not load this study session" : "Lecture not found"}
            </h1>
            <p className="mt-1.5 text-sm text-muted-foreground">
              {loadError || "We couldn’t find a study session for that lecture ID."}
            </p>
          </div>

          <div className="flex flex-wrap justify-center gap-3 pt-2">
            {loadError && <Button onClick={() => window.location.reload()}>Try again</Button>}
            <Button
              render={<Link href="/lectures" />}
              nativeButton={false}
              variant="outline"
            >
              <ArrowLeft size={15} />
              Back to Lectures
            </Button>
            <Button render={<Link href="/lectures/upload" />} nativeButton={false}>
              <Upload size={15} />
              Upload Lecture
            </Button>
          </div>
        </CardContent>
      </Card>
    );
  }

  const latestJob = lecture.latestJob ?? jobs[0] ?? null;
  const hasDraft = Boolean(latestJob?.details?.awaitingReview);
  const retained = latestJob?.details?.retained;

  return (
    <div className="space-y-6">
      <div>
        <Link
          href="/lectures"
          className="inline-flex items-center gap-2 text-sm font-medium text-muted-foreground transition hover:text-primary"
        >
          <ArrowLeft size={16} />
          Back to Lectures
        </Link>

        <div className="mt-4 flex flex-col gap-4 lg:flex-row lg:items-center lg:justify-between">
          <div className="flex items-start gap-4">
            <div className="flex h-12 w-12 shrink-0 items-center justify-center rounded-xl bg-primary/10 text-primary">
              <BookOpen size={22} />
            </div>

            <div>
              <h1 className="text-2xl font-bold text-foreground md:text-3xl">
                {lecture.title}
              </h1>

              <div className="mt-2 flex flex-wrap items-center gap-2.5 text-sm text-muted-foreground">
                <Badge variant="secondary">{lecture.subject}</Badge>
                <Badge variant="outline" className="uppercase">
                  {lecture.sourceType}
                </Badge>
                <Badge
                  variant={lecture.status === "failed" ? "destructive" : "secondary"}
                  className="capitalize"
                >
                  {lecture.status === "pending" ? "Queued" : lecture.status}
                </Badge>

                <span className="flex items-center gap-1">
                  <Clock3 size={15} />
                  {lecture.duration}
                </span>

                {latestJob && (
                  <span className="text-xs text-muted-foreground">
                    {latestJob.status === "ready" ? String(latestJob.details?.generation ?? "Study materials ready") :
                      `${latestJob.stage} · attempt ${latestJob.attempts} of ${latestJob.maxAttempts}`}
                  </span>
                )}
              </div>
            </div>
          </div>

          <div className="flex flex-wrap gap-2">
            <Button
              type="button"
              variant="outline"
              size="sm"
              onClick={() => setPreviewOpen(true)}
            >
              <Eye size={15} />
              Preview
            </Button>
            <Button
              type="button"
              variant="outline"
              size="sm"
              disabled={
                retrying || hasDraft ||
                ((lecture.status === "pending" || lecture.status === "processing") && !latestJob?.canRecover)
              }
              onClick={() => void handleRetry()}
            >
              <RefreshCw size={15} className={retrying ? "animate-spin" : ""} />
              {lecture.status === "failed" ? "Retry" : "Reprocess"}
            </Button>
            <Button
              render={<Link href={`/flashcards?lectureId=${lecture.id}`} />}
              nativeButton={false}
              variant="outline"
              size="sm"
            >
              <Layers size={15} />
              Flashcards
            </Button>
            <Button
              render={<Link href={`/quizzes?lectureId=${lecture.id}`} />}
              nativeButton={false}
              variant="outline"
              size="sm"
            >
              <ClipboardCheck size={15} />
              Quiz
            </Button>
            <Button
              render={<Link href={`/tutor?lectureId=${lecture.id}`} />}
              nativeButton={false}
              size="sm"
            >
              <MessageCircle size={15} />
              Ask Tutor
            </Button>
          </div>
        </div>
      </div>

      {(lecture.status === "pending" || lecture.status === "processing") && (
        <div className="flex items-center justify-between gap-3 rounded-xl border border-primary/20 bg-primary/5 px-4 py-3 text-sm text-foreground">
          <div className="flex items-center gap-2.5">
            <Loader2 size={16} className="animate-spin text-primary" />
            <span>
              {lecture.status === "pending"
                ? "Lecture is queued for background extraction."
                : `Processing stage: ${lecture.processingStage || "extracting"}.`}
            </span>
          </div>
          {latestJob && (
            <span className="text-xs text-muted-foreground">
              Attempt {latestJob.attempts}/{latestJob.maxAttempts} ({latestJob.progress}%)
            </span>
          )}
        </div>
      )}

      {lecture.status === "failed" && (
        <div className="flex flex-wrap items-center justify-between gap-3 rounded-xl border border-destructive/30 bg-destructive/10 px-4 py-3 text-sm text-destructive">
          <div className="flex items-center gap-2.5">
            <AlertTriangle size={16} />
            <span>
              {lecture.errorMessage || "Lecture extraction failed on the server."}
            </span>
          </div>
          <Button
            type="button"
            size="sm"
            variant="outline"
            disabled={retrying}
            onClick={() => void handleRetry()}
          >
            <RefreshCw size={14} className={retrying ? "animate-spin" : ""} />
            Retry Processing
          </Button>
        </div>
      )}

      {hasDraft && <StudyUpdate key={"draft-" + latestJob?.id} lecture={lecture} reload={reloadSession} />}
      {lecture.status === "ready" && latestJob?.status === "failed" && (
        <p role="alert">The update failed. Your published version is still available. {lecture.errorMessage}</p>
      )}
      {Array.isArray(retained) && retained.length > 0 && (
        <p role="status">The {retained.join(" and ")} still refer to an earlier transcript.</p>
      )}
      {!mockMode && !hasDraft && (lecture.status === "ready" || lecture.status === "failed") && (
        <details key={`correction-${lecture.id}-${lecture.latestJob?.id}`} className="rounded-xl border bg-card px-4 py-3 text-sm">
          <summary className="cursor-pointer font-medium">
            {lecture.hasTranscriptOverride ? "Edit your supplied transcript" : "Supply a transcript or correct the extracted text"}
          </summary>
          <form className="mt-3 space-y-3" onSubmit={event => {
            event.preventDefault();
            const transcript = String(new FormData(event.currentTarget).get("transcript") || "");
            if (transcript.trim()) void handleRetry(transcript);
          }}>
            <p className="text-muted-foreground">
              Paste plain text with a blank line between sections. Processing will use this text in place
              of extraction until you switch back to the original file. Your original, notes, cards and
              quizzes stay saved. Existing study materials may refer to earlier sections.
            </p>
            {(lecture.sourceType === "audio" || lecture.sourceType === "video") && (
              <label className="block">
                Import captions (.srt or .vtt). Review the text before processing.
                <input className="mt-2 block max-w-full" type="file" accept=".srt,.vtt"
                  aria-label="Import captions" disabled={retrying}
                  onChange={async event => {
                    const file = event.target.files?.[0];
                    const field = event.target.form?.elements.namedItem("transcript");
                    if (!file || !(field instanceof HTMLTextAreaElement)) return;
                    if (file.size > 8_000_000) {
                      setActionError("Choose a caption file under 8 MB.");
                      return;
                    }
                    try {
                      const text = await file.text();
                      if (!text.includes("-->") || text.length > 2_000_000 || text.includes("\u0000")) {
                        setActionError("Choose UTF-8 subtitles with cue times and up to two million characters.");
                        return;
                      }
                      field.value = text;
                      setActionError("");
                      field.focus();
                    } catch {
                      setActionError("Could not read these captions. Paste them below instead.");
                    }
                  }} />
              </label>
            )}
            <textarea name="transcript" aria-label="Corrected lecture transcript" required rows={8}
              className="w-full rounded-lg border bg-background p-3"
              defaultValue={transcriptDraft(lecture.segments)} />
            <div className="flex flex-wrap gap-2">
              <Button type="submit" disabled={retrying}>Process transcript</Button>
              {lecture.hasTranscriptOverride && <Button type="button" variant="outline" disabled={retrying}
                onClick={() => void handleRetry(null)}>Extract from original file</Button>}
            </div>
          </form>
        </details>
      )}

      {!mockMode && !hasDraft && lecture.status === "ready" && <RevisionCompare key={`versions-${lecture.id}-${latestJob?.id}`} lecture={lecture}/>}

      {actionError && (
        <div
          role="alert"
          className="rounded-xl border border-destructive/30 bg-destructive/10 px-4 py-3 text-sm text-destructive"
        >
          {actionError}
        </div>
      )}

      <LectureDetailTabs key={`${lecture.id}-${lecture.latestJob?.id}-${lecture.status}-${hasDraft}`} lecture={lecture} flashcards={lectureFlashcards}
        onSeek={!mockMode && (lecture.sourceType === "audio" || lecture.sourceType === "video")
          ? time => { setStartAt(time); setPreviewOpen(true); } : undefined} />

      {!mockMode && lecture.status === "ready" && <SharePanel key={`sharing-${lecture.id}-${latestJob?.id}-${hasDraft}`} lecture={lecture} />}
      <MaterialPreviewDialog
        startAt={startAt}
        lecture={previewOpen ? lecture : null}
        onClose={() => { setPreviewOpen(false); setStartAt(undefined); }}
      />
    </div>
  );
}
