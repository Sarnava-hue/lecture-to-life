"use client";

import { useEffect, useMemo, useState } from "react";
import Link from "next/link";
import {
  AlertCircle,
  ArrowRight,
  Check,
  Copy,
  NotebookPen,
  Search,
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
import { extractApiErrorMessage } from "@/lib/api-client";
import { fetchLectures } from "@/lib/services/study-service";
import type { Lecture } from "@/types/study";

export default function NotesPage() {
  const [lectures, setLectures] = useState<Lecture[]>([]);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState("");
  const [selectedId, setSelectedId] = useState<string>("");
  const [query, setQuery] = useState("");
  const [copiedId, setCopiedId] = useState<string | null>(null);

  useEffect(() => {
    let cancelled = false;
    void fetchLectures()
      .then((data) => {
        if (cancelled) {
          return;
        }
        const ready = data.filter((l) => l.status === "ready");
        setLectures(ready);
        setSelectedId((prev) => prev || ready[0]?.id || "");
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

  const filteredLectures = useMemo(() => {
    const normalized = query.trim().toLowerCase();
    if (!normalized) {
      return lectures;
    }
    return lectures.filter(
      (l) =>
        l.title.toLowerCase().includes(normalized) ||
        l.subject.toLowerCase().includes(normalized) ||
        l.summary.toLowerCase().includes(normalized) ||
        l.segments.some((s) => s.text.toLowerCase().includes(normalized))
    );
  }, [lectures, query]);

  const activeLecture = useMemo(
    () =>
      filteredLectures.find((l) => l.id === selectedId) ??
      filteredLectures[0] ??
      null,
    [filteredLectures, selectedId]
  );

  async function copyNotes(lecture: Lecture) {
    const text = [
      `# ${lecture.title} (${lecture.subject})`,
      "",
      "## Executive Summary",
      lecture.summary,
      "",
      "## Key Takeaways",
      ...lecture.keyTakeaways.map((item) => `- ${item}`),
      "",
      "## Detailed Sections",
      ...lecture.segments.map(
        (seg) => `### ${seg.label} (${seg.reference})\n${seg.text}`
      ),
    ].join("\n");

    try {
      await navigator.clipboard.writeText(text);
      setCopiedId(lecture.id);
      setTimeout(() => setCopiedId(null), 2000);
    } catch {
      // Ignore clipboard failures in restricted environments.
    }
  }

  return (
    <div className="space-y-6">
      <div className="flex flex-col gap-4 sm:flex-row sm:items-center sm:justify-between">
        <div>
          <h1 className="text-3xl font-bold text-foreground">AI Study Notes</h1>
          <p className="mt-1.5 text-muted-foreground">
            Browse generated lecture summaries, key takeaways, and extracted section notes.
          </p>
        </div>

        <Button
          render={<Link href="/lectures/upload" />}
          nativeButton={false}
          className="h-10 rounded-xl px-4 text-sm font-semibold"
        >
          <Upload size={16} />
          New Lecture Notes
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
        <div className="grid gap-6 lg:grid-cols-4">
          <Skeleton className="h-96 rounded-2xl lg:col-span-1" />
          <Skeleton className="h-96 rounded-2xl lg:col-span-3" />
        </div>
      ) : lectures.length === 0 ? (
        <Card className="rounded-2xl py-12 text-center shadow-sm">
          <CardContent className="space-y-3 px-6">
            <div className="mx-auto flex h-12 w-12 items-center justify-center rounded-xl bg-primary/10 text-primary">
              <NotebookPen size={22} />
            </div>
            <h2 className="text-lg font-semibold text-foreground">
              No study notes yet
            </h2>
            <p className="mx-auto max-w-md text-sm text-muted-foreground">
              Upload a lecture document or recording to automatically generate structured summaries and section notes.
            </p>
            <Button
              render={<Link href="/lectures/upload" />}
              nativeButton={false}
              size="sm"
            >
              <Upload size={15} />
              Upload Lecture
            </Button>
          </CardContent>
        </Card>
      ) : (
        <div className="grid gap-6 lg:grid-cols-4">
          <Card className="h-fit rounded-2xl py-4 shadow-sm lg:col-span-1">
            <CardHeader className="space-y-3 px-4">
              <CardTitle className="text-sm font-semibold">
                Lecture Notebooks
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
              {filteredLectures.length === 0 ? (
                <p className="px-2 py-4 text-center text-xs text-muted-foreground">
                  No matching notes.
                </p>
              ) : (
                filteredLectures.map((lecture) => {
                  const active = activeLecture?.id === lecture.id;
                  return (
                    <button
                      key={lecture.id}
                      type="button"
                      onClick={() => setSelectedId(lecture.id)}
                      className={`w-full rounded-xl px-3 py-2.5 text-left transition ${
                        active
                          ? "bg-primary text-primary-foreground"
                          : "hover:bg-muted"
                      }`}
                    >
                      <p className="truncate text-sm font-medium">
                        {lecture.title}
                      </p>
                      <p
                        className={`mt-0.5 truncate text-xs ${
                          active
                            ? "text-primary-foreground/80"
                            : "text-muted-foreground"
                        }`}
                      >
                        {lecture.subject} · {lecture.segments.length} sections
                      </p>
                    </button>
                  );
                })
              )}
            </CardContent>
          </Card>

          <div className="space-y-5 lg:col-span-3">
            {activeLecture && (
              <Card className="rounded-2xl py-6 shadow-sm">
                <CardHeader className="flex flex-col gap-3 border-b border-border px-6 pb-5 sm:flex-row sm:items-start sm:justify-between">
                  <div className="space-y-1.5">
                    <div className="flex flex-wrap items-center gap-2">
                      <Badge variant="secondary">{activeLecture.subject}</Badge>
                      <Badge variant="outline" className="uppercase">
                        {activeLecture.sourceType}
                      </Badge>
                    </div>
                    <CardTitle className="text-2xl font-bold">
                      {activeLecture.title}
                    </CardTitle>
                    <CardDescription>
                      {activeLecture.duration} · {activeLecture.segments.length} extracted sections
                    </CardDescription>
                  </div>

                  <div className="flex flex-wrap gap-2">
                    <Button
                      type="button"
                      variant="outline"
                      size="sm"
                      onClick={() => void copyNotes(activeLecture)}
                    >
                      {copiedId === activeLecture.id ? (
                        <Check size={14} />
                      ) : (
                        <Copy size={14} />
                      )}
                      {copiedId === activeLecture.id ? "Copied" : "Copy Notes"}
                    </Button>
                    <Button
                      render={<Link href={`/lectures/${activeLecture.id}`} />}
                      nativeButton={false}
                      size="sm"
                    >
                      Open Session
                      <ArrowRight size={14} />
                    </Button>
                  </div>
                </CardHeader>

                <CardContent className="space-y-6 px-6 pt-5">
                  <div>
                    <h2 className="text-sm font-semibold uppercase tracking-wide text-muted-foreground">
                      Executive Summary
                    </h2>
                    <p className="mt-2 leading-7 text-foreground/90">
                      {activeLecture.summary}
                    </p>
                  </div>

                  {activeLecture.keyTakeaways.length > 0 && (
                    <div>
                      <h2 className="text-sm font-semibold uppercase tracking-wide text-muted-foreground">
                        Key Takeaways
                      </h2>
                      <ul className="mt-3 space-y-2">
                        {activeLecture.keyTakeaways.map((point, index) => (
                          <li
                            key={`${activeLecture.id}-tk-${index}`}
                            className="flex items-start gap-3 rounded-xl border border-border bg-muted/25 p-3.5 text-sm leading-6"
                          >
                            <span className="flex h-6 w-6 shrink-0 items-center justify-center rounded-full bg-primary/10 text-xs font-semibold text-primary">
                              {index + 1}
                            </span>
                            <span>{point}</span>
                          </li>
                        ))}
                      </ul>
                    </div>
                  )}

                  {activeLecture.segments.length > 0 && (
                    <div>
                      <h2 className="text-sm font-semibold uppercase tracking-wide text-muted-foreground">
                        Section Breakdown
                      </h2>
                      <div className="mt-3 space-y-3">
                        {activeLecture.segments.map((seg) => (
                          <div
                            key={seg.id}
                            className="rounded-xl border border-border bg-muted/20 p-4"
                          >
                            <div className="flex flex-wrap items-center justify-between gap-2">
                              <h3 className="font-semibold text-foreground">
                                {seg.label}
                              </h3>
                              <Badge variant="secondary">{seg.reference}</Badge>
                            </div>
                            <p className="mt-2 text-sm leading-6 text-muted-foreground">
                              {seg.text}
                            </p>
                          </div>
                        ))}
                      </div>
                    </div>
                  )}
                </CardContent>
              </Card>
            )}
          </div>
        </div>
      )}
    </div>
  );
}
