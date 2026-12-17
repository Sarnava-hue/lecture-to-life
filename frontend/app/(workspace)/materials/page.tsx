"use client";

import { useCallback, useEffect, useMemo, useState, type FormEvent } from "react";
import Link from "next/link";
import {
  AlertCircle,
  BookOpen,
  Download,
  Eye,
  FileAudio,
  FileImage,
  FileText,
  Film,
  Folder,
  FolderKanban,
  FolderPlus,
  Pencil,
  Plus,
  Presentation,
  RefreshCw,
  Search,
  Tag as TagIcon,
  Trash2,
  Upload,
} from "lucide-react";
import MaterialPreviewDialog from "@/components/lectures/MaterialPreviewDialog";
import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import { Card, CardContent, CardHeader, CardTitle } from "@/components/ui/card";
import {
  Dialog,
  DialogContent,
  DialogDescription,
  DialogFooter,
  DialogHeader,
  DialogTitle,
} from "@/components/ui/dialog";
import { Input } from "@/components/ui/input";
import { Skeleton } from "@/components/ui/skeleton";
import { extractApiErrorMessage, isMockModeEnabled } from "@/lib/api-client";
import LibraryViews, { folderPath, matchesLibraryQuery, useLibraryQuery } from "@/components/lectures/LibraryViews";
import {
  changeFolder,
  deleteFolder,
  organizeMaterials,
  mergeSubjects,
  renameSubject,
  createCourse,
  createFolder,
  createSubject,
  deleteLecture,
  downloadLectureFile,
  fetchCourses,
  fetchFolders,
  fetchLectures,
  fetchSubjects,
  fetchTags,
  reprocessLecture,
  updateLecture,
} from "@/lib/services/study-service";
import type {
  CourseItem,
  FolderItem,
  SubjectItem,
  TagItem,
} from "@/types/api";
import type { Lecture, LectureSourceType } from "@/types/study";

function formatBytes(bytes?: number): string {
  if (!bytes || bytes <= 0) {
    return "—";
  }
  if (bytes < 1024) {
    return `${bytes} B`;
  }
  if (bytes < 1024 * 1024) {
    return `${(bytes / 1024).toFixed(1)} KB`;
  }
  return `${(bytes / (1024 * 1024)).toFixed(2)} MB`;
}

function formatDate(value: string): string {
  const parsed = Date.parse(value);
  if (Number.isNaN(parsed)) {
    return value;
  }
  return new Date(parsed).toLocaleDateString(undefined, {
    month: "short",
    day: "numeric",
    year: "numeric",
  });
}

function renderSourceIcon(sourceType: LectureSourceType) {
  switch (sourceType) {
    case "audio":
      return <FileAudio size={20} />;
    case "video":
      return <Film size={20} />;
    case "image":
      return <FileImage size={20} />;
    case "pptx":
    case "ppt":
      return <Presentation size={20} />;
    default:
      return <FileText size={20} />;
  }
}

