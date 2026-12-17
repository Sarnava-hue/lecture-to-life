"use client";

import { useEffect, useState } from "react";
import { Button } from "@/components/ui/button";
import { apiClient, extractApiErrorMessage } from "@/lib/api-client";

interface Review {
  id: number;
  cardId: string;
  front: string;
  lecture: string;
  rating: string | null;
  reviewedAt: string;
  intervalDays: number | null;
  merged: boolean;
}

export default function ReviewHistory() {
  const [open, setOpen] = useState(false);
  const [before, setBefore] = useState<number>();
  const [next, setNext] = useState<number | null>(null);
  const [rows, setRows] = useState<Review[]>([]);
  const [generation, setGeneration] = useState(0);
  const [error, setError] = useState("");
  const [busy, setBusy] = useState(false);

  function refresh() {
    setBefore(undefined);
    setGeneration(n => n + 1);
  }

  useEffect(() => {
    if (!open) return;
    const controller = new AbortController();
    const {signal} = controller;
    const reload = () => refresh();
    window.addEventListener("focus", reload);
    window.addEventListener("study:updated", reload);
    window.addEventListener("online", reload);
    void Promise.resolve().then(async () => {
      if (signal.aborted) return;
      setBusy(true);
      setError("");
      try {
        const {data} = await apiClient.get<{items:Review[]; before:number | null}>(
          "/api/v1/flashcards/reviews/history", {params:{before}, signal}
        );
        if (!signal.aborted) {
          setRows(prev => before ? [...prev, ...data.items] : data.items);
          setNext(data.before);
        }
      } catch (err) {
        if (!signal.aborted) setError(extractApiErrorMessage(err).message);
      } finally {
        if (!signal.aborted) setBusy(false);
      }
    });
    return () => {
      controller.abort();
      window.removeEventListener("focus", reload);
      window.removeEventListener("study:updated", reload);
      window.removeEventListener("online", reload);
    };
  }, [open, generation, before]);

  return <details className="rounded-xl border bg-card p-3 text-sm" onToggle={event => {
    setOpen(event.currentTarget.open);
    if (event.currentTarget.open) refresh();
  }}>
    <summary className="cursor-pointer font-medium">Review history across devices</summary>
    <div className="my-2 flex flex-wrap items-center justify-between gap-2">
      <p>Latest sync first. Times show when you rated each card. Older entries may lack a rating.</p>
      <Button size="sm" variant="outline" disabled={busy} onClick={refresh}>Refresh history</Button>
    </div>
    {error && <p role="alert">{error}</p>}
    {busy && <p role="status">Loading reviews…</p>}
    {!busy && !error && !rows.length && <p>No saved reviews yet.</p>}
    <ol className="max-h-72 divide-y overflow-auto">
      {rows.map(row => <li key={row.id} className="space-y-1 py-2 wrap-anywhere">
        <p className="font-medium">{row.front}</p>
        <p>{row.lecture} · {row.rating ?? "Earlier review"} · {new Date(row.reviewedAt).toLocaleString()}
          {row.rating && (row.intervalDays === null ? " · History only" :
            row.intervalDays === 0 ? " · 10 minutes" : row.intervalDays === 1 ? " · 1 day" : ` · ${row.intervalDays} days`)}
          {row.merged && " · Merged copy"}
        </p>
      </li>)}
    </ol>
    {next && <Button size="sm" variant="outline" disabled={busy} onClick={() => setBefore(next)}>Older reviews</Button>}
  </details>;
}
