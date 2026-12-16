"use client";

import { useEffect, useState } from "react";
import DiagramPractice from "./DiagramPractice";
import DocumentPractice from "./DocumentPractice";
import { Download, Loader2 } from "lucide-react";
import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import {
  Dialog,
  DialogContent,
  DialogDescription,
  DialogFooter,
  DialogHeader,
  DialogTitle,
} from "@/components/ui/dialog";
import { API_BASE_URL, apiClient, extractApiErrorMessage, isMockModeEnabled } from "@/lib/api-client";
import {
  fetchLectureById,
  downloadLectureFile,
  fetchLecturePreviewBlob,
} from "@/lib/services/study-service";
import type { Lecture } from "@/types/study";

export interface MaterialPreviewDialogProps {
  startAt?: number;
  lecture: Lecture | null;
  onClose: () => void;
}

export default function MaterialPreviewDialog({
  startAt,
  lecture: selected,
  onClose,
}: MaterialPreviewDialogProps) {
  const mockMode = isMockModeEnabled();
  const [error, setError] = useState("");
  const [detail, setDetail] = useState<Lecture | null>(null);
  const fileId = selected?.id;
  const fileType = selected?.sourceType;
  const [practiceId, setPracticeId] = useState("");
  const practicing = !!fileId && fileId === practiceId;
  const hasFigures = !mockMode && (fileType === "pdf" || fileType === "docx" || fileType === "pptx");
  const needsDetail = selected?.segments.length === 0;
  const lecture = detail && fileId === detail.id && selected?.latestJob?.id === detail.latestJob?.id
    ? detail : selected;
  useEffect(() => {
    if (!fileId || mockMode || !needsDetail) return;
    let active = true;
    void fetchLectureById(fileId).then(data => { if (active) setDetail(data); })
      .catch(err => { if (active) setError(extractApiErrorMessage(err).message); });
    return () => { active = false; };
  }, [fileId, needsDetail, mockMode, selected?.latestJob?.id]);
  const [blobUrl, setBlobUrl] = useState<string | null>(null);
  const [loading, setLoading] = useState(false);
  function seekToReference(player: HTMLMediaElement) {
    if (startAt === undefined) return;
    if (startAt >= player.duration) {
      setError("That timestamp is beyond the end of this recording. Check the transcript.");
      return;
    }
    player.currentTime = startAt;
  }

  const isBinaryMedia =
    lecture?.sourceType === "pdf" ||
    lecture?.sourceType === "image" ||
    lecture?.sourceType === "audio" ||
    lecture?.sourceType === "video";

  useEffect(() => {
    if (!fileId || !isBinaryMedia || mockMode || practicing) {
      return;
    }

    let cancelled = false;
    let createdUrl: string | null = null;
    const controller = new AbortController();
    const streaming = fileType === "audio" || fileType === "video";

    Promise.resolve()
      .then(async () => {
        if (!cancelled) {
          setLoading(true);
          setError("");
          setBlobUrl(null);
        }
        if (streaming) {
          const res = await apiClient.post<{path:string}>(`/api/v1/lectures/${fileId}/media-session`, {}, {signal:controller.signal});
          return {blobUrl: API_BASE_URL + res.data.path};
        }
        return fetchLecturePreviewBlob(fileId, controller.signal);
      })
      .then(({ blobUrl: url }) => {
        createdUrl = url;
        if (cancelled) {
          URL.revokeObjectURL(url);
          return;
        }
        setBlobUrl(url);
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
      controller.abort();
      if (createdUrl && !streaming) {
        URL.revokeObjectURL(createdUrl);
      }
    };
  }, [isBinaryMedia, fileId, fileType, mockMode, practicing]);

  return (
    <Dialog
      open={Boolean(lecture)}
      onOpenChange={(open) => {
        if (!open) {
          setPracticeId("");
          onClose();
        }
      }}
    >
      <DialogContent className="sm:max-w-3xl">
        <DialogHeader>
          <div className="flex flex-wrap items-center gap-2">
            <DialogTitle>{lecture?.title}</DialogTitle>
            {lecture && (
              <Badge variant="outline" className="uppercase">
                {lecture.sourceType}
              </Badge>
            )}
          </div>
          <DialogDescription>
            {lecture?.subject}
            {lecture?.filename ? ` · ${lecture.filename}` : ""}
            {lecture?.duration ? ` · ${lecture.duration}` : ""}
          </DialogDescription>
        </DialogHeader>

        {lecture && (
          <div className="max-h-[65vh] overflow-y-auto rounded-xl border border-border bg-muted/20 p-4">
            {hasFigures && <Button size="sm" variant="outline" className="mb-3"
              onClick={() => setPracticeId(practicing ? "" : lecture.id)}>
              {practicing ? "Back to preview" : "Practice diagrams"}
            </Button>}
            {hasFigures && practicing ? <DocumentPractice key={lecture.id} lecture={lecture}/> : isBinaryMedia && !mockMode ? (
              loading ? (
                <div className="flex h-64 items-center justify-center gap-2 text-sm text-muted-foreground">
                  <Loader2 size={18} className="animate-spin text-primary" />
                  Loading material preview...
                </div>
              ) : error ? (
                <div className="space-y-3 py-6 text-center text-sm text-muted-foreground">
                  <p className="text-destructive">{error}</p>
                  {lecture.segments.length > 0 && (
                    <div className="space-y-2 text-left">
                      {lecture.segments.slice(0, 4).map((seg) => (
                        <div
                          key={seg.id}
                          className="rounded-lg border border-border bg-card p-3"
                        >
                          <p className="text-xs font-semibold text-foreground">
                            {seg.label} ({seg.reference})
                          </p>
                          <p className="mt-1 text-xs leading-5 text-muted-foreground">
                            {seg.text}
                          </p>
                        </div>
                      ))}
                    </div>
                  )}
                </div>
              ) : blobUrl && lecture.sourceType === "image" ? (
                <DiagramPractice key={lecture.id} lecture={lecture} src={blobUrl}
                  onSaved={(diagramMasks) => setDetail({ ...lecture, diagramMasks })} />
              ) : blobUrl && lecture.sourceType === "audio" ? (
                <div className="space-y-4 py-6">
                  <audio preload="metadata" crossOrigin="use-credentials" controls src={blobUrl} className="w-full"
                    onLoadedMetadata={event => seekToReference(event.currentTarget)} />
                  {lecture.segments.length > 0 && (
                    <div className="space-y-2">
                      {lecture.segments.slice(0, 5).map((seg) => (
                        <div
                          key={seg.id}
                          className="rounded-lg border border-border bg-card p-3"
                        >
                          <p className="text-xs font-semibold text-foreground">
                            {seg.label} · {seg.reference}
                          </p>
                          <p className="mt-1 text-xs text-muted-foreground">
                            {seg.text}
                          </p>
                        </div>
                      ))}
                    </div>
                  )}
                </div>
              ) : blobUrl && lecture.sourceType === "video" ? (
                <video preload="metadata" crossOrigin="use-credentials"
                  onLoadedMetadata={event => seekToReference(event.currentTarget)}
                  controls
                  src={blobUrl}
                  className="mx-auto max-h-[55vh] w-full rounded-lg bg-black"
                />
              ) : blobUrl && lecture.sourceType === "pdf" ? (
                <iframe
                  title={lecture.title}
                  src={blobUrl}
                  className="h-[58vh] w-full rounded-lg border border-border bg-white"
                />
              ) : null
            ) : lecture.segments.length > 0 ? (
              <div className="space-y-3">
                {lecture.segments.map((seg) => (
                  <div
                    key={seg.id}
                    className="rounded-lg border border-border bg-card p-3.5"
                  >
                    <div className="flex items-center justify-between gap-2">
                      <p className="text-xs font-semibold text-foreground">
                        {seg.label}
                      </p>
                      <Badge variant="secondary">{seg.reference}</Badge>
                    </div>
                    <p className="mt-1.5 whitespace-pre-line text-xs leading-6 text-muted-foreground">
                      {seg.text}
                    </p>
                  </div>
                ))}
              </div>
            ) : (
              <p className="py-8 text-center text-sm text-muted-foreground">
                {lecture.summary || "No extracted preview content available yet."}
              </p>
            )}
          </div>
        )}

        <DialogFooter>
          {lecture && !mockMode && (
            <Button
              type="button"
              variant="outline"
              onClick={() =>
                void downloadLectureFile(
                  lecture.id,
                  lecture.filename || lecture.title
                )
              }
            >
              <Download size={14} />
              Download Original
            </Button>
          )}
          <Button type="button" onClick={() => {setPracticeId(""); onClose();}}>
            Close
          </Button>
        </DialogFooter>
      </DialogContent>
    </Dialog>
  );
}
