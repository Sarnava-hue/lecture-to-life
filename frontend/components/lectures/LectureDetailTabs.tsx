"use client";

import { useMemo, useState } from "react";
import Link from "next/link";
import {
  Check,
  ClipboardCheck,
  Copy,
  Layers,
  Loader2,
  MessageCircle,
  NotebookPen,
  RefreshCw,
  Search,
} from "lucide-react";
import ConceptMap from "@/components/lectures/ConceptMap";
import { recordingTime } from "@/lib/recording";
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
import { Tabs, TabsContent, TabsList, TabsTrigger } from "@/components/ui/tabs";
import { apiClient, extractApiErrorMessage } from "@/lib/api-client";
import {
  generateStudyNote,
  summarizeLecture,
} from "@/lib/services/study-service";
import type {
  ExplanationLevel,
  Flashcard,
  Lecture,
  LectureSummaryVariant,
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

export interface LectureDetailTabsProps {
  onSeek?: (time: number) => void;
  lecture: Lecture;
  flashcards: Flashcard[];
}

export default function LectureDetailTabs({
  onSeek,
  lecture,
  flashcards,
}: LectureDetailTabsProps) {
  const [versions, setVersions] = useState<{id: number; savedAt: string; content: {summary: string; extracted_text: string}}[]>();
  const [copied, setCopied] = useState(false);
  const [segmentQuery, setSegmentQuery] = useState("");
  const [flippedIds, setFlippedIds] = useState<Record<string, boolean>>({});
  const [summaryMode, setSummaryMode] = useState<SummaryMode>("detailed");
  const [explanationLevel, setExplanationLevel] =
    useState<ExplanationLevel>(lecture.summaryVariants?.detailed?.explanationLevel ?? "Intermediate");
  const [activeVariant, setActiveVariant] =
    useState<LectureSummaryVariant | null>(
      lecture.summaryVariants?.detailed ??
        lecture.summaryVariants?.["detailed:Intermediate"] ??
        null
    );
  const [summarizing, setSummarizing] = useState(false);
  const [creatingNote, setCreatingNote] = useState(false);
  const [createdNoteId, setCreatedNoteId] = useState("");
  const [variants, setVariants] = useState(lecture.summaryVariants ?? {});
  const [summaryError, setSummaryError] = useState("");
  const [createdNoteMessage, setCreatedNoteMessage] = useState("");

  const filteredSegments = useMemo(() => {
    const normalized = segmentQuery.trim().toLowerCase();
    if (!normalized) {
      return lecture.segments;
    }
    return lecture.segments.filter(
      (segment) =>
        segment.label.toLowerCase().includes(normalized) ||
        segment.text.toLowerCase().includes(normalized)
    );
  }, [lecture.segments, segmentQuery]);

  async function copySummary() {
    const content = [
      lecture.title,
      "",
      displayedSummary,
      "",
      ...(isPageSummary ? ["Page summaries"] : []),
      ...(activeVariant?.sections ?? []).map(section => [section.heading, section.content, section.sourceRef].filter(Boolean).join("\n")),
      "",
      "Key takeaways",
      ...displayedTakeaways.map((point) => `- ${point}`),
    ].join("\n");

    try {
      await navigator.clipboard.writeText(content);
      setCopied(true);
      setTimeout(() => setCopied(false), 2000);
    } catch {
      setSummaryError("Clipboard unavailable. Select and copy the text manually.");
    }
  }

  function toggleFlip(cardId: string) {
    setFlippedIds((prev) => ({ ...prev, [cardId]: !prev[cardId] }));
  }

  async function handleGenerateSummaryMode(
    targetMode: SummaryMode = summaryMode,
    targetLevel: ExplanationLevel = explanationLevel,
    regenerate = false
  ) {
    setSummaryMode(targetMode);
    setExplanationLevel(targetLevel);
    setSummaryError("");
    const cacheKey = `${targetMode}:${targetLevel}`;
    const cachedVariant =
      variants[cacheKey];
    if (!regenerate && cachedVariant?.generationVersion && (!isPdf || cachedVariant.generationVersion >= 4)
      && cachedVariant.sourceRevision === lecture.sourceRevision) {
      setActiveVariant(cachedVariant);
      return;
    }
    setSummarizing(true);
    try {
      const variant = await summarizeLecture(lecture.id, {
        mode: targetMode,
        explanationLevel: targetLevel,
        regenerate,
      });
      setVariants(prev => ({ ...prev, [cacheKey]: variant }));
      setActiveVariant(variant);
    } catch (err) {
      setSummaryError(extractApiErrorMessage(err).message);
    } finally {
      setSummarizing(false);
    }
  }

  async function handleCreateStructuredNote() {
    setCreatingNote(true);
    setSummaryError("");
    setCreatedNoteMessage("");
    try {
      const created = await generateStudyNote({
        lectureId: lecture.id,
        summaryMode,
        explanationLevel,
      });
      setCreatedNoteId(created.id);
      setCreatedNoteMessage(`Saved "${created.title}" to AI Study Notes.`);
    } catch (err) {
      setSummaryError(extractApiErrorMessage(err).message);
    } finally {
      setCreatingNote(false);
    }
  }

  const displayedSummary = activeVariant?.summary || lecture.summary;
  const isPdf = lecture.sourceType === "pdf" && !lecture.hasTranscriptOverride;
  const isPageSummary = isPdf && activeVariant?.sections?.some(section => /^Page \d+$/.test(section.sourceRef ?? ""));
  const unreadable = isPdf ? lecture.segments.filter(s => !s.text.trim()).map(s => s.reference) : [];
  const displayedTakeaways =
    activeVariant?.keyTakeaways && activeVariant.keyTakeaways.length > 0
      ? activeVariant.keyTakeaways
      : lecture.keyTakeaways;

  return (
    <Tabs defaultValue={typeof window === "undefined" ? "summary" : (location.hash.startsWith("#source-") || new URLSearchParams(location.search).has("reference")) ? "transcript" : new URLSearchParams(location.search).get("tab") || "summary"}
      onValueChange={value => {
        const url = new URL(location.href);
        url.searchParams.delete("reference");
        url.searchParams.set("tab", String(value));
        url.hash = "";
        window.history.replaceState(null, "", url);
      }} className="space-y-4">
      <TabsList className="h-auto flex-wrap justify-start gap-1 bg-muted p-1">
        <TabsTrigger value="summary" className="px-3 py-1.5">
          Summary &amp; Takeaways
        </TabsTrigger>
        <TabsTrigger value="transcript" className="px-3 py-1.5">
          Transcript &amp; Notes
        </TabsTrigger>
        <TabsTrigger value="concept-map" className="px-3 py-1.5">
          Concept Map
        </TabsTrigger>
        <TabsTrigger value="study-tools" className="px-3 py-1.5">
          Flashcards &amp; Quiz
        </TabsTrigger>
      </TabsList>

      <TabsContent value="summary" className="space-y-5">
        <Card className="rounded-2xl py-5 shadow-sm">
          <CardHeader className="flex flex-col gap-3 px-5 sm:flex-row sm:items-start sm:justify-between">
            <div>
              <CardTitle className="text-lg font-semibold">
                Lecture Summary
              </CardTitle>
              <CardDescription className="mt-1">
                {isPdf ? "Check each page against the original PDF, especially formulas and handwriting." : "Choose a study format and explanation level."}
              </CardDescription>
            </div>

            <div className="flex flex-wrap gap-2">
              <Button
                type="button"
                variant="outline"
                size="sm"
                disabled={creatingNote || lecture.status !== "ready"}
                onClick={() => void handleCreateStructuredNote()}
              >
                {creatingNote ? (
                  <Loader2 size={14} className="animate-spin" />
                ) : (
                  <NotebookPen size={14} />
                )}
                Generate Study Note
              </Button>
              <Button
                type="button"
                variant="outline"
                size="sm"
                disabled={summarizing || lecture.status !== "ready"}
                onClick={() =>
                  void handleGenerateSummaryMode(summaryMode, explanationLevel, true)
                }
              >
                <RefreshCw
                  size={14}
                  className={summarizing ? "animate-spin" : ""}
                />
                Regenerate
              </Button>
              <Button
                type="button"
                variant="outline"
                size="sm"
                onClick={copySummary}
              >
                {copied ? <Check size={14} /> : <Copy size={14} />}
                {copied ? "Copied" : "Copy"}
              </Button>
            </div>
          </CardHeader>

          <CardContent className="space-y-5 px-5">
            <div className="flex flex-col gap-3 rounded-xl border border-border bg-muted/30 p-3.5 sm:flex-row sm:items-center sm:justify-between">
              <div className="flex flex-wrap gap-1.5">
                {SUMMARY_MODES.map((m) => (
                  <Button
                    key={m.value}
                    type="button"
                    size="xs"
                    variant={summaryMode === m.value ? "default" : "outline"}
                    disabled={summarizing || lecture.status !== "ready"}
                    onClick={() =>
                      void handleGenerateSummaryMode(m.value, explanationLevel, false)
                    }
                  >
                    {m.label}
                  </Button>
                ))}
              </div>

              <div className="flex items-center gap-2">
                <label
                  htmlFor="summary-level"
                  className="text-xs font-medium text-muted-foreground"
                >
                  Level
                </label>
                <select
                  id="summary-level"
                  value={explanationLevel}
                  disabled={summarizing || lecture.status !== "ready"}
                  onChange={(e) => {
                    const nextLevel = e.target.value as ExplanationLevel;
                    void handleGenerateSummaryMode(summaryMode, nextLevel, false);
                  }}
                  className="h-8 rounded-lg border border-input bg-background px-2.5 text-xs text-foreground"
                >
                  {EXPLANATION_LEVELS.map((lvl) => (
                    <option key={lvl} value={lvl}>
                      {lvl}
                    </option>
                  ))}
                </select>
              </div>
            </div>

            {summaryError && (
              <p
                role="alert"
                className="rounded-lg border border-destructive/30 bg-destructive/10 px-3 py-2 text-xs text-destructive"
              >
                {summaryError}
              </p>
            )}

            {createdNoteMessage && (
              <div className="flex items-center justify-between gap-2 rounded-lg border border-primary/25 bg-primary/5 px-3 py-2 text-xs text-foreground">
                <span>{createdNoteMessage}</span>
                <Link href={`/notes?lectureId=${lecture.id}&noteId=${createdNoteId}`} className="font-semibold text-primary hover:underline">
                  Open Notes
                </Link>
              </div>
            )}

            {isPdf && activeVariant && (activeVariant.generationVersion ?? 0) < 4 && (
              <p className="rounded-lg border p-3 text-sm" role="status">
                This PDF used the earlier reader. If the text looks wrong, choose Reprocess above to read the original pages again, then review the draft.
              </p>
            )}
            {unreadable.length > 0 && <p role="status" className="rounded-lg border p-3 text-sm">
              No reliable text was found on {unreadable.join(", ")}. Check those pages in Preview or supply a corrected transcript.
            </p>}
            {activeVariant?.method && <p className="text-xs text-muted-foreground">
              {activeVariant.method} · Source revision {activeVariant.sourceRevision} · Generation version {activeVariant.generationVersion}
            </p>}
            <p className="leading-7 text-foreground/90">{displayedSummary}</p>

            {activeVariant?.sections && activeVariant.sections.length > 0 && (
              <div className="space-y-2.5">
                <h3 className="text-sm font-semibold uppercase tracking-wide text-muted-foreground">
                  {isPageSummary ? "Page summaries" : "Structured Breakdown"}
                </h3>
                <div className="grid gap-3 md:grid-cols-2">
                  {activeVariant.sections.map((sec, idx) => (
                    <div
                      key={`${sec.heading}-${idx}`}
                      className="min-w-0 wrap-anywhere rounded-xl border border-border bg-muted/20 p-3.5 text-sm"
                    >
                      <div className="flex items-center justify-between gap-2">
                        <p className="font-semibold text-foreground">
                          {sec.heading}
                        </p>
                        {sec.sourceRef && sec.sourceRef !== sec.heading && (
                          <Badge variant="outline" className="text-[11px]">
                            {sec.sourceRef}
                          </Badge>
                        )}
                      </div>
                      <p className="mt-1.5 text-sm leading-6 text-foreground/90">
                        {sec.content}
                      </p>
                    </div>
                  ))}
                </div>
              </div>
            )}

            <div>
              <h3 className="mb-3 text-sm font-semibold uppercase tracking-wide text-muted-foreground">
                Key Takeaways
              </h3>

              <ul className="space-y-2.5">
                {displayedTakeaways.map((takeaway, index) => (
                  <li
                    key={`${index}-${takeaway}`}
                    className="flex items-start gap-3 rounded-xl border border-border bg-muted/30 p-3.5 text-sm leading-6 text-foreground"
                  >
                    <span className="flex h-6 w-6 shrink-0 items-center justify-center rounded-full bg-primary/10 text-xs font-semibold text-primary">
                      {index + 1}
                    </span>
                    <span>{takeaway}</span>
                  </li>
                ))}
              </ul>
            </div>
          </CardContent>
        </Card>
      </TabsContent>

      <TabsContent value="transcript" className="space-y-4">
        <details onToggle={event => {
          if (event.currentTarget.open && !versions) {
            void apiClient.get(`/api/v1/lectures/${lecture.id}/revisions`).then(r => setVersions(r.data))
              .catch(err => setSummaryError(extractApiErrorMessage(err).message));
          }
        }}>
          <summary className="cursor-pointer">Previous versions</summary>
          {versions?.length === 0 && <p>No earlier versions.</p>}
          {versions?.map(version => <details key={version.id} className="p-3">
            <summary className="cursor-pointer">{new Date(version.savedAt).toLocaleString()}</summary>
            <p className="my-2">{version.content.summary}</p>
            <p className="max-h-72 whitespace-pre-wrap overflow-y-auto">{version.content.extracted_text}</p>
          </details>)}
        </details>
        <Card className="rounded-2xl py-5 shadow-sm">
          <CardHeader className="flex flex-col gap-3 px-5 sm:flex-row sm:items-center sm:justify-between">
            <div>
              <CardTitle className="text-lg font-semibold">
                Lecture Sections &amp; Notes
              </CardTitle>
              <CardDescription className="mt-1">
                Search across extracted paragraphs, slides, or timestamps.
              </CardDescription>
            </div>

            <div className="relative w-full sm:w-64">
              <Search
                size={15}
                className="pointer-events-none absolute left-3 top-1/2 -translate-y-1/2 text-muted-foreground"
              />
              <Input
                type="search"
                value={segmentQuery}
                onChange={(event) => setSegmentQuery(event.target.value)}
                placeholder="Search sections..."
                className="h-9 pl-8"
              />
            </div>
          </CardHeader>

          <CardContent className="space-y-3 px-5">
            {filteredSegments.length === 0 ? (
              <p className="py-6 text-center text-sm text-muted-foreground">
                No transcript sections match &ldquo;{segmentQuery}&rdquo;.
              </p>
            ) : (
              filteredSegments.map((segment) => (
                <div
                  key={segment.id}
                  id={`source-${segment.id}`}
                  ref={node => {
                    if (node && (location.hash === "#" + node.id || new URLSearchParams(location.search).get("reference") === segment.reference) && !node.hasAttribute("aria-current")) {
                      node.setAttribute("aria-current", "location");
                      node.scrollIntoView?.({block: "center"});
                    }
                  }}
                  className="rounded-xl border border-border bg-muted/20 p-4 aria-[current=location]:ring-2 aria-[current=location]:ring-primary"
                >
                  <div className="flex flex-wrap items-center justify-between gap-2">
                    <h3 className="font-semibold text-foreground">
                      {segment.label}
                    </h3>
                    {onSeek && recordingTime(segment.reference) !== undefined ? (
                      <Button size="sm" variant="outline" onClick={() => onSeek(recordingTime(segment.reference)!)}>
                        Jump to {segment.reference}
                      </Button>
                    ) : <Badge variant="secondary">{segment.reference}</Badge>}
                  </div>
                  <p className="mt-2 whitespace-pre-wrap break-words text-sm leading-6 text-muted-foreground">
                    {segment.text}
                  </p>
                </div>
              ))
            )}
          </CardContent>
        </Card>
      </TabsContent>

      <TabsContent value="concept-map">
        <Card className="rounded-2xl py-5 shadow-sm">
          <CardHeader className="px-5">
            <CardTitle className="text-lg font-semibold">
              Interactive Concept Map
            </CardTitle>
            <CardDescription className="mt-1">
              Drag nodes or zoom to inspect how key ideas in this lecture connect.
            </CardDescription>
          </CardHeader>

          <CardContent className="px-5">
            <ConceptMap
              key={`${lecture?.id}-${lecture?.sourceRevision}-${lecture?.conceptNodes.length}`}
              lecture={lecture ?? undefined}
              nodesData={lecture.conceptNodes}
              edgesData={lecture.conceptEdges}
            />
          </CardContent>
        </Card>
      </TabsContent>

      <TabsContent value="study-tools" className="space-y-5">
        <div className="grid gap-4 md:grid-cols-3">
          <Card className="rounded-2xl py-4 shadow-sm">
            <CardContent className="flex items-center justify-between gap-3 px-4">
              <div>
                <p className="text-sm font-semibold text-foreground">
                  Flashcard Deck
                </p>
                <p className="text-xs text-muted-foreground">
                  {flashcards.length} cards from this lecture
                </p>
              </div>
              <Button
                render={<Link href={`/flashcards?lectureId=${lecture.id}`} />}
                nativeButton={false}
                size="sm"
              >
                <Layers size={15} />
                Practice
              </Button>
            </CardContent>
          </Card>

          <Card className="rounded-2xl py-4 shadow-sm">
            <CardContent className="flex items-center justify-between gap-3 px-4">
              <div>
                <p className="text-sm font-semibold text-foreground">
                  Practice Quiz
                </p>
                <p className="text-xs text-muted-foreground">
                  Test comprehension with citations
                </p>
              </div>
              <Button
                render={<Link href={`/quizzes?lectureId=${lecture.id}`} />}
                nativeButton={false}
                size="sm"
              >
                <ClipboardCheck size={15} />
                Start Quiz
              </Button>
            </CardContent>
          </Card>

          <Card className="rounded-2xl py-4 shadow-sm">
            <CardContent className="flex items-center justify-between gap-3 px-4">
              <div>
                <p className="text-sm font-semibold text-foreground">
                  AI Tutor Chat
                </p>
                <p className="text-xs text-muted-foreground">
                  Ask lecture-scoped questions
                </p>
              </div>
              <Button
                render={<Link href={`/tutor?lectureId=${lecture.id}`} />}
                nativeButton={false}
                size="sm"
              >
                <MessageCircle size={15} />
                Ask Tutor
              </Button>
            </CardContent>
          </Card>
        </div>

        <Card className="rounded-2xl py-5 shadow-sm">
          <CardHeader className="px-5">
            <CardTitle className="text-base font-semibold">
              Quick Card Preview
            </CardTitle>
            <CardDescription>
              Click any card below to reveal its answer.
            </CardDescription>
          </CardHeader>

          <CardContent className="grid gap-3 px-5 md:grid-cols-2">
            {flashcards.map((card) => {
              const flipped = Boolean(flippedIds[card.id]);
              return (
                <button
                  key={card.id}
                  type="button"
                  onClick={() => toggleFlip(card.id)}
                  className="rounded-xl border border-border bg-muted/20 p-4 text-left transition hover:border-primary/50 hover:bg-muted/40"
                >
                  <div className="flex items-center justify-between gap-2">
                    <Badge variant={flipped ? "default" : "secondary"}>
                      {flipped ? "Answer" : "Question"}
                    </Badge>
                    <span className="text-xs text-muted-foreground">
                      Click to flip
                    </span>
                  </div>
                  <p className="mt-3 text-sm font-medium leading-6 text-foreground">
                    {flipped ? card.back : card.front}
                  </p>
                </button>
              );
            })}
          </CardContent>
        </Card>
      </TabsContent>
    </Tabs>
  );
}
