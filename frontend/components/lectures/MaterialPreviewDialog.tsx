"use client";

import { useEffect, useState } from "react";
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
import { extractApiErrorMessage, isMockModeEnabled } from "@/lib/api-client";
import {
  downloadLectureFile,
  fetchLecturePreviewBlob,
} from "@/lib/services/study-service";
import type { Lecture } from "@/types/study";

export interface MaterialPreviewDialogProps {
  lecture: Lecture | null;
  onClose: () => void;
}

export default function MaterialPreviewDialog({
  lecture,
  onClose,
}: MaterialPreviewDialogProps) {
  const mockMode = isMockModeEnabled();
  const [blobUrl, setBlobUrl] = useState<string | null>(null);
  const [loading, setLoading] = useState(false);
  const [error, setError] = useState("");

  const isBinaryMedia =
    lecture?.sourceType === "pdf" ||
    lecture?.sourceType === "image" ||
    lecture?.sourceType === "audio" ||
    lecture?.sourceType === "video";

  useEffect(() => {
    if (!lecture || !isBinaryMedia || mockMode) {
      return;
    }

    let cancelled = false;
    let createdUrl: string | null = null;

    Promise.resolve()
      .then(() => {
        if (!cancelled) {
          setLoading(true);
          setError("");
          setBlobUrl(null);
        }
        return fetchLecturePreviewBlob(lecture.id);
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
      if (createdUrl) {
        URL.revokeObjectURL(createdUrl);
      }
    };
  }, [isBinaryMedia, lecture, mockMode]);

  return (
    <Dialog
      open={Boolean(lecture)}
      onOpenChange={(open) => {
        if (!open) {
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
            {isBinaryMedia && !mockMode ? (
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
                /* eslint-disable-next-line @next/next/no-img-element */
                <img
                  src={blobUrl}
                  alt={lecture.title}
                  className="mx-auto max-h-[58vh] rounded-lg object-contain"
                />
              ) : blobUrl && lecture.sourceType === "audio" ? (
                <div className="space-y-4 py-6">
                  <audio controls src={blobUrl} className="w-full" />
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
                <video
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
          <Button type="button" onClick={onClose}>
            Close
          </Button>
        </DialogFooter>
      </DialogContent>
    </Dialog>
  );
}
