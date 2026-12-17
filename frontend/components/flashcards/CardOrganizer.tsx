"use client";

import { useMemo, useState } from "react";
import { Button } from "@/components/ui/button";
import { Dialog, DialogContent, DialogDescription, DialogHeader, DialogTitle } from "@/components/ui/dialog";
import { Input } from "@/components/ui/input";
import { extractApiErrorMessage } from "@/lib/api-client";
import { pendingReviews } from "@/lib/offline-reviews";
import { mergeFlashcards, organizeFlashcards } from "@/lib/services/study-service";
import type { Flashcard } from "@/types/study";

const normalize = (text: string) => text.trim().toLowerCase().replace(/\s+/g, " ");

export default function CardOrganizer({ cards, decks, close, onSaved }: {
  cards: Flashcard[];
  decks: string[];
  close: () => void;
  onSaved: (saved: Flashcard[], destination?: string, removed?: string[]) => void;
}) {
  const [search, setSearch] = useState("");
  const [duplicate, setDuplicate] = useState(false);
  const [selected, setSelected] = useState<string[]>([]);
  const [destination, setDestination] = useState("");
  const [keep, setKeep] = useState("");
  const [error, setError] = useState("");
  const [busy, setBusy] = useState(false);
  const matches = useMemo(() => {
    const counts = new Map<string, number>();
    for (const card of cards) {
      const key = normalize(card.front);
      counts.set(key, (counts.get(key) ?? 0) + 1);
    }
    const term = normalize(search);
    const filtered = cards.filter(card =>
      (!duplicate || (counts.get(normalize(card.front)) ?? 0) > 1) &&
      normalize([card.front, card.back, card.topic, card.deck, card.lectureTitle].join(" ")).includes(term)
    );
    if (duplicate) filtered.sort((a,b) => normalize(a.front).localeCompare(normalize(b.front)));
    return filtered;
  }, [cards, duplicate, search]);
  const chosen = matches.filter(card => selected.includes(card.id));
  const target = destination.trim();

  async function apply(action: "move" | "suspend" | "resume" | "merge") {
    if (busy || !chosen.length) return;
    setBusy(true);
    try {
      if (!navigator.onLine || pendingReviews().length) {
        setError("Go online and sync pending ratings before organizing cards.");
        return;
      }
      if (action === "merge") {
        if (!chosen.some(card => card.id === keep) ||
          !window.confirm(`Keep the chosen schedule and merge the history and bookmarks of ${chosen.length} cards? The other copies will be removed permanently.`)) return;
        const saved = await mergeFlashcards(chosen, keep);
        onSaved([saved], undefined, chosen.filter(card => card.id !== keep).map(card => card.id));
        return;
      }
      const name = action === "move" ? target : undefined;
      onSaved(await organizeFlashcards(chosen, action, name), name);
    } catch (err) {
      setError(extractApiErrorMessage(err).message);
    } finally {
      setBusy(false);
    }
  }

  return (
    <Dialog open onOpenChange={open => { if (!open && !busy) close(); }}>
      <DialogContent className="max-h-[90dvh] overflow-y-auto sm:max-w-2xl">
        <DialogHeader>
          <DialogTitle>Organize cards</DialogTitle>
          <DialogDescription>
            Includes suspended cards in the selected lecture and deck. Select all to rename a deck or
            move cards into an existing one. Review dates and history stay with each card.
          </DialogDescription>
        </DialogHeader>
        <fieldset disabled={busy} className="min-w-0 space-y-3">
          <Input type="search" aria-label="Filter cards to organize" placeholder="Search questions, answers, topics or decks"
            value={search} onChange={event => { setSearch(event.target.value); setSelected([]); }} />
          <label className="flex items-center gap-2">
            <input type="checkbox" checked={duplicate} onChange={event => {
              setDuplicate(event.target.checked);
              setSelected([]);
            }} />
            Only repeated prompts
          </label>
          <div className="flex flex-wrap items-center justify-between gap-2">
            <span role="status">{chosen.length} of {matches.length} selected</span>
            <Button variant="outline" size="sm" disabled={!matches.length}
              onClick={() => setSelected(chosen.length ? [] : matches.slice(0, 500).map(card => card.id))}>
              {chosen.length ? "Clear selection" : matches.length > 500 ? "Select first 500" : "Select all"}
            </Button>
          </div>
          <div className="max-h-[32dvh] divide-y overflow-auto rounded-lg border">
            {!matches.length && <p className="p-4">No matching cards in this selection.</p>}
            {matches.map(card => (
              <label key={card.id} className="flex cursor-pointer items-start gap-3 p-3 hover:bg-muted">
                <input className="mt-1" type="checkbox" checked={selected.includes(card.id)}
                  disabled={!selected.includes(card.id) && chosen.length >= 500}
                  onChange={e => setSelected(e.target.checked
                    ? [...selected, card.id] : selected.filter(id => id !== card.id))} />
                <span className="min-w-0 wrap-anywhere">
                  <strong className="block">{card.front}</strong>
                  <span className="block">{card.back}</span>
                  <span className="text-xs text-muted-foreground">
                    {card.lectureTitle} · {card.deck} · {card.suspended ? "Suspended" : card.nextReviewLabel}
                  </span>
                </span>
              </label>
            ))}
          </div>
          {duplicate && chosen.length > 1 && <div className="space-y-2 rounded-lg border p-3">
            <p>Merge identical copies from the same lecture and source. Keep one schedule and combine their recorded reviews and bookmarks.</p>
            <select className="h-10 w-full rounded-lg border bg-background px-2" aria-label="Schedule to keep"
              value={chosen.some(c => c.id === keep) ? keep : ""} onChange={event => setKeep(event.target.value)}>
              <option value="">Choose the copy to keep</option>
              {chosen.map(c => <option key={c.id} value={c.id}>
                {c.deck} · {c.suspended ? "Suspended" : c.nextReviewLabel} · {c.repetitions ?? 0} repetitions · #{c.id}
              </option>)}
            </select>
            <Button disabled={!chosen.some(c => c.id === keep)} onClick={() => void apply("merge")}>Merge identical cards</Button>
          </div>}
          <div className="flex flex-wrap gap-2">
            <Input aria-label="Destination deck" className="min-w-32 flex-1" list="deck-choices"
              placeholder="New or existing deck" maxLength={100} value={destination}
              onChange={e => setDestination(e.target.value)} />
            <datalist id="deck-choices">{decks.map(name => <option key={name} value={name} />)}</datalist>
            <Button disabled={!target || !chosen.some(card => card.deck !== target)}
              onClick={() => void apply("move")}>Move selected</Button>
          </div>
          <div className="flex flex-wrap gap-2">
            <Button variant="outline" disabled={!chosen.some(card => !card.suspended)}
              onClick={() => void apply("suspend")}>Suspend selected</Button>
            <Button variant="outline" disabled={!chosen.some(card => card.suspended)}
              onClick={() => void apply("resume")}>Resume selected</Button>
          </div>
        </fieldset>
        {error && <p role="alert">{error}</p>}
        {busy && <p role="status">Saving cards…</p>}
      </DialogContent>
    </Dialog>
  );
}
