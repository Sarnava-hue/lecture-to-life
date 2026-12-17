"use client";

import { useEffect, useState } from "react";
import { Button } from "@/components/ui/button";
import { apiClient, dispatchWorkspaceEvent, extractApiErrorMessage } from "@/lib/api-client";
import type { Lecture } from "@/types/study";

interface Proposal {
  jobId: number;
  expectedUpdate: string;
  sourceChanged: boolean;
  segments: Lecture["segments"];
  summary: string | null;
  takeaways: string[];
  concepts: string[];
  cards: {index: number; front: string; back: string; source: string; duplicate: boolean}[];
  questions: string[];
}

export default function StudyUpdate({ lecture, reload }: {
  lecture: Lecture;
  reload: () => Promise<void>;
}) {
  const path = `/api/v1/lectures/${lecture.id}/proposal`;
  const [draft, setDraft] = useState<Proposal>();
  const [error, setError] = useState("");
  const [busy, setBusy] = useState(false);

  useEffect(() => {
    const controller = new AbortController();
    void apiClient.get<Proposal>(path, { signal: controller.signal })
      .then(result => { if (!controller.signal.aborted) setDraft(result.data); })
      .catch(err => { if (!controller.signal.aborted) setError(extractApiErrorMessage(err).message); });
    return () => controller.abort();
  }, [path]);

  async function resolve(form: HTMLFormElement, discard: boolean) {
    if (!draft || busy) return;
    if (discard && !window.confirm("Discard the proposed changes and keep the published lecture?")) return;
    const selected = new FormData(form);
    setBusy(true);
    setError("");
    try {
      await apiClient.post(path, {
        jobId: draft.jobId, expectedUpdate: draft.expectedUpdate, discard,
        summary: selected.has("summary"), conceptMap: selected.has("map"),
        note: selected.has("note"), quiz: selected.has("quiz"),
        cards: selected.getAll("card").map(Number),
      });
      dispatchWorkspaceEvent("lectures:updated");
      dispatchWorkspaceEvent("study:updated");
      await reload();
    } catch (err) {
      setError(extractApiErrorMessage(err).message);
    } finally { setBusy(false); }
  }

  return <section className="space-y-3 rounded-xl border border-primary/40 bg-card p-4 text-sm" aria-label="Review study update">
    <h2 className="text-lg font-semibold">Review your study update</h2>
    {error && <p role="alert">{error} <Button variant="outline" onClick={() => window.location.reload()}>Reload lecture</Button></p>}
    {!draft && !error && <p role="status">Loading proposed changes…</p>}
    {draft && <form className="space-y-4" onSubmit={event => {
      event.preventDefault();
      void resolve(event.currentTarget, false);
    }}>
      <p>{draft.sourceChanged
        ? "Publishing updates the transcript and its search index. The current text will remain in version history."
        : "The transcript is unchanged."} Existing notes, cards, reviews and quiz attempts stay saved.</p>
      {draft.sourceChanged && <details>
        <summary className="cursor-pointer font-medium">Compare transcripts</summary>
        <div className="mt-2 grid gap-3 md:grid-cols-2">
          {[lecture.segments, draft.segments].map((items, i) =>
            <div key={i} className="min-w-0"><strong>{i ? "Proposed" : "Current"}</strong>
              <p className="max-h-60 overflow-auto whitespace-pre-wrap wrap-anywhere">{items.map(s => s.reference + " · " + s.text).join("\n\n")}</p>
            </div>)}
        </div>
      </details>}
      <fieldset disabled={busy} className="min-w-0 space-y-3">
        <legend className="mb-2 font-medium">Choose what to publish</legend>
        {draft.summary && <>
          <label className="block"><input type="checkbox" name="summary" defaultChecked /> Replace the summary and takeaways</label>
          <div className="grid gap-3 md:grid-cols-2">
            {[lecture.summary, draft.summary].map((text,i) => <div key={i} className="max-h-48 overflow-auto rounded-lg bg-muted/50 p-3 wrap-anywhere">
              <strong>{i ? "Proposed" : "Current"}</strong>
              <p>{text}</p>
              <ul className="list-inside list-disc">{(i ? draft.takeaways : lecture.keyTakeaways).map((point,n) => <li key={n}>{point}</li>)}</ul>
            </div>)}
          </div>
          <label className="block"><input type="checkbox" name="note" /> Create a separate notebook from the proposed summary</label>
        </>}
        {!!draft.concepts.length && <label className="block wrap-anywhere">
          <input type="checkbox" name="map" defaultChecked /> Replace the concept map
          <span className="block text-muted-foreground">{draft.concepts.join(" · ")}</span>
        </label>}
        {!!draft.questions.length && <div>
          <label><input type="checkbox" name="quiz" /> Add a separate quiz with {draft.questions.length} questions</label>
          <ol className="ml-6 max-h-36 list-decimal overflow-auto text-muted-foreground">{draft.questions.map((q,i) => <li key={i}>{q}</li>)}</ol>
        </div>}
        {!!draft.cards.length && <details>
          <summary className="cursor-pointer font-medium">Add individual flashcards ({draft.cards.length})</summary>
          <div className="max-h-60 divide-y overflow-auto">
            {draft.cards.map(c => <label key={c.index} className="block py-2 wrap-anywhere">
              <input type="checkbox" name="card" value={c.index} disabled={c.duplicate} /> {c.front}
              <span className="block pl-4 text-muted-foreground">{c.back} · {c.source} {c.duplicate && "(Already saved)"}</span>
            </label>)}
          </div>
        </details>}
        <div className="flex flex-wrap gap-2">
          <Button type="submit">Publish selected changes</Button>
          <Button type="button" variant="outline" onClick={event => void resolve(event.currentTarget.form!, true)}>Discard draft</Button>
        </div>
      </fieldset>
    </form>}
  </section>;
}
