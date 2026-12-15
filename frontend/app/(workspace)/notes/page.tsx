"use client";

import StudyText from "@/components/lectures/StudyText";

import { useEffect, useMemo, useRef, useState } from "react";
import Link from "next/link";
import {
  AlertCircle,
  ArrowRight,
  Bookmark,
  Check,
  Copy,
  Download,
  Edit3,
  Highlighter,
  Loader2,
  NotebookPen,
  Plus,
  Save,
  Search,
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
import { Skeleton } from "@/components/ui/skeleton";
import { Textarea } from "@/components/ui/textarea";
import { apiClient, extractApiErrorMessage, isMockModeEnabled, workspaceKey } from "@/lib/api-client";
import {
  deleteStudyNote,
  downloadStudyNoteExport,
  fetchLectures,
  fetchStudyNotes,
  generateStudyNote,
  updateStudyNote,
} from "@/lib/services/study-service";
import type {
  ExplanationLevel,
  Lecture,
  StudyNote,
  StudyNoteAnnotation,
  StudyNoteHighlight,
  SummaryMode,
} from "@/types/study";

const SUMMARY_MODES: { value: SummaryMode; label: string }[] = [
  { value: "quick", label: "Quick" },
  { value: "detailed", label: "Detailed" },
  { value: "topic", label: "Topic-wise" },
  { value: "chapter", label: "Chapter-wise" },
  { value: "exam", label: "Exam-oriented" },
  { value: "revision", label: "Revision" },
];

const EXPLANATION_LEVELS: ExplanationLevel[] = [
  "Beginner",
  "Intermediate",
  "Advanced",
  "University",
];

export default function NotesPage() {
  const [notes, setNotes] = useState<StudyNote[]>([]);
  const [lectures, setLectures] = useState<Lecture[]>([]);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState("");
  const [selectedId, setSelectedId] = useState<string>("");
  const [query, setQuery] = useState("");
  const [copiedId, setCopiedId] = useState<string | null>(null);

  const [genLectureId, setGenLectureId] = useState("");
  const [genMode, setGenMode] = useState<SummaryMode>("detailed");
  const [genLevel, setGenLevel] = useState<ExplanationLevel>("Intermediate");
  const [generating, setGenerating] = useState(false);

  const [editingId, setEditingId] = useState<string | null>(null);
  const editing = editingId !== null;
  useEffect(() => {
    if (!editing) return;
    function warn(event: BeforeUnloadEvent) { event.preventDefault(); }
    window.addEventListener("beforeunload", warn);
    return () => window.removeEventListener("beforeunload", warn);
  }, [editing]);
  const [draftSections, setDraftSections] = useState<StudyNote["sections"]>([]);
  const [draftFormulas, setDraftFormulas] = useState<StudyNote["formulas"]>([]);
  const [draftDefinitions, setDraftDefinitions] = useState<StudyNote["definitions"]>([]);
  const [draftTitle, setDraftTitle] = useState("");
  const [draftSummary, setDraftSummary] = useState("");
  const [draftCustomMarkdown, setDraftCustomMarkdown] = useState("");
  const [savingEdits, setSavingEdits] = useState(false);

  const [highlightText, setHighlightText] = useState("");
  const [highlightNote, setHighlightNote] = useState("");
  const [annotationText, setAnnotationText] = useState("");
  const [exportingFmt, setExportingFmt] = useState<"pdf" | "docx" | null>(null);
  const nextLocalIdRef = useRef(1);

  useEffect(() => {
    let cancelled = false;
    const urlLectureId =
      typeof window !== "undefined"
        ? new URLSearchParams(window.location.search).get("lectureId") ?? ""
        : "";

    void Promise.all([fetchStudyNotes(), fetchLectures()])
      .then(([loadedNotes, loadedLectures]) => {
        if (cancelled) {
          return;
        }
        const readyLectures = loadedLectures.filter((l) => l.status === "ready");
        setNotes(loadedNotes);
        setLectures(readyLectures);
        const preferredNote = loadedNotes.find(n => n.id === new URLSearchParams(location.search).get("noteId")) ?? (urlLectureId
          ? loadedNotes.find((n) => n.lectureId === urlLectureId) ?? loadedNotes[0]
          : loadedNotes[0]);
        setSelectedId(preferredNote?.id || "");
        setGenLectureId(urlLectureId || readyLectures[0]?.id || "");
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

  const filteredNotes = useMemo(() => {
    const normalized = query.trim().toLowerCase();
    if (!normalized) {
      return notes;
    }
    return notes.filter(
      (n) =>
        n.title.toLowerCase().includes(normalized) ||
        n.lectureTitle.toLowerCase().includes(normalized) ||
        n.subject.toLowerCase().includes(normalized) ||
        n.summaryText.toLowerCase().includes(normalized) ||
        n.customMarkdown.toLowerCase().includes(normalized) ||
        n.sections.some(
          (s) =>
            s.heading.toLowerCase().includes(normalized) ||
            s.explanation.toLowerCase().includes(normalized)
        ) ||
        n.definitions.some(
          (d) =>
            d.term.toLowerCase().includes(normalized) ||
            d.definition.toLowerCase().includes(normalized)
        )
    );
  }, [notes, query]);

  const activeNote = useMemo(
    () =>
      editingId ? notes.find(n => n.id === editingId) ?? null :
      filteredNotes.find((n) => n.id === selectedId) ??
      filteredNotes[0] ??
      null,
    [editingId, notes, filteredNotes, selectedId]
  );

  const [previousEdit, setPreviousEdit] = useState<StudyNote | null>(null);
  const [saveNotice, setSaveNotice] = useState("");

  async function undoLastEdit() {
    if (!activeNote || activeNote.id !== previousEdit?.id || savingEdits || editing) return;
    setSavingEdits(true);
    setError("");
    try {
      const restored = await updateStudyNote(activeNote.id, {
        expectedUpdate: activeNote.updatedAt,
        sections: previousEdit.sections,
        definitions: previousEdit.definitions,
        formulas: previousEdit.formulas,
        title: previousEdit.title,
        summaryText: previousEdit.summaryText,
        customMarkdown: previousEdit.customMarkdown,
      });
      setNotes(list => list.map(item => item.id === restored.id ? restored : item));
      setPreviousEdit(null);
      setSaveNotice("Previous note text restored.");
    } catch (err) {
      setError(extractApiErrorMessage(err).message);
    } finally {
      setSavingEdits(false);
    }
  }

  const [trash, setTrash] = useState<{id:string; title:string}[]>([]);
  const [includePersonal, setIncludePersonal] = useState(false);
  const [preview, setPreview] = useState<{id:string; version:string; personal:boolean; text:string}>();
  const [draftProblem, setDraftProblem] = useState(false);
  useEffect(() => {
    if (!editingId || !activeNote) return;
    try {
      sessionStorage.setItem(workspaceKey("draft-" + editingId), JSON.stringify({
        version: activeNote.updatedAt, draftTitle, draftSummary, draftCustomMarkdown,
        draftSections, draftFormulas, draftDefinitions,
      }));
    } catch { queueMicrotask(() => setDraftProblem(true)); }
  }, [editingId, activeNote, draftTitle, draftSummary, draftCustomMarkdown, draftSections, draftFormulas, draftDefinitions]);

  function finishEdit() {
    try { sessionStorage.removeItem(workspaceKey("draft-" + editingId)); } catch { /* Storage disabled */ }
    setEditingId(null);
  }

  async function readTrash() {
    try { setTrash((await apiClient.get("/api/v1/notes/trash/list")).data); }
    catch (err) { setError(extractApiErrorMessage(err).message); }
  }

  async function restoreNote(id: string) {
    try {
      const {data} = await apiClient.post<StudyNote>("/api/v1/notes/" + id + "/restore");
      setNotes(items => [data, ...items.filter(n => n.id !== id)]);
      setTrash(items => items.filter(n => n.id !== id));
      setQuery("");
      setSelectedId(id);
      setError("");
    } catch (err) { setError(extractApiErrorMessage(err).message); }
  }

  async function exportedText(note: StudyNote) {
    const {data} = await apiClient.get<{text:string}>(`/api/v1/notes/${note.id}/markdown`, {
      params: {include_personal: includePersonal},
    });
    return data.text;
  }

  function startEditing(note: StudyNote) {
    setDraftProblem(false);
    try {
      const draft = JSON.parse(sessionStorage.getItem(workspaceKey("draft-" + note.id)) || "null");
      if (draft && window.confirm(draft.version === note.updatedAt
        ? "Restore your unsaved draft from this tab?"
        : "The saved note changed after this draft. Open the older draft for review? Saving will replace the latest text.")) {
        setDraftSections(draft.draftSections);
        setDraftFormulas(draft.draftFormulas);
        setDraftDefinitions(draft.draftDefinitions);
        setDraftTitle(draft.draftTitle);
        setDraftSummary(draft.draftSummary);
        setDraftCustomMarkdown(draft.draftCustomMarkdown);
        setEditingId(note.id);
        return;
      }
    } catch { setDraftProblem(true); }
    setSaveNotice("");
    setDraftSections(note.sections);
    setDraftFormulas(note.formulas);
    setDraftDefinitions(note.definitions);
    setDraftTitle(note.title);
    setDraftSummary(note.summaryText);
    setDraftCustomMarkdown(note.customMarkdown || "");
    setEditingId(note.id);
  }

  async function handleGenerateNote() {
    if (!genLectureId || generating) {
      return;
    }
    if (editing) { setError("Save or cancel your edits before generating another note."); return; }
    setGenerating(true);
    setError("");
    try {
      const created = await generateStudyNote({
        lectureId: genLectureId,
        summaryMode: genMode,
        explanationLevel: genLevel,
      });
      setNotes((prev) => [created, ...prev]);
      setSelectedId(created.id);
      setEditingId(null);
    } catch (err) {
      setError(extractApiErrorMessage(err).message);
    } finally {
      setGenerating(false);
    }
  }

  async function handleSaveEdits() {
    if (!activeNote || activeNote.id !== editingId || savingEdits) {
      return;
    }
    setSavingEdits(true);
    setError("");
    try {
      const updated = await updateStudyNote(editingId, {
        expectedUpdate: activeNote.updatedAt,
        sections: draftSections, definitions: draftDefinitions, formulas: draftFormulas,
        title: draftTitle.trim() || activeNote.title,
        summaryText: draftSummary,
        customMarkdown: draftCustomMarkdown,
      });
      setPreviousEdit(activeNote);
      setSaveNotice("Changes saved.");
      setNotes((prev) =>
        prev.map((item) => (item.id === updated.id ? updated : item))
      );
      finishEdit();
    } catch (err) {
      setError(extractApiErrorMessage(err).message);
    } finally {
      setSavingEdits(false);
    }
  }

  async function handleAddHighlight(prefillText?: string, sectionLabel = "") {
    if (!activeNote) {
      return;
    }
    const text = (prefillText ?? highlightText).trim();
    if (!text) {
      return;
    }
    nextLocalIdRef.current += 1;
    const nextItem: StudyNoteHighlight = {
      id: `hl-${nextLocalIdRef.current}`,
      text,
      color: "amber",
      section: sectionLabel,
      note: highlightNote.trim(),
    };
    const nextHighlights = [...activeNote.highlights, nextItem];
    try {
      const updated = await updateStudyNote(activeNote.id, {
        expectedUpdate: activeNote.updatedAt,
        highlights: nextHighlights,
      });
      setNotes((prev) =>
        prev.map((item) => (item.id === updated.id ? updated : item))
      );
      if (!prefillText) {
        setHighlightText("");
        setHighlightNote("");
      }
    } catch (err) {
      setError(extractApiErrorMessage(err).message);
    }
  }

  async function handleRemoveHighlight(hlId: string) {
    if (!activeNote) {
      return;
    }
    const nextHighlights = activeNote.highlights.filter((h) => h.id !== hlId);
    try {
      const updated = await updateStudyNote(activeNote.id, {
        expectedUpdate: activeNote.updatedAt,
        highlights: nextHighlights,
      });
      setNotes((prev) =>
        prev.map((item) => (item.id === updated.id ? updated : item))
      );
    } catch (err) {
      setError(extractApiErrorMessage(err).message);
    }
  }

  async function handleAddAnnotation() {
    if (!activeNote || !annotationText.trim()) {
      return;
    }
    nextLocalIdRef.current += 1;
    const nextItem: StudyNoteAnnotation = {
      id: `ann-${nextLocalIdRef.current}`,
      target: activeNote.title,
      content: annotationText.trim(),
      createdAt: activeNote.updatedAt,
    };
    const nextAnnotations = [...activeNote.annotations, nextItem];
    try {
      const updated = await updateStudyNote(activeNote.id, {
        expectedUpdate: activeNote.updatedAt,
        annotations: nextAnnotations,
      });
      setNotes((prev) =>
        prev.map((item) => (item.id === updated.id ? updated : item))
      );
      setAnnotationText("");
    } catch (err) {
      setError(extractApiErrorMessage(err).message);
    }
  }

  async function handleRemoveAnnotation(annId: string) {
    if (!activeNote) {
      return;
    }
    const nextAnnotations = activeNote.annotations.filter((a) => a.id !== annId);
    try {
      const updated = await updateStudyNote(activeNote.id, {
        expectedUpdate: activeNote.updatedAt,
        annotations: nextAnnotations,
      });
      setNotes((prev) =>
        prev.map((item) => (item.id === updated.id ? updated : item))
      );
    } catch (err) {
      setError(extractApiErrorMessage(err).message);
    }
  }

  async function handleDeleteNote(note: StudyNote) {
    if (editing || !window.confirm(`Move “${note.title}” and its annotations to note trash?`)) return;
    setError("");
    const prev = notes;
    setNotes((list) => list.filter((n) => n.id !== note.id));
    try {
      await deleteStudyNote(note.id);
      if (!isMockModeEnabled()) await readTrash();
    } catch (err) {
      setNotes(prev);
      setError(extractApiErrorMessage(err).message);
    }
  }

  async function handleExport(note: StudyNote, format: "pdf" | "docx") {
    setExportingFmt(format);
    setError("");
    try {
      const slug = note.title.toLowerCase().replace(/[^a-z0-9]+/g, "-").slice(0, 50);
      await downloadStudyNoteExport(note.id, format, slug || "study-notes", includePersonal);
    } catch (err) {
      setError(extractApiErrorMessage(err).message);
    } finally {
      setExportingFmt(null);
    }
  }

  async function copyNotes(note: StudyNote) {
    const text = [
      `# ${note.title} (${note.subject})`,
      "",
      "## Summary",
      note.summaryText,
      "",
      note.customMarkdown || "",
      ...note.importantConcepts,
      ...note.examples.map(e => [e.title,e.content,e.sourceRef].filter(Boolean).join("\n")),
      ...note.comparisons.map(c => [c.title,c.leftLabel,...c.leftPoints,c.rightLabel,...c.rightPoints,c.summary].filter(Boolean).join("\n")),
      ...note.advantagesDisadvantages.map(c => [c.topic,"Pros",...c.advantages,"Cons",...c.disadvantages].join("\n")),
      ...note.sourceReferences,
      ...note.definitions.map(d => `**${d.term}** — ${d.definition}`),
      ...note.formulas.map(f => `${f.name} — ${f.expression}\n${f.explanation ?? ""}`),
      ...note.revisionPoints,
      ...note.annotations.map(a => a.content),
      ...note.highlights.map(h => h.text),
      "## Key Facts",
      ...note.keyFacts.map((item) => `- ${item}`),
      "",
      "## Exam Points",
      ...note.examPoints.map((item) => `- ${item}`),
      "",
      "## Detailed Sections",
      ...note.sections.map(
        (sec) => `### ${sec.heading} (${sec.sourceRef || ""})\n${sec.explanation}`
      ),
    ].join("\n");

    try {
      await navigator.clipboard.writeText(isMockModeEnabled() ? text : await exportedText(note));
      setCopiedId(note.id);
      setTimeout(() => setCopiedId(null), 2000);
    } catch {
      setError("Could not copy notes. Try downloading the document instead.");
    }
  }

  return (
    <div className="space-y-6">
      <div className="flex flex-col gap-4 sm:flex-row sm:items-center sm:justify-between">
        <div>
          <h1 className="text-3xl font-bold text-foreground">AI Study Notes</h1>
          <p className="mt-1.5 text-muted-foreground">
            Generate, edit, annotate, search, and export structured notebooks grounded in your lectures.
          </p>
        </div>

        <Button
          render={<Link href="/lectures/upload" />}
          nativeButton={false}
          className="h-10 rounded-xl px-4 text-sm font-semibold"
        >
          <Upload size={16} />
          New Lecture Upload
        </Button>
      </div>

      {!isMockModeEnabled() && <details className="rounded-lg border p-3" onToggle={event => {
        if (event.currentTarget.open) void readTrash();
      }}>
        <summary className="cursor-pointer font-medium">Note trash</summary>
        <p className="text-sm">Restore an archived lecture first. Permanently deleting the lecture removes its notes.</p>
        {!trash.length && <p>No notes to restore.</p>}
        {trash.map(item => <div key={item.id} className="flex items-center justify-between gap-2 py-2">
          <span className="break-words">{item.title}</span>
          <Button size="sm" disabled={editing} onClick={()=>void restoreNote(item.id)}>Restore</Button>
        </div>)}
      </details>}
      {lectures.length > 0 && (
        <Card className="rounded-2xl py-4 shadow-sm">
          <CardContent className="flex flex-col gap-3 px-5 lg:flex-row lg:items-center lg:justify-between">
            <div className="flex flex-1 flex-wrap items-center gap-2.5">
              <Sparkles size={16} className="text-primary" />
              <select
                aria-label="Source Lecture"
                value={genLectureId}
                onChange={(e) => setGenLectureId(e.target.value)}
                className="h-9 min-w-48 rounded-lg border border-input bg-background px-3 text-sm text-foreground"
              >
                {lectures.map((lec) => (
                  <option key={lec.id} value={lec.id}>
                    {lec.title}
                  </option>
                ))}
              </select>

              <select
                aria-label="Summary Mode"
                value={genMode}
                onChange={(e) => setGenMode(e.target.value as SummaryMode)}
                className="h-9 rounded-lg border border-input bg-background px-3 text-sm text-foreground"
              >
                {SUMMARY_MODES.map((m) => (
                  <option key={m.value} value={m.value}>
                    {m.label}
                  </option>
                ))}
              </select>

              <select
                aria-label="Explanation Level"
                value={genLevel}
                onChange={(e) =>
                  setGenLevel(e.target.value as ExplanationLevel)
                }
                className="h-9 rounded-lg border border-input bg-background px-3 text-sm text-foreground"
              >
                {EXPLANATION_LEVELS.map((lvl) => (
                  <option key={lvl} value={lvl}>
                    {lvl}
                  </option>
                ))}
              </select>
            </div>

            <Button
              type="button"
              size="sm"
              disabled={!genLectureId || generating}
              onClick={() => void handleGenerateNote()}
            >
              {generating ? (
                <Loader2 size={15} className="animate-spin" />
              ) : (
                <Plus size={15} />
              )}
              Generate Structured Note
            </Button>
          </CardContent>
        </Card>
      )}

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
        <div className="grid gap-6 lg:grid-cols-4">
          <Skeleton className="h-96 rounded-2xl lg:col-span-1" />
          <Skeleton className="h-96 rounded-2xl lg:col-span-3" />
        </div>
      ) : notes.length === 0 ? (
        <Card className="rounded-2xl py-12 text-center shadow-sm">
          <CardContent className="space-y-3 px-6">
            <div className="mx-auto flex h-12 w-12 items-center justify-center rounded-xl bg-primary/10 text-primary">
              <NotebookPen size={22} />
            </div>
            <h2 className="text-lg font-semibold text-foreground">
              No study notes yet
            </h2>
            <p className="mx-auto max-w-md text-sm text-muted-foreground">
              {lectures.length > 0
                ? "Select one of your ready lectures above and click Generate Structured Note."
                : "Upload a lecture document or recording to automatically generate structured summaries and section notes."}
            </p>
            {lectures.length === 0 && (
              <Button
                render={<Link href="/lectures/upload" />}
                nativeButton={false}
                size="sm"
              >
                <Upload size={15} />
                Upload Lecture
              </Button>
            )}
          </CardContent>
        </Card>
      ) : (
        <div className="grid gap-6 lg:grid-cols-4">
          <Card className="h-fit rounded-2xl py-4 shadow-sm lg:col-span-1">
            <CardHeader className="space-y-3 px-4">
              <CardTitle className="text-sm font-semibold">
                Study Notebooks ({notes.length})
              </CardTitle>
              <div className="relative">
                <Search
                  size={15}
                  className="pointer-events-none absolute left-3 top-1/2 -translate-y-1/2 text-muted-foreground"
                />
                <Input
                  type="search"
                  value={query}
                  onChange={(event) => setQuery(event.target.value)}
                  placeholder="Search notes..."
                  className="h-8 pl-8 text-xs"
                />
              </div>
            </CardHeader>

            <CardContent className="space-y-1.5 px-3">
              {filteredNotes.length === 0 ? (
                <p className="px-2 py-4 text-center text-xs text-muted-foreground">
                  No matching notes.
                </p>
              ) : (
                filteredNotes.map((note) => {
                  const active = activeNote?.id === note.id;
                  return (
                    <button
                      key={note.id}
                      type="button"
                      onClick={() => {
                        if (savingEdits || editingId === note.id) return;
                        if (editing && !window.confirm("Discard your unsaved changes?")) return;
                        setSelectedId(note.id);
                         window.history.replaceState(null, "", "/notes?noteId=" + encodeURIComponent(note.id));
                        setAnnotationText("");
                        setHighlightText("");
                        setHighlightNote("");
                        setEditingId(null);
                      }}
                      className={`w-full rounded-xl px-3 py-2.5 text-left transition ${
                        active
                          ? "bg-primary text-primary-foreground"
                          : "hover:bg-muted"
                      }`}
                    >
                      <p className="truncate text-sm font-medium">
                        {note.title}
                      </p>
                      <p
                        className={`mt-0.5 truncate text-xs ${
                          active
                            ? "text-primary-foreground"
                            : "text-muted-foreground"
                        }`}
                      >
                        {note.subject} · {note.summaryMode} · {note.explanationLevel}
                      </p>
                    </button>
                  );
                })
              )}
            </CardContent>
          </Card>

          <div className="min-w-0 space-y-5 lg:col-span-3">
            {activeNote && (
              <Card className="rounded-2xl py-6 shadow-sm">
                <CardHeader className="flex flex-col gap-3 border-b border-border px-6 pb-5 sm:flex-row sm:items-start sm:justify-between">
                  <div className="space-y-1.5">
                    <div className="flex flex-wrap items-center gap-2">
                      <Badge variant="secondary">{activeNote.subject}</Badge>
                      <Badge variant="outline" className="capitalize">
                        {activeNote.summaryMode}
                      </Badge>
                      <Badge variant="outline">
                        {activeNote.explanationLevel}
                      </Badge>
                    </div>
                    {activeNote.outdated && <p role="status">These notes use an earlier transcript. <Link className="underline" href={`/lectures/${activeNote.lectureId}?tab=transcript`}>Compare the current lecture</Link></p>}
                    <CardTitle className="text-2xl font-bold">
                      {activeNote.title}
                    </CardTitle>
                    <CardDescription>
                      From {activeNote.lectureTitle} · {activeNote.sections.length} structured sections
                    </CardDescription>
                  </div>

                  {editing && <p className="text-sm">{draftProblem ? "Draft recovery unavailable in this tab." : "Draft saved in this tab until you cancel, save or sign out."}</p>}
                  {!editing && !isMockModeEnabled() && <div className="space-y-2 text-sm">
                    <label className="block"><input type="checkbox" checked={includePersonal} onChange={event=> {
                      setIncludePersonal(event.target.checked); setPreview(undefined);
                    }} /> Include personal notes, annotations and highlights in copies and exports</label>
                    <Button size="sm" variant="outline" onClick={() => void exportedText(activeNote).then(text =>
                      setPreview({id:activeNote.id,version:activeNote.updatedAt,personal:includePersonal,text})
                    ).catch(err=>setError(extractApiErrorMessage(err).message))}>Preview saved text</Button>
                    {preview?.id === activeNote.id && preview.version === activeNote.updatedAt && preview.personal === includePersonal &&
                      <div><Button variant="ghost" size="sm" onClick={()=>setPreview(undefined)}>Close preview</Button>
                        <pre className="max-h-64 overflow-auto whitespace-pre-wrap break-words">{preview.text}</pre></div>}
                  </div>}
                  <div className="flex flex-wrap gap-2">
                    <Button
                      type="button"
                      variant="outline"
                      size="sm"
                      disabled={savingEdits}
                      onClick={() =>
                        editing ? finishEdit() : startEditing(activeNote)
                      }
                    >
                      <Edit3 size={14} />
                      {editing ? "Cancel Edit" : "Edit Note"}
                    </Button>
                    {!editing && previousEdit?.id === activeNote.id && (
                      <Button type="button" size="sm" variant="outline" disabled={savingEdits}
                        onClick={() => void undoLastEdit()}>Undo last edit</Button>
                    )}
                    <span role="status" className="sr-only">{saveNotice}</span>
                    <Button
                      type="button"
                      variant="outline"
                      size="sm"
                      disabled={editing || exportingFmt !== null}
                      onClick={() => void handleExport(activeNote, "pdf")}
                    >
                      <Download size={14} />
                      {exportingFmt === "pdf" ? "Exporting..." : "PDF"}
                    </Button>
                    <Button
                      type="button"
                      variant="outline"
                      size="sm"
                      disabled={editing || exportingFmt !== null}
                      onClick={() => void handleExport(activeNote, "docx")}
                    >
                      <Download size={14} />
                      {exportingFmt === "docx" ? "Exporting..." : "DOCX"}
                    </Button>
                    <Button
                      type="button"
                      variant="outline"
                      size="sm"
                      disabled={editing}
                      onClick={() => void copyNotes(activeNote)}
                    >
                      {copiedId === activeNote.id ? (
                        <Check size={14} />
                      ) : (
                        <Copy size={14} />
                      )}
                      {copiedId === activeNote.id ? "Copied" : "Copy"}
                    </Button>
                    <Button
                      type="button"
                      variant="ghost"
                      size="sm"
                      className="text-destructive hover:text-destructive"
                      disabled={editing}
                      onClick={() => void handleDeleteNote(activeNote)}
                      aria-label={`Delete ${activeNote.title}`}
                    >
                      <Trash2 size={14} />
                    </Button>
                    <Button
                      render={<Link href={`/lectures/${activeNote.lectureId}`} />}
                      nativeButton={false}
                      size="sm"
                    >
                      Open Session
                      <ArrowRight size={14} />
                    </Button>
                  </div>
                </CardHeader>

                <CardContent className="space-y-6 px-6 pt-5">
                  {editing ? (
                    <div className="space-y-4 rounded-xl border border-primary/25 bg-muted/30 p-4">
                      <div className="space-y-1.5">
                        <label
                          htmlFor="edit-note-title"
                          className="text-xs font-semibold uppercase text-muted-foreground"
                        >
                          Notebook Title
                        </label>
                        <Input
                          id="edit-note-title"
                          value={draftTitle}
                          onChange={(e) => setDraftTitle(e.target.value)}
                        />
                      </div>
                      <div className="space-y-1.5">
                        <label
                          htmlFor="edit-note-summary"
                          className="text-xs font-semibold uppercase text-muted-foreground"
                        >
                          Summary
                        </label>
                        <Textarea
                          id="edit-note-summary"
                          rows={4}
                          value={draftSummary}
                          onChange={(e) => setDraftSummary(e.target.value)}
                        />
                      </div>
                      <div className="space-y-1.5">
                        <label
                          htmlFor="edit-note-markdown"
                          className="text-xs font-semibold uppercase text-muted-foreground"
                        >
                          Personal Supplementary Notes
                        </label>
                        <Textarea
                          id="edit-note-markdown"
                          rows={4}
                          value={draftCustomMarkdown}
                          onChange={(e) => setDraftCustomMarkdown(e.target.value)}
                          placeholder="Add your own explanations, formulas, mnemonics, or exam reminders..."
                        />
                      </div>
                      <details className="space-y-3">
                        <summary className="cursor-pointer">Edit sections, definitions and formulas</summary>
                        {draftSections.map((section,i) => <label className="block" key={i}>{section.heading}
                          <Textarea value={section.explanation} onChange={event => setDraftSections(list => list.map((item,j) => i === j ? {...item, explanation:event.target.value} : item))}/>
                        </label>)}
                        {draftDefinitions.map((term,i) => <label className="block" key={i}>{term.term}
                          <Textarea value={term.definition} onChange={event => setDraftDefinitions(list => list.map((item,j) => i === j ? {...item, definition:event.target.value} : item))}/>
                        </label>)}
                        {draftFormulas.map((formula,i) => <label className="block" key={i}>{formula.name}
                          <Textarea value={formula.expression} onChange={event => setDraftFormulas(list => list.map((item,j) => i === j ? {...item, expression:event.target.value} : item))}/>
                        </label>)}
                      </details>
                      <div className="flex justify-end gap-2">
                        <Button
                          type="button"
                          variant="outline"
                          size="sm"
                          onClick={finishEdit}
                        >
                          Cancel
                        </Button>
                        <Button
                          type="button"
                          size="sm"
                          disabled={savingEdits}
                          onClick={() => void handleSaveEdits()}
                        >
                          <Save size={14} />
                          {savingEdits ? "Saving..." : "Save Changes"}
                        </Button>
                      </div>
                    </div>
                  ) : (
                    <div>
                      <h2 className="text-sm font-semibold uppercase tracking-wide text-muted-foreground">
                        Summary
                      </h2>
                      <StudyText text={activeNote.summaryText} />
                      {activeNote.customMarkdown && (
                        <div className="mt-4 rounded-xl border border-primary/20 bg-primary/5 p-3.5 text-sm leading-6 text-foreground">
                          <p className="mb-1 text-xs font-semibold uppercase text-primary">
                            Personal Notes
                          </p>
                          <StudyText text={activeNote.customMarkdown} />
                        </div>
                      )}
                    </div>
                  )}

                  {activeNote.importantConcepts.length > 0 && (
                    <div>
                      <h2 className="text-sm font-semibold uppercase tracking-wide text-muted-foreground">
                        Important Concepts
                      </h2>
                      <div className="mt-2.5 flex flex-wrap gap-2">
                        {activeNote.importantConcepts.map((c, idx) => (
                          <Badge key={`${activeNote.id}-ic-${idx}`} variant="secondary">
                            {c}
                          </Badge>
                        ))}
                      </div>
                    </div>
                  )}

                  {activeNote.definitions.length > 0 && (
                    <div>
                      <h2 className="text-sm font-semibold uppercase tracking-wide text-muted-foreground">
                        Definitions
                      </h2>
                      <div className="mt-2.5 grid gap-3 md:grid-cols-2">
                        {activeNote.definitions.map((item, idx) => (
                          <div
                            key={`${activeNote.id}-def-${idx}`}
                            className="rounded-xl border border-border bg-muted/25 p-3.5 text-sm"
                          >
                            <div className="flex items-center justify-between gap-2">
                              <span className="font-semibold text-foreground">
                                {item.term}
                              </span>
                              {item.sourceRef && (
                                <Badge variant="outline" className="text-[10px]">
                                  {item.sourceRef}
                                </Badge>
                              )}
                            </div>
                            <p className="mt-1 text-muted-foreground">
                              {item.definition}
                            </p>
                          </div>
                        ))}
                      </div>
                    </div>
                  )}

                  {activeNote.formulas.length > 0 && (
                    <div>
                      <h2 className="text-sm font-semibold uppercase tracking-wide text-muted-foreground">
                        Formulas
                      </h2>
                      <div className="mt-2.5 space-y-2.5">
                        {activeNote.formulas.map((f, idx) => (
                          <div
                            key={`${activeNote.id}-f-${idx}`}
                            className="rounded-xl border border-border bg-muted/30 p-3.5 text-sm"
                          >
                            <p className="font-semibold text-foreground">{f.name}</p>
                            <StudyText text={f.expression.includes("$") ? f.expression : "$$\n" + f.expression + "\n$$"} />
                            <details className="mt-2"><summary className="cursor-pointer">Original notation</summary>
                              <pre>{f.expression}</pre>
                            </details>
                            {f.explanation && (
                              <p className="mt-1.5 text-xs text-muted-foreground">
                                {f.explanation}
                              </p>
                            )}
                          </div>
                        ))}
                      </div>
                    </div>
                  )}

                  {activeNote.examples.length > 0 && (
                    <div>
                      <h2 className="text-sm font-semibold uppercase tracking-wide text-muted-foreground">
                        Examples
                      </h2>
                      <div className="mt-2.5 space-y-2.5">
                        {activeNote.examples.map((ex, idx) => (
                          <div
                            key={`${activeNote.id}-ex-${idx}`}
                            className="rounded-xl border border-border bg-muted/20 p-3.5 text-sm"
                          >
                            <p className="font-semibold text-foreground">{ex.title}</p>
                            <p className="mt-1 text-muted-foreground">{ex.content}</p>
                          </div>
                        ))}
                      </div>
                    </div>
                  )}

                  {activeNote.comparisons.length > 0 && (
                    <div>
                      <h2 className="text-sm font-semibold uppercase tracking-wide text-muted-foreground">
                        Comparisons
                      </h2>
                      <div className="mt-2.5 space-y-3">
                        {activeNote.comparisons.map((comp, idx) => (
                          <div
                            key={`${activeNote.id}-cmp-${idx}`}
                            className="rounded-xl border border-border p-3.5 text-sm"
                          >
                            <p className="mb-2 font-semibold text-foreground">
                              {comp.title}
                            </p>
                            <div className="grid gap-3 md:grid-cols-2">
                              <div className="rounded-lg bg-muted/30 p-3">
                                <p className="font-medium text-foreground">
                                  {comp.leftLabel}
                                </p>
                                <ul className="mt-1 list-disc pl-4 text-xs text-muted-foreground">
                                  {comp.leftPoints.map((pt, pIdx) => (
                                    <li key={pIdx}>{pt}</li>
                                  ))}
                                </ul>
                              </div>
                              <div className="rounded-lg bg-muted/30 p-3">
                                <p className="font-medium text-foreground">
                                  {comp.rightLabel}
                                </p>
                                <ul className="mt-1 list-disc pl-4 text-xs text-muted-foreground">
                                  {comp.rightPoints.map((pt, pIdx) => (
                                    <li key={pIdx}>{pt}</li>
                                  ))}
                                </ul>
                              </div>
                            </div>
                          </div>
                        ))}
                      </div>
                    </div>
                  )}

                  {activeNote.advantagesDisadvantages.length > 0 && (
                    <div>
                      <h2 className="text-sm font-semibold uppercase tracking-wide text-muted-foreground">
                        Advantages &amp; Disadvantages
                      </h2>
                      <div className="mt-2.5 space-y-2.5">
                        {activeNote.advantagesDisadvantages.map((pc, idx) => (
                          <div
                            key={`${activeNote.id}-pc-${idx}`}
                            className="grid gap-3 rounded-xl border border-border p-3.5 text-sm md:grid-cols-2"
                          >
                            <div>
                              <p className="font-semibold text-emerald-600 dark:text-emerald-400">
                                Advantages ({pc.topic})
                              </p>
                              <ul className="mt-1 list-disc pl-4 text-xs text-muted-foreground">
                                {pc.advantages.map((a, aIdx) => (
                                  <li key={aIdx}>{a}</li>
                                ))}
                              </ul>
                            </div>
                            <div>
                              <p className="font-semibold text-destructive">
                                Disadvantages
                              </p>
                              <ul className="mt-1 list-disc pl-4 text-xs text-muted-foreground">
                                {pc.disadvantages.map((d, dIdx) => (
                                  <li key={dIdx}>{d}</li>
                                ))}
                              </ul>
                            </div>
                          </div>
                        ))}
                      </div>
                    </div>
                  )}

                  <div className="grid gap-4 md:grid-cols-2">
                    {activeNote.keyFacts.length > 0 && (
                      <div>
                        <h2 className="text-sm font-semibold uppercase tracking-wide text-muted-foreground">
                          Key Facts
                        </h2>
                        <ul className="mt-2.5 space-y-2">
                          {activeNote.keyFacts.map((point, index) => (
                            <li
                              key={`${activeNote.id}-kf-${index}`}
                              className="flex items-start gap-2.5 rounded-xl border border-border bg-muted/25 p-3 text-sm"
                            >
                              <span className="flex h-5 w-5 shrink-0 items-center justify-center rounded-full bg-primary/10 text-[11px] font-semibold text-primary">
                                {index + 1}
                              </span>
                              <span>{point}</span>
                            </li>
                          ))}
                        </ul>
                      </div>
                    )}

                    {(activeNote.examPoints.length + (activeNote.revisionPoints?.length ?? 0)) > 0 && (
                      <div>
                        <h2 className="text-sm font-semibold uppercase tracking-wide text-muted-foreground">
                          Exam-Oriented &amp; Revision Points
                        </h2>
                        <ul className="mt-2.5 space-y-2">
                          {[...new Set([...activeNote.examPoints, ...(activeNote.revisionPoints ?? [])])].map((point, index) => (
                            <li
                              key={`${activeNote.id}-ep-${index}`}
                              className="flex items-start gap-2.5 rounded-xl border border-primary/20 bg-primary/5 p-3 text-sm"
                            >
                              <Bookmark size={14} className="mt-0.5 shrink-0 text-primary" />
                              <span>{point}</span>
                            </li>
                          ))}
                        </ul>
                      </div>
                    )}
                  </div>

                  {activeNote.sections.length > 0 && (
                    <div>
                      <h2 className="text-sm font-semibold uppercase tracking-wide text-muted-foreground">
                        Detailed Section Notes
                      </h2>
                      <div className="mt-3 space-y-3">
                        {activeNote.sections.map((sec, sIdx) => (
                          <div
                            key={`${activeNote.id}-sec-${sIdx}`}
                            className="rounded-xl border border-border bg-muted/20 p-4"
                          >
                            <div className="flex flex-wrap items-center justify-between gap-2">
                              <h3 className="font-semibold text-foreground">
                                {sec.heading}
                              </h3>
                              <div className="flex items-center gap-2">
                                {sec.sourceRef && (
                                  <Badge variant="secondary">{sec.sourceRef}</Badge>
                                )}
                                <Button
                                  type="button"
                                  size="xs"
                                  variant="ghost"
                                  onClick={() =>
                                    void handleAddHighlight(
                                      sec.explanation.slice(0, 160),
                                      sec.heading
                                    )
                                  }
                                >
                                  <Highlighter size={12} />
                                  Highlight
                                </Button>
                              </div>
                            </div>
                            <StudyText text={sec.explanation} />
                          </div>
                        ))}
                      </div>
                    </div>
                  )}

                  <div className="grid gap-4 border-t border-border pt-5 md:grid-cols-2">
                    <div className="space-y-3">
                      <h2 className="flex items-center gap-1.5 text-sm font-semibold uppercase tracking-wide text-muted-foreground">
                        <Highlighter size={14} />
                        Highlights ({activeNote.highlights.length})
                      </h2>
                      <div className="flex flex-col gap-2">
                        <Input
                          value={highlightText}
                          onChange={(e) => setHighlightText(e.target.value)}
                          placeholder="Paste or type a key excerpt to highlight..."
                          className="h-8 text-xs"
                        />
                        <div className="flex gap-2">
                          <Input
                            value={highlightNote}
                            onChange={(e) => setHighlightNote(e.target.value)}
                            placeholder="Optional short note..."
                            className="h-8 text-xs"
                          />
                          <Button
                            type="button"
                            size="sm"
                            disabled={!highlightText.trim()}
                            onClick={() => void handleAddHighlight()}
                          >
                            Add
                          </Button>
                        </div>
                      </div>
                      <div className="space-y-2">
                        {activeNote.highlights.map((hl) => (
                          <div
                            key={hl.id}
                            className="flex items-start justify-between gap-2 rounded-lg border border-amber-500/30 bg-amber-500/10 p-2.5 text-xs"
                          >
                            <div>
                              <p className="font-medium text-foreground">
                                &ldquo;{hl.text}&rdquo;
                              </p>
                              {hl.note && (
                                <p className="mt-0.5 text-muted-foreground">
                                  {hl.note}
                                </p>
                              )}
                            </div>
                            <Button
                              type="button"
                              size="icon-xs"
                              variant="ghost"
                              onClick={() => void handleRemoveHighlight(hl.id)}
                              aria-label="Remove highlight"
                            >
                              <Trash2 size={12} />
                            </Button>
                          </div>
                        ))}
                      </div>
                    </div>

                    <div className="space-y-3">
                      <h2 className="flex items-center gap-1.5 text-sm font-semibold uppercase tracking-wide text-muted-foreground">
                        <NotebookPen size={14} />
                        Personal Annotations ({activeNote.annotations.length})
                      </h2>
                      <div className="flex gap-2">
                        <Input
                          value={annotationText}
                          onChange={(e) => setAnnotationText(e.target.value)}
                          placeholder="Add an annotation or reminder..."
                          className="h-8 text-xs"
                        />
                        <Button
                          type="button"
                          size="sm"
                          disabled={!annotationText.trim()}
                          onClick={() => void handleAddAnnotation()}
                        >
                          Save
                        </Button>
                      </div>
                      <div className="space-y-2">
                        {activeNote.annotations.map((ann) => (
                          <div
                            key={ann.id}
                            className="flex items-start justify-between gap-2 rounded-lg border border-border bg-muted/30 p-2.5 text-xs"
                          >
                            <p className="text-foreground">{ann.content}</p>
                            <Button
                              type="button"
                              size="icon-xs"
                              variant="ghost"
                              onClick={() => void handleRemoveAnnotation(ann.id)}
                              aria-label="Remove annotation"
                            >
                              <Trash2 size={12} />
                            </Button>
                          </div>
                        ))}
                      </div>
                    </div>
                  </div>
                </CardContent>
              </Card>
            )}
          </div>
        </div>
      )}
    </div>
  );
}
