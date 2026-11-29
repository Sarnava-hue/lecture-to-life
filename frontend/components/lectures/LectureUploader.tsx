"use client";

import {
  useEffect,
  useRef,
  useState,
  type ChangeEvent,
  type DragEvent,
  type KeyboardEvent,
} from "react";
import Link from "next/link";
import {
  AlertCircle,
  ArrowRight,
  CheckCircle2,
  CopyCheck,
  FileAudio,
  FileImage,
  FileText,
  Film,
  Loader2,
  Plus,
  Presentation,
  RotateCcw,
  Upload,
  X,
} from "lucide-react";
import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import { Card, CardContent } from "@/components/ui/card";
import { Input } from "@/components/ui/input";
import { Progress } from "@/components/ui/progress";
import { extractApiErrorMessage, isMockModeEnabled } from "@/lib/api-client";
import {
  fetchCourses,
  fetchFolders,
  fetchSubjects,
  pollLectureStatus,
  uploadLecture,
} from "@/lib/services/study-service";
import type {
  CourseItem,
  FolderItem,
  GenerationTarget,
  SubjectItem,
} from "@/types/api";

type ItemStatus =
  | "idle"
  | "uploading"
  | "processing"
  | "success"
  | "duplicate"
  | "error";

interface QueuedFileItem {
  localId: string;
  file: File;
  title: string;
  progress: number;
  status: ItemStatus;
  stage?: string;
  attempts?: number;
  maxAttempts?: number;
  error: string;
  lectureId: string | null;
  duplicateLectureId?: string;
  duplicateLectureTitle?: string;
}

const MAX_FILE_SIZE = 100 * 1024 * 1024;

const ALLOWED_TYPES = [
  "application/pdf",
  "application/vnd.openxmlformats-officedocument.wordprocessingml.document",
  "application/vnd.openxmlformats-officedocument.presentationml.presentation",
  "application/vnd.ms-powerpoint",
  "text/plain",
  "image/png",
  "image/jpeg",
  "image/jpg",
  "audio/mpeg",
  "audio/mp3",
  "audio/wav",
  "audio/x-wav",
  "audio/wave",
  "audio/mp4",
  "audio/x-m4a",
  "audio/m4a",
  "video/mp4",
  "video/quicktime",
  "video/webm",
  "audio/webm",
];

const ALLOWED_EXTENSIONS = [
  ".pdf",
  ".docx",
  ".txt",
  ".pptx",
  ".ppt",
  ".png",
  ".jpg",
  ".jpeg",
  ".mp3",
  ".wav",
  ".m4a",
  ".mp4",
  ".mov",
  ".webm",
];

const GENERATION_OPTIONS: { id: GenerationTarget; label: string }[] = [
  { id: "summary", label: "AI Summary" },
  { id: "flashcards", label: "Flashcards" },
  { id: "quiz", label: "Practice Quiz" },
  { id: "conceptMap", label: "Concept Map" },
];

function stripExtension(filename: string): string {
  return filename.replace(/\.[^/.]+$/, "").replace(/[_-]+/g, " ").trim();
}

function renderFileIcon(file: File) {
  const name = file.name.toLowerCase();
  if (file.type.startsWith("image/") || /\.(png|jpg|jpeg)$/.test(name)) {
    return <FileImage size={20} />;
  }
  if (file.type.startsWith("video/") || /\.(mp4|mov|webm)$/.test(name)) {
    return <Film size={20} />;
  }
  if (file.type.startsWith("audio/") || /\.(mp3|wav|m4a)$/.test(name)) {
    return <FileAudio size={20} />;
  }
  if (/\.(pptx|ppt)$/.test(name)) {
    return <Presentation size={20} />;
  }
  return <FileText size={20} />;
}

