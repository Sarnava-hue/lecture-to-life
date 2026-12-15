"use client";

import { useEffect, useMemo, useState } from "react";
import Link from "next/link";
import {
  AlertCircle,
  ArrowRight,
  Download,
  Network,
  RefreshCw,
  Upload,
} from "lucide-react";
import { positionedNodes } from "@/lib/map-layout";
import ConceptMap from "@/components/lectures/ConceptMap";
import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import {
  Card,
  CardContent,
  CardDescription,
  CardHeader,
  CardTitle,
} from "@/components/ui/card";
import { Skeleton } from "@/components/ui/skeleton";
import { extractApiErrorMessage } from "@/lib/api-client";
import { fetchLectureById, fetchLectures, regenerateMindMap } from "@/lib/services/study-service";
import type { Lecture } from "@/types/study";

export default function MindMapsPage() {
  const [lectures, setLectures] = useState<Lecture[]>([]);
  const [selectedId, setSelectedId] = useState("");
  const [loading, setLoading] = useState(true);
  const [regenerating, setRegenerating] = useState(false);
  const [error, setError] = useState("");

  useEffect(() => {
    let cancelled = false;
    void fetchLectures()
      .then((data) => {
        if (cancelled) {
          return;
        }
        setLectures(data);
        const urlLectureId =
          typeof window !== "undefined"
            ? new URLSearchParams(window.location.search).get("lectureId")
            : null;
        const initial =
          (urlLectureId && data.find((l) => l.id === urlLectureId)?.id) ||
          data.find((l) => l.conceptNodes.length > 0)?.id ||
          data[0]?.id ||
          "";
        setSelectedId(initial);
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

  const activeLecture = useMemo(
    () => lectures.find((l) => l.id === selectedId) ?? lectures[0] ?? null,
    [lectures, selectedId]
  );

  useEffect(() => {
    if (!selectedId) return;
    let active = true;
    void fetchLectureById(selectedId).then(detail => {
      if (active && detail) setLectures(rows => rows.map(row => row.id === detail.id ? detail : row));
    }).catch(error => { if (active) setError(extractApiErrorMessage(error).message); });
    return () => { active = false; };
  }, [selectedId]);

  async function handleRegenerateMap() {
    if (!activeLecture || regenerating) {
      return;
    }
    setRegenerating(true);
    setError("");
    try {
      const updated = await regenerateMindMap(activeLecture.id);
      setLectures((prev) =>
        prev.map((item) => (item.id === updated.id ? updated : item))
      );
    } catch (err) {
      setError(extractApiErrorMessage(err).message);
    } finally {
      setRegenerating(false);
    }
  }

  function handleExportJson() {
    if (!activeLecture) {
      return;
    }
    const payload = JSON.stringify(
      {
        lectureId: activeLecture.id,
        title: activeLecture.title,
        subject: activeLecture.subject,
        nodes: positionedNodes(activeLecture),
        edges: activeLecture.conceptEdges,
      },
      null,
      2
    );
    const blob = new Blob([payload], { type: "application/json" });
    const url = URL.createObjectURL(blob);
    const a = document.createElement("a");
    a.href = url;
    a.download = `mind-map-${activeLecture.id}.json`;
    document.body.appendChild(a);
    a.click();
    a.remove();
    URL.revokeObjectURL(url);
  }

  return (
    <div className="space-y-6">
      <div className="flex flex-col gap-4 sm:flex-row sm:items-center sm:justify-between">
        <div>
          <h1 className="text-3xl font-bold text-foreground">Mind Maps</h1>
          <p className="mt-1.5 text-muted-foreground">
            Explore, regenerate, and export interactive concept hierarchies generated from your lectures.
          </p>
        </div>

        <Button
          render={<Link href="/lectures/upload" />}
          nativeButton={false}
          className="h-10 rounded-xl px-4 text-sm font-semibold"
        >
          <Upload size={16} />
          Upload Lecture for Map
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
        <Skeleton className="h-[520px] w-full rounded-2xl" />
      ) : lectures.length === 0 ? (
        <Card className="rounded-2xl py-12 text-center shadow-sm">
          <CardContent className="space-y-3 px-6">
            <div className="mx-auto flex h-12 w-12 items-center justify-center rounded-xl bg-primary/10 text-primary">
              <Network size={22} />
            </div>
            <h2 className="text-lg font-semibold text-foreground">
              No mind maps generated yet
            </h2>
            <p className="mx-auto max-w-md text-sm text-muted-foreground">
              Upload a lecture with Concept Map enabled to inspect visual knowledge graphs here.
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
        <Card className="rounded-2xl py-5 shadow-sm">
          <CardHeader className="flex flex-col gap-4 px-5 sm:flex-row sm:items-center sm:justify-between">
            <div>
              <div className="flex flex-wrap items-center gap-2">
                <CardTitle className="text-lg font-semibold">
                  {activeLecture?.title}
                </CardTitle>
                {activeLecture && (
                  <Badge variant="secondary">
                    {activeLecture.conceptNodes.length} nodes ·{" "}
                    {activeLecture.conceptEdges.length} links
                  </Badge>
                )}
              </div>
              <CardDescription className="mt-1">
                Drag nodes, scroll to zoom, pan across connected concepts, or regenerate graph links.
              </CardDescription>
            </div>

            <div className="flex flex-wrap items-center gap-2">
              <select
                aria-label="Select lecture mind map"
                value={activeLecture?.id ?? ""}
                onChange={(event) => setSelectedId(event.target.value)}
                className="h-9 rounded-lg border border-border bg-background px-3 text-sm text-foreground outline-none focus:ring-2 focus:ring-ring"
              >
                {lectures.map((lecture) => (
                  <option key={lecture.id} value={lecture.id}>
                    {lecture.title}
                  </option>
                ))}
              </select>

              {activeLecture && (
                <>
                  <Button
                    type="button"
                    variant="outline"
                    size="sm"
                    disabled={regenerating || activeLecture.status !== "ready"}
                    onClick={() => void handleRegenerateMap()}
                  >
                    <RefreshCw
                      size={14}
                      className={regenerating ? "animate-spin" : ""}
                    />
                    Regenerate Map
                  </Button>
                  <Button
                    type="button"
                    variant="outline"
                    size="sm"
                    onClick={handleExportJson}
                  >
                    <Download size={14} />
                    Export JSON
                  </Button>
                  <Button
                    render={<Link href={`/lectures/${activeLecture.id}`} />}
                    nativeButton={false}
                    variant="outline"
                    size="sm"
                  >
                    Open Lecture
                    <ArrowRight size={14} />
                  </Button>
                </>
              )}
            </div>
          </CardHeader>

          <CardContent className="px-5">
            <ConceptMap
              key={`${activeLecture?.id}-${activeLecture?.sourceRevision}-${activeLecture?.conceptNodes.length}`}
              lecture={activeLecture ?? undefined}
              nodesData={activeLecture?.conceptNodes ?? []}
              edgesData={activeLecture?.conceptEdges ?? []}
              heightClassName="h-[520px]"
            />
          </CardContent>
        </Card>
      )}
    </div>
  );
}
