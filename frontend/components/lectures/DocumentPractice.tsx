"use client";

import { useEffect, useState } from "react";
import { apiClient, extractApiErrorMessage } from "@/lib/api-client";
import { Button } from "@/components/ui/button";
import type { DiagramMask, Lecture } from "@/types/study";
import DiagramPractice from "./DiagramPractice";

type Panel = { number: number; title: string; masks: DiagramMask[] };

export default function DocumentPractice({ lecture }: { lecture: Lecture }) {
  const root = `/api/v1/lectures/${lecture.id}/diagram/panels`;
  const [panels, setPanels] = useState<Panel[]>();
  const [index, setIndex] = useState(0);
  const [picture, setPicture] = useState<{number: number; url: string}>();
  const [error, setError] = useState("");
  const [retry, setRetry] = useState(0);
  const current = panels?.[index];
  const number = current?.number;

  useEffect(() => {
    const controller = new AbortController();
    const { signal } = controller;
    let url = "";
    async function load() {
      try {
        if (number === undefined) {
          const { data } = await apiClient.get<Panel[]>(root, { signal });
          if (!signal.aborted) {
            setPanels(data);
            setIndex(Math.max(0, data.findIndex(p => p.masks.length > 0)));
          }
          return;
        }
        const { data } = await apiClient.get<Blob>(root + "/" + number, { responseType: "blob", signal });
        if (signal.aborted) return;
        url = URL.createObjectURL(data);
        setPicture({ number, url });
      } catch (err) {
        if (!signal.aborted) setError(extractApiErrorMessage(err).message);
      }
    }
    void load();
    return () => {
      controller.abort();
      if (url) URL.revokeObjectURL(url);
    };
  }, [root, number, retry]);

  function select(next: number) {
    setPicture(undefined);
    setError("");
    setIndex(next);
  }

  return <section aria-label="Document figures" className="space-y-3">
    {panels?.length === 0 && <p>No embedded PNG or JPEG figures found. Export slides as a PDF to practice with complete pages.</p>}
    {panels && current && <div className="flex flex-wrap items-center gap-2">
      <Button variant="outline" size="sm" disabled={index === 0} onClick={() => select(index - 1)}>Previous</Button>
      <select aria-label="Practice page or figure" value={index} className="max-w-full rounded-lg border bg-background p-2"
        onChange={e => select(Number(e.target.value))}>
        {panels.map((item, i) => <option key={item.number} value={i}>
          {item.title}{item.masks.length ? " · " + item.masks.length + " saved" : ""}
        </option>)}
      </select>
      <Button variant="outline" size="sm" disabled={index + 1 >= panels.length} onClick={() => select(index + 1)}>Next</Button>
    </div>}
    {error ? <div role="alert">{error} <Button variant="outline" size="sm" onClick={() => {
      setError("");
      setRetry(n => n + 1);
    }}>Retry</Button></div> : current && picture?.number === current.number ?
      <DiagramPractice key={current.number} panel={current.number} src={picture.url}
        lecture={{ ...lecture, title: lecture.title + " · " + current.title, diagramMasks: current.masks }}
        onSaved={masks => setPanels(items => items?.map(p => p.number === current.number ? {...p, masks} : p))} />
      : panels?.length !== 0 && <p role="status">Loading practice image…</p>}
  </section>;
}