export default function MaterialsPage() {
  const mockMode = isMockModeEnabled();

  const [materials, setMaterials] = useState<Lecture[]>([]);
  const [subjects, setSubjects] = useState<SubjectItem[]>([]);
  const [courses, setCourses] = useState<CourseItem[]>([]);
  const [folders, setFolders] = useState<FolderItem[]>([]);
  const [tags, setTags] = useState<TagItem[]>([]);

  const [loading, setLoading] = useState(true);
  const [error, setError] = useState("");
  const [query, setQuery] = useLibraryQuery();
  const [selection, setSelection] = useState<Record<string, string>>({});
  const [destination, setDestination] = useState("");
  const [batchBusy, setBatchBusy] = useState(false);
  const [batchStatus, setBatchStatus] = useState("");
  const [showArchive, setShowArchive] = useState(false);
  const [typeFilter, setTypeFilter] = useState("all");
  const [subjectFilter, setSubjectFilter] = useState("all");
  const [courseFilter, setCourseFilter] = useState("all");
  const [folderFilter, setFolderFilter] = useState("all");
  const [tagFilter, setTagFilter] = useState("all");

  const [reprocessingId, setReprocessingId] = useState<string | null>(null);
  const [downloadingId, setDownloadingId] = useState<string | null>(null);
  const [deleteTarget, setDeleteTarget] = useState<Lecture | null>(null);
  const [previewTarget, setPreviewTarget] = useState<Lecture | null>(null);

  const [editTarget, setEditTarget] = useState<Lecture | null>(null);
  const [editTitle, setEditTitle] = useState("");
  const [editSubject, setEditSubject] = useState("");
  const [editSubjectId, setEditSubjectId] = useState("");
  const [editCourseId, setEditCourseId] = useState("");
  const [editFolderId, setEditFolderId] = useState("");
  const [editTags, setEditTags] = useState("");
  const [savingEdit, setSavingEdit] = useState(false);

  const [orgModalOpen, setOrgModalOpen] = useState(false);
  const [newSubjectName, setNewSubjectName] = useState("");
  const [subjectEdit, setSubjectEdit] = useState<SubjectItem | null>(null);
  const [mergeId, setMergeId] = useState("");
  const [subjectBusy, setSubjectBusy] = useState(false);
  const [subjectError, setSubjectError] = useState("");
  const [newCourseTitle, setNewCourseTitle] = useState("");
  const [newCourseCode, setNewCourseCode] = useState("");
  const [newCourseSubjectId, setNewCourseSubjectId] = useState("");
  const [newFolderName, setNewFolderName] = useState("");
  const [parentId, setParentId] = useState("");
  const [editingFolder, setEditingFolder] = useState("");
  const [folderError, setFolderError] = useState("");
  const [folderBusy, setFolderBusy] = useState(false);

  const loadWorkspace = useCallback(async () => {
    setLoading(true);
    setError("");
    try {
      const [docs, subList, courseList, folderList, tagList] = await Promise.all([
        fetchLectures({include_archived: true}),
        fetchSubjects(),
        fetchCourses(),
        fetchFolders(),
        fetchTags(),
      ]);
      setMaterials(docs);
      setSubjects(subList);
      setCourses(courseList);
      setFolders(folderList);
      setTags(tagList);
    } catch (err) {
      setError(extractApiErrorMessage(err).message);
    } finally {
      setLoading(false);
    }
  }, []);

  useEffect(() => {
    let cancelled = false;
    void Promise.all([
      fetchLectures({include_archived: true}),
      fetchSubjects(),
      fetchCourses(),
      fetchFolders(),
      fetchTags(),
    ])
      .then(([docs, subList, courseList, folderList, tagList]) => {
        if (cancelled) {
          return;
        }
        setMaterials(docs);
        setSubjects(subList);
        setCourses(courseList);
        setFolders(folderList);
        setTags(tagList);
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

  const hasActiveJobs = useMemo(
    () =>
      !mockMode &&
      materials.some(
        (item) => item.status === "pending" || item.status === "processing"
      ),
    [materials, mockMode]
  );

  useEffect(() => {
    if (!hasActiveJobs) {
      return;
    }
    const timer = window.setInterval(() => {
      void fetchLectures({include_archived: true})
        .then((docs) => setMaterials(docs))
        .catch(() => {
          // Keep current material list until next poll tick.
        });
    }, 2500);
    return () => window.clearInterval(timer);
  }, [hasActiveJobs]);

  const filtered = useMemo(() => {
    const normalized = query.trim().toLowerCase();
    return materials.filter((item) => {
      if (Boolean(item.isArchived) !== showArchive) return false;
      const matchesType =
        typeFilter === "all" || item.sourceType === typeFilter;
      const matchesSubject =
        subjectFilter === "all" ||
        item.subjectId === subjectFilter ||
        item.subject === subjectFilter;
      const matchesCourse =
        courseFilter === "all" || item.courseId === courseFilter;
      const matchesFolder =
        folderFilter === "all" || (item.folderId || "root") === folderFilter;
      const matchesTag =
        tagFilter === "all" || (item.tags ?? []).includes(tagFilter);
      const matchesQuery = matchesLibraryQuery(item, normalized);
      return (
        matchesType &&
        matchesSubject &&
        matchesCourse &&
        matchesFolder &&
        matchesTag &&
        matchesQuery
      );
    });
  }, [
    showArchive,
    courseFilter,
    folderFilter,
    materials,
    query,
    subjectFilter,
    tagFilter,
    typeFilter,
  ]);

  const selected = filtered.filter(item => selection[item.id]);
  async function applyBatch(action: "archive" | "restore" | "move") {
    if (batchBusy || !selected.length || selected.length > 200) return;
    if (action === "archive" && !window.confirm(`Archive ${selected.length} materials? Shared links will be revoked permanently.`)) return;
    setBatchBusy(true);
    setError("");
    setBatchStatus("");
    try {
      const versions = Object.fromEntries(selected.map(item => [item.id, selection[item.id]]));
      await organizeMaterials(versions, action, action === "move" ? Number(destination) || null : undefined);
      setSelection({});
      setBatchStatus(`Updated ${selected.length} ${selected.length === 1 ? "material" : "materials"}.`);
      await loadWorkspace();
    } catch (err) {
      setError(extractApiErrorMessage(err).message);
    } finally { setBatchBusy(false); }
  }

  function openEditDialog(item: Lecture) {
    setEditTarget(item);
    setEditTitle(item.title);
    setEditSubject(item.subject);
    setEditSubjectId(item.subjectId ?? "");
    setEditCourseId(item.courseId ?? "");
    setEditFolderId(item.folderId ?? "");
    setEditTags((item.tags ?? []).join(", "));
  }

  async function handleSaveEdit(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    if (!editTarget) {
      return;
    }
    setSavingEdit(true);
    setError("");
    try {
      const tagList = editTags
        .split(",")
        .map((t) => t.trim())
        .filter(Boolean);
      const selectedSubjectRecord = subjects.find((s) => s.id === editSubjectId);
      const updated = await updateLecture(editTarget.id, {
        title: editTitle.trim() || editTarget.title,
        subject:
          selectedSubjectRecord?.name || editSubject.trim() || "General",
        subjectId: editSubjectId ? Number(editSubjectId) : null,
        courseId: editCourseId ? Number(editCourseId) : null,
        folderId: editFolderId ? Number(editFolderId) : null,
        tags: tagList,
      });
      setMaterials((prev) =>
        prev.map((m) => (m.id === updated.id ? updated : m))
      );
      setEditTarget(null);
      if (!mockMode) {
        const [subList, courseList, folderList, refreshedTags] =
          await Promise.all([
            fetchSubjects(),
            fetchCourses(),
            fetchFolders(),
            fetchTags(),
          ]);
        setSubjects(subList);
        setCourses(courseList);
        setFolders(folderList);
        setTags(refreshedTags);
      }
    } catch (err) {
      setError(extractApiErrorMessage(err).message);
    } finally {
      setSavingEdit(false);
    }
  }

  function editSubjectLabel(subject: SubjectItem | null) {
    setSubjectEdit(subject);
    setNewSubjectName(subject?.name ?? "");
    setMergeId("");
    setSubjectError("");
  }

  async function handleSubject(e: FormEvent) {
    e.preventDefault();
    const name = newSubjectName.trim();
    const target = subjects.find(s => s.id === mergeId);
    if (!name || subjectBusy || (mergeId && !target)) return;
    if (subjectEdit && target && !window.confirm(
      `Merge “${subjectEdit.name}” into “${target.name}”? All linked lectures (including archived ones), folders and courses will move. The old subject, color and description will be removed. This cannot be undone.`
    )) return;
    setSubjectBusy(true);
    setSubjectError("");
    try {
      if (subjectEdit && target) {
        await mergeSubjects(subjectEdit, target);
        if (subjectFilter === subjectEdit.id) setSubjectFilter(target.id);
        if (newCourseSubjectId === subjectEdit.id) setNewCourseSubjectId(target.id);
      } else if (subjectEdit) {
        await renameSubject(subjectEdit, name);
      } else {
        await createSubject({name});
      }
      editSubjectLabel(null);
      await loadWorkspace();
    } catch (err) {
      setSubjectError(extractApiErrorMessage(err).message);
    } finally { setSubjectBusy(false); }
  }

  async function handleCreateCourse(e: FormEvent) {
    e.preventDefault();
    if (!newCourseTitle.trim()) {
      return;
    }
    try {
      const created = await createCourse({
        title: newCourseTitle.trim(),
        code: newCourseCode.trim(),
        subjectId: newCourseSubjectId ? Number(newCourseSubjectId) : null,
      });
      setCourses((prev) => [...prev, created]);
      setNewCourseTitle("");
      setNewCourseCode("");
    } catch (err) {
      setError(extractApiErrorMessage(err).message);
    }
  }

  function editFolder(folder?: FolderItem) {
    setFolderError("");
    setEditingFolder(folder?.id ?? "");
    setNewFolderName(folder?.name ?? "");
    setParentId(folder?.parentId ?? "");
  }

  async function handleCreateFolder(e: FormEvent) {
    e.preventDefault();
    if (!newFolderName.trim() || folderBusy) return;
    setFolderBusy(true);
    try {
      const name = newFolderName.trim();
      if (editingFolder) await changeFolder(editingFolder, name, Number(parentId) || null);
      else await createFolder({ name, parentId: Number(parentId) || null });
      editFolder();
      await loadWorkspace();
    } catch (err) {
      setFolderError(extractApiErrorMessage(err).message);
    } finally { setFolderBusy(false); }
  }

  async function handleDownload(item: Lecture) {
    setDownloadingId(item.id);
    setError("");
    try {
      await downloadLectureFile(item.id, item.filename || item.title);
    } catch (err) {
      setError(extractApiErrorMessage(err).message);
    } finally {
      setDownloadingId(null);
    }
  }

  async function handleReprocess(item: Lecture) {
    setReprocessingId(item.id);
    setError("");
    try {
      await reprocessLecture(item.id, undefined, undefined, item.status === "ready");
      await loadWorkspace();
    } catch (err) {
      setError(extractApiErrorMessage(err).message);
    } finally {
      setReprocessingId(null);
    }
  }

  async function confirmDelete() {
    if (!deleteTarget) {
      return;
    }
    const targetId = deleteTarget.id;
    const prev = materials;
    setMaterials((list) => list.filter((item) => item.id !== targetId));
    setDeleteTarget(null);
    try {
      await deleteLecture(targetId);
    } catch (err) {
      setMaterials(prev);
      setError(extractApiErrorMessage(err).message);
    }
  }

  return (
    <div className="space-y-6">
      <div className="flex flex-col gap-4 sm:flex-row sm:items-center sm:justify-between">
        <div>
          <h1 className="text-3xl font-bold text-foreground">Library</h1>
          <p className="mt-1.5 text-muted-foreground">
            Organize files by subject, course, folder or tag.
          </p>
        </div>

        <div className="flex flex-wrap gap-2">
          <Button variant="outline" onClick={() => setShowArchive(prev => !prev)}>{showArchive ? "Back to active files" : "View archive"}</Button>
          {!mockMode && (
            <Button
              type="button"
              variant="outline"
              onClick={() => setOrgModalOpen(true)}
              className="h-10 rounded-xl px-4 text-sm"
            >
              <FolderPlus size={16} />
              Subjects, Courses &amp; Folders
            </Button>
          )}
          <Button
            render={<Link href="/lectures/upload" />}
            nativeButton={false}
            className="h-10 rounded-xl px-4 text-sm font-semibold"
          >
            <Upload size={16} />
            Upload Materials
          </Button>
        </div>
      </div>

      <LibraryViews organize query={query} />
      <div className="space-y-3 rounded-2xl border border-border bg-card p-4 shadow-xs">
        <div className="flex flex-col gap-3 lg:flex-row lg:items-center lg:justify-between">
          <div className="relative w-full lg:max-w-sm">
            <Search
              size={16}
              className="pointer-events-none absolute left-3 top-1/2 -translate-y-1/2 text-muted-foreground"
            />
            <Input
              type="search"
              value={query}
              onChange={(event) => setQuery(event.target.value)}
              placeholder="Search title, filename, subject, or tag..."
              className="h-9 pl-9"
            />
          </div>

          <div className="flex flex-wrap gap-1.5">
            {[
              "all",
              "pdf",
              "docx",
              "pptx",
              "ppt",
              "image",
              "audio",
              "video",
              "txt",
            ].map((kind) => (
              <Button
                key={kind}
                type="button"
                size="xs"
                variant={typeFilter === kind ? "default" : "outline"}
                onClick={() => setTypeFilter(kind)}
                className="rounded-full uppercase"
              >
                {kind === "all" ? "All" : kind}
              </Button>
            ))}
          </div>
        </div>

        {(subjects.length > 0 ||
          courses.length > 0 ||
          folders.length > 0 ||
          tags.length > 0) && (
          <div className="grid gap-2.5 border-t border-border pt-3 sm:grid-cols-2 lg:grid-cols-4">
            <select
              aria-label="Filter by subject"
              value={subjectFilter}
              onChange={(e) => setSubjectFilter(e.target.value)}
              className="h-8 rounded-lg border border-border bg-background px-2.5 text-xs"
            >
              <option value="all">All Subjects</option>
              {subjects.map((s) => (
                <option key={s.id} value={s.id}>
                  {s.name} ({s.lectureCount})
                </option>
              ))}
            </select>

            <select
              aria-label="Filter by course"
              value={courseFilter}
              onChange={(e) => setCourseFilter(e.target.value)}
              className="h-8 rounded-lg border border-border bg-background px-2.5 text-xs"
            >
              <option value="all">All Courses</option>
              {courses.map((c) => (
                <option key={c.id} value={c.id}>
                  {c.code ? `${c.code} · ${c.title}` : c.title} ({c.lectureCount})
                </option>
              ))}
            </select>

            <select
              aria-label="Filter by folder"
              value={folderFilter}
              onChange={(e) => setFolderFilter(e.target.value)}
              className="h-8 rounded-lg border border-border bg-background px-2.5 text-xs"
            >
              <option value="all">All Folders</option>
              <option value="root">Root library</option>
              {folders.map((f) => (
                <option key={f.id} value={f.id}>
                  {folderPath(folders, f.id)} ({f.lectureCount})
                </option>
              ))}
            </select>

            <select
              aria-label="Filter by tag"
              value={tagFilter}
              onChange={(e) => setTagFilter(e.target.value)}
              className="h-8 rounded-lg border border-border bg-background px-2.5 text-xs"
            >
              <option value="all">All Tags</option>
              {tags.map((t) => (
                <option key={t.id} value={t.name}>
                  #{t.name} ({t.lectureCount})
                </option>
              ))}
            </select>
          </div>
        )}
      </div>

      <span className="text-sm" role="status">{batchStatus}</span>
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
        <div className="space-y-3">
          {[1, 2, 3].map((slot) => (
            <Skeleton key={slot} className="h-24 w-full rounded-2xl" />
          ))}
        </div>
      ) : filtered.length === 0 ? (
        <Card className="rounded-2xl py-12 text-center shadow-sm">
          <CardContent className="space-y-3 px-6">
            <div className="mx-auto flex h-12 w-12 items-center justify-center rounded-xl bg-primary/10 text-primary">
              <FolderKanban size={22} />
            </div>
            <h2 className="text-lg font-semibold text-foreground">
              No study materials found
            </h2>
            <p className="mx-auto max-w-md text-sm text-muted-foreground">
              Upload PDFs, slides, images, documents, or audio/video recordings to organize and preview them here.
            </p>
            <Button
              render={<Link href="/lectures/upload" />}
              nativeButton={false}
              size="sm"
            >
              <Upload size={15} />
              Upload Material
            </Button>
          </CardContent>
        </Card>
      ) : (
        <div className="space-y-3">
          {!mockMode && <fieldset disabled={batchBusy} className="flex flex-wrap items-center gap-2 text-sm">
            <Button variant="outline" size="sm" onClick={() => setSelection(selected.length ? {} :
              Object.fromEntries(filtered.slice(0,200).map(item => [item.id, item.updatedAt ?? ""])))}>
              {selected.length ? "Clear selection" : filtered.length > 200 ? "Select first 200" : "Select all"}
            </Button>
            {!!selected.length && <>
              <span>{selected.length} visible selected</span>
              <select aria-label="Destination folder" value={destination}
                className="h-9 max-w-full rounded-lg border bg-background px-2"
                onChange={event => setDestination(event.target.value)}>
                <option value="">Choose folder</option>
                <option value="root">Root library</option>
                {folders.map(folder => <option value={folder.id} key={folder.id}>{folderPath(folders, folder.id)}</option>)}
              </select>
              <Button size="sm" disabled={!destination} onClick={() => void applyBatch("move")}>Move selected</Button>
              <Button variant="outline" size="sm" onClick={() => void applyBatch(showArchive ? "restore" : "archive")}>
                {showArchive ? "Restore selected" : "Archive selected"}
              </Button>
            </>}
          </fieldset>}
          {filtered.map((item) => (
            <Card key={item.id} className="rounded-2xl py-4 shadow-xs">
              <CardContent className="flex flex-col justify-between gap-4 px-5 lg:flex-row lg:items-center">
                <div className="flex min-w-0 items-start gap-3.5">
                  {!mockMode && <input type="checkbox" aria-label={`Select ${item.title}`} className="mt-3 size-4 shrink-0"
                    disabled={batchBusy || !item.updatedAt || (!selection[item.id] && selected.length >= 200)}
                    checked={Boolean(selection[item.id])} onChange={event => {
                      const next = {...selection};
                      if (event.target.checked && item.updatedAt) next[item.id] = item.updatedAt;
                      else delete next[item.id];
                      setSelection(next);
                    }} />}
                  <div className="flex h-11 w-11 shrink-0 items-center justify-center rounded-xl bg-primary/10 text-primary">
                    {renderSourceIcon(item.sourceType)}
                  </div>

                  <div className="min-w-0 space-y-1.5">
                    <div className="flex flex-wrap items-center gap-2">
                      <Link
                        href={`/lectures/${item.id}`}
                        className="truncate font-semibold text-foreground hover:text-primary hover:underline"
                      >
                        {item.title}
                      </Link>
                      <Badge variant="outline" className="uppercase">
                        {item.sourceType}
                      </Badge>
                      <Badge
                        variant={
                          item.status === "failed"
                            ? "destructive"
                            : item.status === "pending" ||
                                item.status === "processing"
                              ? "secondary"
                              : "default"
                        }
                        className="capitalize"
                      >
                        {item.status === "pending" ? "Queued" : item.status}
                        {(item.status === "pending" ||
                          item.status === "processing") &&
                        item.processingStage
                          ? ` · ${item.processingStage}`
                          : ""}
                      </Badge>
                      {item.latestJob && item.latestJob.attempts > 0 && (
                        <span className="text-[11px] text-muted-foreground">
                          Attempt {item.latestJob.attempts}/
                          {item.latestJob.maxAttempts}
                        </span>
                      )}
                    </div>

                    <div className="flex flex-wrap items-center gap-2 text-xs text-muted-foreground">
                      <Badge variant="secondary">{item.subject}</Badge>
                      {item.courseTitle && (
                        <span className="inline-flex items-center gap-1 rounded-md bg-muted px-2 py-0.5 font-medium text-foreground">
                          <BookOpen size={11} />
                          {item.courseTitle}
                        </span>
                      )}
                      {item.folderName && (
                        <span className="inline-flex items-center gap-1 rounded-md bg-muted px-2 py-0.5">
                          <Folder size={11} />
                          {folderPath(folders, item.folderId ?? "") || item.folderName}
                        </span>
                      )}
                      {(item.tags ?? []).map((tagName) => (
                        <span
                          key={`${item.id}-${tagName}`}
                          className="inline-flex items-center gap-1 rounded-full border border-border px-2 py-0.5 text-[11px]"
                        >
                          <TagIcon size={10} />
                          {tagName}
                        </span>
                      ))}
                    </div>

                    <p className="truncate text-xs text-muted-foreground">
                      {item.filename ? `${item.filename} · ` : ""}
                      {`${formatBytes(item.fileSize)} · ${item.duration} · ${formatDate(item.uploadedAt)}`}
                    </p>

                    {item.errorMessage && (
                      <p className="text-xs text-destructive">
                        {item.errorMessage}
                      </p>
                    )}
                  </div>
                </div>

                <div className="flex flex-wrap items-center gap-2 shrink-0">
                  <Button
                    type="button"
                    variant="outline"
                    size="sm"
                    onClick={() => setPreviewTarget(item)}
                  >
                    <Eye size={14} />
                    Preview
                  </Button>

                  <Button
                    type="button"
                    variant="outline"
                    size="sm"
                    onClick={() => openEditDialog(item)}
                  >
                    <Pencil size={14} />
                    Organize
                  </Button>
                  <Button size="sm" variant="outline" onClick={async () => {
                    try {
                      const saved = await updateLecture(item.id, {isArchived: !item.isArchived});
                      setMaterials(list => list.map(old => old.id === item.id ? saved : old));
                    } catch (err) {setError(extractApiErrorMessage(err).message);}
                  }}>
                    {item.isArchived ? "Restore" : "Archive"}
                  </Button>

                  <Button
                    type="button"
                    variant="outline"
                    size="sm"
                    disabled={downloadingId === item.id}
                    onClick={() => void handleDownload(item)}
                  >
                    <Download size={14} />
                    {downloadingId === item.id ? "Downloading..." : "Download"}
                  </Button>

                  {item.latestJob?.details?.awaitingReview ? (
                    <Button size="sm" variant="outline" render={<Link href={`/lectures/${item.id}`} />}>
                      Review draft
                    </Button>
                  ) : <Button
                    type="button"
                    variant="outline"
                    size="sm"
                    disabled={
                      reprocessingId === item.id ||
                      item.status === "pending" ||
                      item.status === "processing"
                    }
                    onClick={() => void handleReprocess(item)}
                  >
                    <RefreshCw
                      size={14}
                      className={
                        reprocessingId === item.id ||
                        item.status === "processing"
                          ? "animate-spin"
                          : ""
                      }
                    />
                    {item.status === "failed" ? "Retry" : "Reprocess"}
                  </Button>}

                  <Button
                    type="button"
                    variant="ghost"
                    size="sm"
                    onClick={() => setDeleteTarget(item)}
                    className="text-muted-foreground hover:text-destructive"
                  >
                    <Trash2 size={14} />
                    Delete
                  </Button>
                </div>
              </CardContent>
            </Card>
          ))}
        </div>
      )}

      <MaterialPreviewDialog
        lecture={previewTarget}
        onClose={() => setPreviewTarget(null)}
      />

      <Dialog
        open={Boolean(editTarget)}
        onOpenChange={(open) => {
          if (!open) {
            setEditTarget(null);
          }
        }}
      >
        <DialogContent className="sm:max-w-lg">
          <DialogHeader>
            <DialogTitle>Organize material</DialogTitle>
            <DialogDescription>
              Update title, subject, course, folder, and tags for this material.
            </DialogDescription>
          </DialogHeader>

          <form onSubmit={handleSaveEdit} className="space-y-4">
            <div className="space-y-1.5">
              <label htmlFor="edit-title" className="text-xs font-medium">
                Title
              </label>
              <Input
                id="edit-title"
                value={editTitle}
                onChange={(e) => setEditTitle(e.target.value)}
                required
              />
            </div>

            <div className="grid gap-3 sm:grid-cols-2">
              <div className="space-y-1.5">
                <label htmlFor="edit-subject" className="text-xs font-medium">
                  Subject Name
                </label>
                <Input
                  id="edit-subject"
                  value={editSubject}
                  onChange={(e) => setEditSubject(e.target.value)}
                />
              </div>

              <div className="space-y-1.5">
                <label htmlFor="edit-subject-id" className="text-xs font-medium">
                  Subject Record
                </label>
                <select
                  id="edit-subject-id"
                  value={editSubjectId}
                  onChange={(e) => {
                    const nextId = e.target.value;
                    setEditSubjectId(nextId);
                    const oldCourse = courses.find(c => c.id === editCourseId);
                    const oldFolder = folders.find(f => f.id === editFolderId);
                    if (oldCourse?.subjectId && oldCourse.subjectId !== nextId) setEditCourseId("");
                    if (oldFolder?.subjectId && oldFolder.subjectId !== nextId) setEditFolderId("");
                    const matched = subjects.find((s) => s.id === nextId);
                    if (matched) {
                      setEditSubject(matched.name);
                    }
                  }}
                  className="h-9 w-full rounded-lg border border-border bg-background px-2.5 text-sm"
                >
                  <option value="">None</option>
                  {subjects.map((s) => (
                    <option key={s.id} value={s.id}>
                      {s.name}
                    </option>
                  ))}
                </select>
              </div>
            </div>

            <div className="grid gap-3 sm:grid-cols-2">
              <div className="space-y-1.5">
                <label htmlFor="edit-course-id" className="text-xs font-medium">
                  Course
                </label>
                <select
                  id="edit-course-id"
                  value={editCourseId}
                  onChange={(e) => setEditCourseId(e.target.value)}
                  className="h-9 w-full rounded-lg border border-border bg-background px-2.5 text-sm"
                >
                  <option value="">No course</option>
                  {courses.filter(c => !editSubjectId || !c.subjectId || c.subjectId === editSubjectId).map((c) => (
                    <option key={c.id} value={c.id}>
                      {c.code ? `${c.code} · ${c.title}` : c.title}
                    </option>
                  ))}
                </select>
              </div>

              <div className="space-y-1.5">
                <label htmlFor="edit-folder-id" className="text-xs font-medium">
                  Folder
                </label>
                <select
                  id="edit-folder-id"
                  value={editFolderId}
                  onChange={(e) => setEditFolderId(e.target.value)}
                  className="h-9 w-full rounded-lg border border-border bg-background px-2.5 text-sm"
                >
                  <option value="">Root library</option>
                  {folders.filter(f => !editSubjectId || !f.subjectId || f.subjectId === editSubjectId).map((f) => (
                    <option key={f.id} value={f.id}>
                      {folderPath(folders, f.id)}
                    </option>
                  ))}
                </select>
              </div>
            </div>

            <div className="space-y-1.5">
              <label htmlFor="edit-tags" className="text-xs font-medium">
                Tags (comma-separated)
              </label>
              <Input
                id="edit-tags"
                value={editTags}
                onChange={(e) => setEditTags(e.target.value)}
                placeholder="exam, chapter-2, formula"
              />
            </div>

            <DialogFooter>
              <Button
                type="button"
                variant="outline"
                onClick={() => setEditTarget(null)}
              >
                Cancel
              </Button>
              <Button type="submit" disabled={savingEdit}>
                {savingEdit ? "Saving..." : "Save Organization"}
              </Button>
            </DialogFooter>
          </form>
        </DialogContent>
      </Dialog>

      <Dialog open={orgModalOpen} onOpenChange={setOrgModalOpen}>
        <DialogContent className="max-h-[90dvh] overflow-y-auto sm:max-w-3xl">
          <DialogHeader>
            <DialogTitle>Subjects, Courses &amp; Folders</DialogTitle>
            <DialogDescription>
              Select a subject to rename or merge it, or a folder to rename or move it.
            </DialogDescription>
          </DialogHeader>

          <div className="grid gap-4 md:grid-cols-3">
            <Card className="py-4">
              <CardHeader className="px-4">
                <CardTitle className="text-sm">Subjects</CardTitle>
              </CardHeader>
              <CardContent className="space-y-3 px-4">
                <form onSubmit={handleSubject} className="space-y-2">
                  <Input
                    value={newSubjectName}
                    aria-label="Subject name" maxLength={150} disabled={subjectBusy || Boolean(mergeId)}
                    onChange={(e) => setNewSubjectName(e.target.value)}
                    placeholder="New subject"
                    className="h-8 text-xs"
                  />
                  {subjectEdit && subjects.length > 1 && (
                    <select value={mergeId} aria-label="Merge subject into" disabled={subjectBusy}
                      onChange={event => { setMergeId(event.target.value); if (event.target.value) setNewSubjectName(subjectEdit.name); }}
                      className="h-9 w-full rounded-lg border bg-background px-2">
                      <option value="">Rename only</option>
                      {subjects.filter(s => s.id !== subjectEdit.id).map(s =>
                        <option key={s.id} value={s.id}>Merge into {s.name}</option>)}
                    </select>
                  )}
                  <Button type="submit" size="sm" disabled={subjectBusy || !newSubjectName.trim()}>
                    {subjectEdit ? mergeId ? "Merge subjects" : "Rename subject" : "Add subject"}
                  </Button>
                  {subjectEdit && <Button type="button" size="sm" variant="ghost" disabled={subjectBusy}
                    onClick={() => editSubjectLabel(null)}>Cancel</Button>}
                  {subjectError && <p role="alert" className="text-sm">{subjectError}</p>}
                </form>
                <div className="max-h-40 space-y-1 overflow-y-auto text-xs">
                  {subjects.map((s) => (
                    <div
                      key={s.id}
                      className="flex items-center justify-between rounded bg-muted/40 px-2 py-1"
                    >
                      <button type="button" className="min-h-8 text-left wrap-anywhere hover:underline" disabled={subjectBusy}
                        onClick={() => editSubjectLabel(s)}>{s.name}</button>
                      <Badge variant="secondary">{s.lectureCount}</Badge>
                    </div>
                  ))}
                </div>
              </CardContent>
            </Card>

            <Card className="py-4">
              <CardHeader className="px-4">
                <CardTitle className="text-sm">Courses</CardTitle>
              </CardHeader>
              <CardContent className="space-y-3 px-4">
                <form onSubmit={handleCreateCourse} className="space-y-1.5">
                  <Input
                    value={newCourseCode}
                    onChange={(e) => setNewCourseCode(e.target.value)}
                    placeholder="Code (CS-301)"
                    className="h-8 text-xs"
                  />
                  <Input
                    value={newCourseTitle}
                    onChange={(e) => setNewCourseTitle(e.target.value)}
                    placeholder="Course title"
                    className="h-8 text-xs"
                  />
                  {subjects.length > 0 && (
                    <select
                      value={newCourseSubjectId}
                      onChange={(e) => setNewCourseSubjectId(e.target.value)}
                      className="h-8 w-full rounded border border-border bg-background px-2 text-xs"
                    >
                      <option value="">Any subject</option>
                      {subjects.map((s) => (
                        <option key={s.id} value={s.id}>
                          {s.name}
                        </option>
                      ))}
                    </select>
                  )}
                  <Button type="submit" size="xs" className="w-full">
                    <Plus size={13} />
                    Add Course
                  </Button>
                </form>
                <div className="max-h-32 space-y-1 overflow-y-auto text-xs">
                  {courses.map((c) => (
                    <div
                      key={c.id}
                      className="flex items-center justify-between rounded bg-muted/40 px-2 py-1"
                    >
                      <span className="truncate">
                        {c.code ? `${c.code} · ${c.title}` : c.title}
                      </span>
                      <Badge variant="secondary">{c.lectureCount}</Badge>
                    </div>
                  ))}
                </div>
              </CardContent>
            </Card>

            <Card className="py-4">
              <CardHeader className="px-4">
                <CardTitle className="text-sm">Folders</CardTitle>
              </CardHeader>
              <CardContent className="space-y-3 px-4">
                <form onSubmit={handleCreateFolder} className="space-y-2">
                  <Input
                    value={newFolderName}
                    aria-label="Folder name" maxLength={120}
                    onChange={(e) => setNewFolderName(e.target.value)}
                    placeholder="New folder"
                    className="h-8 text-xs"
                  />
                  <select aria-label="Parent folder" value={parentId} onChange={event => setParentId(event.target.value)}
                    className="h-9 w-full rounded-lg border bg-background px-2">
                    <option value="">Root library</option>
                    {folders.filter(f => f.id !== editingFolder).map(f =>
                      <option key={f.id} value={f.id}>{folderPath(folders, f.id)}</option>)}
                  </select>
                  <Button type="submit" disabled={folderBusy || !newFolderName.trim()} size="sm">
                    {editingFolder ? "Save folder" : "Add folder"}
                  </Button>
                  {editingFolder && <Button type="button" variant="ghost" size="sm" onClick={() => editFolder()}>Cancel</Button>}
                  {editingFolder && <Button type="button" variant="outline" size="sm" disabled={folderBusy}
                    onClick={async () => {
                      if (!window.confirm("Delete this empty folder?")) return;
                      setFolderBusy(true);
                      try {
                        await deleteFolder(editingFolder);
                        if (folderFilter === editingFolder) setFolderFilter("all");
                        if (destination === editingFolder) setDestination("");
                        editFolder();
                        await loadWorkspace();
                      } catch (err) { setFolderError(extractApiErrorMessage(err).message); }
                      finally { setFolderBusy(false); }
                    }}>Delete empty folder</Button>}
                  {folderError && <p role="alert" className="text-sm">{folderError}</p>}
                </form>
                <div className="max-h-40 space-y-1 overflow-y-auto text-xs">
                  {folders.map((f) => (
                    <div
                      key={f.id}
                      className="flex items-center justify-between rounded bg-muted/40 px-2 py-1"
                    >
                      <button type="button" className="min-h-8 text-left wrap-anywhere hover:underline" disabled={folderBusy}
                        onClick={() => editFolder(f)}>{folderPath(folders, f.id)}</button>
                      <Badge variant="secondary">{f.lectureCount}</Badge>
                    </div>
                  ))}
                </div>
              </CardContent>
            </Card>
          </div>
        </DialogContent>
      </Dialog>

      <Dialog
        open={Boolean(deleteTarget)}
        onOpenChange={(open) => {
          if (!open) {
            setDeleteTarget(null);
          }
        }}
      >
        <DialogContent>
          <DialogHeader>
            <DialogTitle>Delete material?</DialogTitle>
            <DialogDescription>
              This permanently removes &ldquo;{deleteTarget?.title}&rdquo; and its generated study resources.
            </DialogDescription>
          </DialogHeader>
          <DialogFooter>
            <Button
              type="button"
              variant="outline"
              onClick={() => setDeleteTarget(null)}
            >
              Cancel
            </Button>
            <Button
              type="button"
              variant="destructive"
              onClick={() => void confirmDelete()}
            >
              Delete
            </Button>
          </DialogFooter>
        </DialogContent>
      </Dialog>
    </div>
  );
}