export default function LectureUploader() {
  const mockMode = isMockModeEnabled();
  const inputRef = useRef<HTMLInputElement | null>(null);
  const controllersRef = useRef<Record<string, AbortController>>({});

  const [queue, setQueue] = useState<QueuedFileItem[]>([]);
  const [subject, setSubject] = useState("");
  const [subjectId, setSubjectId] = useState("");
  const [courseId, setCourseId] = useState("");
  const [folderId, setFolderId] = useState("");
  const [tagsInput, setTagsInput] = useState("");
  const [selectedTargets, setSelectedTargets] = useState<GenerationTarget[]>([
    "summary",
    "flashcards",
    "quiz",
    "conceptMap",
  ]);
  const [isDragging, setIsDragging] = useState(false);
  const [validationError, setValidationError] = useState("");

  const [subjects, setSubjects] = useState<SubjectItem[]>([]);
  const [courses, setCourses] = useState<CourseItem[]>([]);
  const [folders, setFolders] = useState<FolderItem[]>([]);

  useEffect(() => {
    const controllers = controllersRef.current;
    return () => {
      for (const controller of Object.values(controllers)) {
        controller.abort();
      }
    };
  }, []);

  useEffect(() => {
    if (mockMode) {
      return;
    }
    let cancelled = false;
    void Promise.allSettled([fetchSubjects(), fetchCourses(), fetchFolders()]).then(
      ([subRes, courseRes, folderRes]) => {
        if (cancelled) {
          return;
        }
        if (subRes.status === "fulfilled") {
          setSubjects(subRes.value);
        }
        if (courseRes.status === "fulfilled") {
          setCourses(courseRes.value);
        }
        if (folderRes.status === "fulfilled") {
          setFolders(folderRes.value);
        }
      }
    );
    return () => {
      cancelled = true;
    };
  }, [mockMode]);

  function isSupportedFile(selectedFile: File): boolean {
    if (selectedFile.type && ALLOWED_TYPES.includes(selectedFile.type)) {
      return true;
    }
    const lowerName = selectedFile.name?.toLowerCase() ?? "";
    return ALLOWED_EXTENSIONS.some((ext) => lowerName.endsWith(ext));
  }

  function validateFile(selectedFile: File): string | null {
    if (!isSupportedFile(selectedFile)) {
      return "Please upload a PDF, DOCX, TXT, PPTX, PPT, PNG, JPG, JPEG, MP3, WAV, M4A, MP4, MOV, or WEBM file.";
    }
    if (selectedFile.size === 0) {
      return `"${selectedFile.name}" is empty.`;
    }
    if (selectedFile.size > MAX_FILE_SIZE) {
      return `"${selectedFile.name}" exceeds the 100 MB limit.`;
    }
    return null;
  }

  function addFilesToQueue(fileList: FileList | File[]) {
    const incoming = Array.from(fileList);
    if (incoming.length === 0) {
      return;
    }

    const errors: string[] = [];
    const additions: QueuedFileItem[] = [];

    for (const selectedFile of incoming) {
      const err = validateFile(selectedFile);
      if (err) {
        errors.push(err);
        continue;
      }
      additions.push({
        localId: `${Date.now()}-${Math.random().toString(36).slice(2, 8)}`,
        file: selectedFile,
        title: stripExtension(selectedFile.name),
        progress: 0,
        status: "idle",
        error: "",
        lectureId: null,
      });
    }

    setValidationError(errors.join(" "));
    if (additions.length > 0) {
      setQueue((prev) => [...prev, ...additions]);
    }
  }

  function handleInputChange(event: ChangeEvent<HTMLInputElement>) {
    if (event.target.files) {
      addFilesToQueue(event.target.files);
      event.target.value = "";
    }
  }

  function handleDrop(event: DragEvent<HTMLDivElement>) {
    event.preventDefault();
    setIsDragging(false);
    if (event.dataTransfer.files) {
      addFilesToQueue(event.dataTransfer.files);
    }
  }

  function handleDropzoneKeyDown(event: KeyboardEvent<HTMLDivElement>) {
    if (event.key === "Enter" || event.key === " ") {
      event.preventDefault();
      inputRef.current?.click();
    }
  }

  function updateItem(localId: string, patch: Partial<QueuedFileItem>) {
    setQueue((prev) =>
      prev.map((item) =>
        item.localId === localId ? { ...item, ...patch } : item
      )
    );
  }

  function removeItem(localId: string) {
    controllersRef.current[localId]?.abort();
    delete controllersRef.current[localId];
    setQueue((prev) => prev.filter((item) => item.localId !== localId));
  }

  function toggleTarget(target: GenerationTarget) {
    setSelectedTargets((prev) =>
      prev.includes(target)
        ? prev.filter((item) => item !== target)
        : [...prev, target]
    );
  }

  async function processSingleItem(
    item: QueuedFileItem,
    allowDuplicate = false
  ) {
    if (!item.title.trim()) {
      updateItem(item.localId, {
        status: "error",
        error: "Please enter a lecture title before processing.",
      });
      return;
    }

    controllersRef.current[item.localId]?.abort();
    const controller = new AbortController();
    controllersRef.current[item.localId] = controller;

    updateItem(item.localId, {
      status: "uploading",
      progress: 10,
      error: "",
    });

    const parsedTags = tagsInput
      .split(",")
      .map((t) => t.trim())
      .filter(Boolean);

    const selectedSubjectObj = subjects.find((s) => s.id === subjectId);
    const resolvedSubject =
      subject.trim() || selectedSubjectObj?.name || "General";

    try {
      const uploadRes = await uploadLecture(
        item.file,
        {
          title: item.title.trim(),
          subject: resolvedSubject,
          targets: selectedTargets,
          subjectId: subjectId || null,
          courseId: courseId || null,
          folderId: folderId || null,
          tags: parsedTags,
          allowDuplicate,
        },
        {
          signal: controller.signal,
          onProgress: (pct) => updateItem(item.localId, { progress: pct }),
        }
      );

      updateItem(item.localId, {
        lectureId: uploadRes.lecture_id,
        status: "processing",
        stage: uploadRes.status === "pending" ? "queued" : "processing",
        progress: 88,
      });

      const finalStatus = await pollLectureStatus(uploadRes.lecture_id, {
        signal: controller.signal,
        onTick: (tick) => {
          updateItem(item.localId, {
            ...(typeof tick.progress === "number"
              ? { progress: tick.progress }
              : {}),
            stage: tick.stage ?? (tick.status === "pending" ? "queued" : undefined),
            attempts: tick.attempts ?? undefined,
            maxAttempts: tick.max_attempts ?? undefined,
          });
        },
      });

      if (finalStatus.status === "failed") {
        updateItem(item.localId, {
          status: "error",
          error: finalStatus.error || "Processing failed on the server.",
        });
        return;
      }

      updateItem(item.localId, {
        progress: 100,
        status: "success",
      });
    } catch (err) {
      if (controller.signal.aborted) {
        return;
      }
      const normalized = extractApiErrorMessage(err);
      if (normalized.status === 409 && normalized.duplicateLectureId) {
        updateItem(item.localId, {
          status: "duplicate",
          error: normalized.message,
          duplicateLectureId: normalized.duplicateLectureId,
          duplicateLectureTitle: normalized.duplicateLectureTitle,
        });
        return;
      }
      updateItem(item.localId, {
        status: "error",
        error: normalized.message,
      });
    }
  }

  async function handleUploadAll() {
    setValidationError("");
    if (queue.length === 0) {
      setValidationError("Please select at least one material file.");
      return;
    }
    if (selectedTargets.length === 0) {
      setValidationError("Select at least one resource type to generate.");
      return;
    }

    const pending = queue.filter((item) => item.status === "idle");
    for (const item of pending) {
      await processSingleItem(item, false);
    }
  }

  const hasIdleItems = queue.some((item) => item.status === "idle");
  const isBusy = queue.some(
    (item) => item.status === "uploading" || item.status === "processing"
  );

  return (
    <div className="space-y-5">
      <div
        role="button"
        tabIndex={0}
        aria-label="Upload lecture files"
        onClick={() => inputRef.current?.click()}
        onKeyDown={handleDropzoneKeyDown}
        onDragOver={(event) => {
          event.preventDefault();
          setIsDragging(true);
        }}
        onDragLeave={() => setIsDragging(false)}
        onDrop={handleDrop}
        className={`flex ${queue.length > 0 ? "min-h-40 py-6" : "min-h-72"} w-full cursor-pointer flex-col items-center justify-center rounded-2xl border-2 border-dashed px-6 text-center transition focus-visible:outline-2 focus-visible:outline-offset-2 focus-visible:outline-ring ${
          isDragging
            ? "border-primary bg-primary/10"
            : "border-border bg-card hover:border-primary/60 hover:bg-muted/40"
        }`}
      >
        <div className="flex h-12 w-12 items-center justify-center rounded-2xl bg-primary/10 text-primary">
          <Upload size={23} />
        </div>

        <h2 className="mt-4 text-lg font-semibold text-foreground">
          {queue.length > 0
            ? "Drop more files to add to the batch"
            : "Drop your lecture materials here"}
        </h2>

        <p className="mt-1.5 text-sm text-muted-foreground">
          or click to browse single or multiple files
        </p>

        <p className="mt-3 text-xs text-muted-foreground">
          PDF, DOCX, TXT, PPTX, PPT · Images (PNG, JPG, JPEG) · Audio/Video (MP3, WAV, M4A, MP4, MOV, WEBM) · Max 100 MB each
        </p>
      </div>

      <input
        ref={inputRef}
        type="file"
        multiple
        accept=".pdf,.docx,.txt,.pptx,.ppt,.png,.jpg,.jpeg,.mp3,.wav,.m4a,.mp4,.mov,.webm"
        onChange={handleInputChange}
        className="hidden"
      />

      {validationError && (
        <div
          role="alert"
          aria-live="polite"
          className="flex items-start gap-3 rounded-xl border border-destructive/30 bg-destructive/10 p-4 text-sm text-destructive"
        >
          <AlertCircle size={18} className="mt-0.5 shrink-0" />
          <p>{validationError}</p>
        </div>
      )}

      {queue.length > 0 && (
        <Card className="rounded-2xl py-5 shadow-sm">
          <CardContent className="space-y-5 px-5">
            <div className="grid gap-4 sm:grid-cols-2">
              <div className="space-y-1.5">
                <label
                  htmlFor="lecture-subject"
                  className="text-xs font-medium text-foreground"
                >
                  Subject Name
                </label>
                <Input
                  id="lecture-subject"
                  value={subject}
                  onChange={(event) => setSubject(event.target.value)}
                  placeholder="e.g. Artificial Intelligence"
                />
              </div>

              <div className="space-y-1.5">
                <label
                  htmlFor="lecture-tags"
                  className="text-xs font-medium text-foreground"
                >
                  Tags (comma-separated)
                </label>
                <Input
                  id="lecture-tags"
                  value={tagsInput}
                  onChange={(event) => setTagsInput(event.target.value)}
                  placeholder="e.g. midterm, neural-nets, week-3"
                />
              </div>
            </div>

            {(subjects.length > 0 || courses.length > 0 || folders.length > 0) && (
              <div className="grid gap-3 sm:grid-cols-3">
                {subjects.length > 0 && (
                  <div className="space-y-1">
                    <label
                      htmlFor="upload-subject-select"
                      className="text-xs font-medium text-muted-foreground"
                    >
                      Subject Record
                    </label>
                    <select
                      id="upload-subject-select"
                      value={subjectId}
                      onChange={(e) => setSubjectId(e.target.value)}
                      className="h-9 w-full rounded-lg border border-border bg-background px-2.5 text-sm"
                    >
                      <option value="">None (use name)</option>
                      {subjects.map((s) => (
                        <option key={s.id} value={s.id}>
                          {s.name}
                        </option>
                      ))}
                    </select>
                  </div>
                )}

                {courses.length > 0 && (
                  <div className="space-y-1">
                    <label
                      htmlFor="upload-course-select"
                      className="text-xs font-medium text-muted-foreground"
                    >
                      Course
                    </label>
                    <select
                      id="upload-course-select"
                      value={courseId}
                      onChange={(e) => setCourseId(e.target.value)}
                      className="h-9 w-full rounded-lg border border-border bg-background px-2.5 text-sm"
                    >
                      <option value="">No course</option>
                      {courses.map((c) => (
                        <option key={c.id} value={c.id}>
                          {c.code ? `${c.code} · ${c.title}` : c.title}
                        </option>
                      ))}
                    </select>
                  </div>
                )}

                {folders.length > 0 && (
                  <div className="space-y-1">
                    <label
                      htmlFor="upload-folder-select"
                      className="text-xs font-medium text-muted-foreground"
                    >
                      Folder
                    </label>
                    <select
                      id="upload-folder-select"
                      value={folderId}
                      onChange={(e) => setFolderId(e.target.value)}
                      className="h-9 w-full rounded-lg border border-border bg-background px-2.5 text-sm"
                    >
                      <option value="">Root library</option>
                      {folders.map((f) => (
                        <option key={f.id} value={f.id}>
                          {f.name}
                        </option>
                      ))}
                    </select>
                  </div>
                )}
              </div>
            )}

            <div className="space-y-2">
              <span className="block text-xs font-medium text-foreground">
                Generate study materials
              </span>
              <div className="flex flex-wrap gap-2">
                {GENERATION_OPTIONS.map((option) => {
                  const active = selectedTargets.includes(option.id);
                  return (
                    <button
                      key={option.id}
                      type="button"
                      onClick={() => toggleTarget(option.id)}
                      className="rounded-full outline-none"
                    >
                      <Badge
                        variant={active ? "default" : "outline"}
                        className="cursor-pointer px-3 py-1 text-xs"
                      >
                        {option.label}
                      </Badge>
                    </button>
                  );
                })}
              </div>
            </div>

            <div className="space-y-3 border-t border-border pt-4">
              {queue.map((item, idx) => (
                <div
                  key={item.localId}
                  className="space-y-3 rounded-xl border border-border bg-muted/20 p-4"
                >
                  <div className="flex items-start gap-3">
                    <div className="flex h-10 w-10 shrink-0 items-center justify-center rounded-xl bg-primary/10 text-primary">
                      {renderFileIcon(item.file)}
                    </div>

                    <div className="min-w-0 flex-1 space-y-2">
                      <div className="flex flex-wrap items-center justify-between gap-2">
                        <div className="min-w-0">
                          <p className="truncate text-sm font-medium text-foreground">
                            {item.file.name}
                          </p>
                          <p className="text-xs text-muted-foreground">
                            {(item.file.size / (1024 * 1024)).toFixed(2)} MB
                          </p>
                        </div>

                        <div className="flex items-center gap-2">
                          <Badge
                            variant={
                              item.status === "success"
                                ? "default"
                                : item.status === "error" ||
                                    item.status === "duplicate"
                                  ? "destructive"
                                  : "secondary"
                            }
                            className="capitalize"
                          >
                            {item.status === "idle" ? "Queued" : item.status}
                          </Badge>

                          {item.status !== "success" && (
                            <Button
                              type="button"
                              variant="ghost"
                              size="icon-sm"
                              onClick={() => removeItem(item.localId)}
                              aria-label={`Remove ${item.file.name}`}
                            >
                              <X size={15} />
                            </Button>
                          )}
                        </div>
                      </div>

                      {item.status === "idle" && (
                        <div className="space-y-1">
                          <label
                            htmlFor={idx === 0 ? "lecture-title" : `title-${item.localId}`}
                            className="text-xs font-medium text-foreground"
                          >
                            Lecture Title
                          </label>
                          <Input
                            id={idx === 0 ? "lecture-title" : `title-${item.localId}`}
                            value={item.title}
                            onChange={(e) =>
                              updateItem(item.localId, { title: e.target.value })
                            }
                            placeholder="e.g. Neural Networks Basics"
                          />
                        </div>
                      )}

                      {(item.status === "uploading" ||
                        item.status === "processing") && (
                        <div className="space-y-2">
                          <Progress value={item.progress} />
                          <p className="flex items-center gap-1.5 text-xs text-muted-foreground">
                            <Loader2 size={13} className="animate-spin text-primary" />
                            {item.status === "uploading"
                              ? `Uploading (${item.progress}%)...`
                              : item.stage
                                ? `Stage: ${item.stage}${
                                    item.attempts && item.maxAttempts
                                      ? ` (attempt ${item.attempts}/${item.maxAttempts})`
                                      : ""
                                  }...`
                                : "Extracting & generating study materials..."}
                          </p>
                        </div>
                      )}

                      {item.status === "duplicate" && (
                        <div className="space-y-2 rounded-lg border border-amber-500/30 bg-amber-500/10 p-3 text-xs">
                          <p className="flex items-center gap-1.5 font-medium text-amber-800 dark:text-amber-300">
                            <CopyCheck size={14} />
                            {item.error}
                          </p>
                          <div className="flex flex-wrap gap-2">
                            {item.duplicateLectureId && (
                              <Button
                                render={
                                  <Link
                                    href={`/lectures/${item.duplicateLectureId}`}
                                  />
                                }
                                nativeButton={false}
                                size="xs"
                                variant="outline"
                              >
                                Open Existing
                              </Button>
                            )}
                            <Button
                              type="button"
                              size="xs"
                              onClick={() => void processSingleItem(item, true)}
                            >
                              Upload Anyway
                            </Button>
                          </div>
                        </div>
                      )}

                      {item.status === "error" && (
                        <div className="flex flex-wrap items-center justify-between gap-2 rounded-lg border border-destructive/30 bg-destructive/10 p-2.5 text-xs text-destructive">
                          <span>{item.error}</span>
                          <Button
                            type="button"
                            size="xs"
                            variant="outline"
                            onClick={() => void processSingleItem(item, false)}
                          >
                            <RotateCcw size={12} />
                            Retry
                          </Button>
                        </div>
                      )}

                      {item.status === "success" && item.lectureId && (
                        <div className="flex flex-wrap items-center justify-between gap-2 rounded-lg bg-emerald-500/10 p-2.5 text-xs text-emerald-700 dark:text-emerald-300">
                          <span className="flex items-center gap-1.5 font-medium">
                            <CheckCircle2 size={14} />
                            Processed &amp; ready!
                          </span>
                          <Button
                            render={<Link href={`/lectures/${item.lectureId}`} />}
                            nativeButton={false}
                            size="xs"
                          >
                            Open study session
                            <ArrowRight size={12} />
                          </Button>
                        </div>
                      )}
                    </div>
                  </div>
                </div>
              ))}
            </div>

            {hasIdleItems && (
              <Button
                type="button"
                size="lg"
                disabled={isBusy}
                onClick={() => void handleUploadAll()}
                className="h-11 w-full rounded-xl text-sm font-semibold"
              >
                {isBusy ? (
                  <Loader2 size={18} className="animate-spin" />
                ) : (
                  <Plus size={18} />
                )}
                Start Processing
              </Button>
            )}
          </CardContent>
        </Card>
      )}
    </div>
  );
}
