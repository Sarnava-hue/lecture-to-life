"use client";

import { downloadDeck } from "@/lib/deck-export";
import CardOrganizer from "./CardOrganizer";

import {pendingReviews,queuedRatings,queueReview,syncReviews,type PendingReview} from "@/lib/offline-reviews";
import ReviewHistory from "./ReviewHistory";
import { useCallback, useEffect, useMemo, useRef, useState, type FormEvent } from "react";
import {
  Bookmark,
  Check,
  CheckCircle2,
  ChevronLeft,
  ChevronRight,
  Eye,
  Lightbulb,
  Loader2,
  Plus,
  RotateCcw,
  Shuffle,
  Sparkles,
  Wand2,
} from "lucide-react";
import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import {
  Card,
  CardContent,
  CardDescription,
  CardHeader,
} from "@/components/ui/card";
import {
  Dialog,
  DialogContent,
  DialogDescription,
  DialogFooter,
  DialogHeader,
  DialogTitle,
} from "@/components/ui/dialog";
import { Input } from "@/components/ui/input";
import { Progress } from "@/components/ui/progress";
import { Textarea } from "@/components/ui/textarea";
import { extractApiErrorMessage, isMockModeEnabled } from "@/lib/api-client";
import { flashcardsData, lecturesData } from "@/lib/mock-data";
import {
  createFlashcard,
  fetchFlashcards,
  fetchLectures,
  generateFlashcards,
  reviewFlashcard,
  updateFlashcard,
  deleteFlashcard,
} from "@/lib/services/study-service";
import type { Flashcard, FlashcardMastery, Lecture } from "@/types/study";

type MasteryFilter = "all" | "due" | "bookmarked" | FlashcardMastery;

const masteryBadgeLabel: Record<FlashcardMastery, string> = {
  new: "New",
  learning: "Learning",
  mastered: "Mastered",
};

const ratingActions: {
  key: string;
  label: string;
  rating: "again" | "hard" | "good" | "easy";
  nextMastery: FlashcardMastery;
  nextReviewLabel: string;
  variant: "destructive" | "outline" | "secondary" | "default";
}[] = [
  {
    key: "1",
    label: "Again",
    rating: "again",
    nextMastery: "learning",
    nextReviewLabel: "In 10 min",
    variant: "destructive",
  },
  {
    key: "2",
    label: "Hard",
    rating: "hard",
    nextMastery: "learning",
    nextReviewLabel: "In 1 day",
    variant: "outline",
  },
  {
    key: "3",
    label: "Good",
    rating: "good",
    nextMastery: "mastered",
    nextReviewLabel: "In 4 days",
    variant: "secondary",
  },
  {
    key: "4",
    label: "Easy",
    rating: "easy",
    nextMastery: "mastered",
    nextReviewLabel: "In 7 days",
    variant: "default",
  },
];

export interface FlashcardStudioProps {
  initialLectureId?: string;
}

export default function FlashcardStudio({
  initialLectureId,
}: FlashcardStudioProps) {
  const mockMode = isMockModeEnabled();

  const [cards, setCards] = useState<Flashcard[]>(() =>
    mockMode ? flashcardsData : []
  );
  const [lectures, setLectures] = useState<Lecture[]>(() =>
    mockMode ? lecturesData : []
  );
  const [loading, setLoading] = useState(!mockMode);
  const [loadError, setLoadError] = useState("");

  const [lectureFilter, setLectureFilter] = useState<string>(() => {
    if (!initialLectureId) {
      return "all";
    }
    if (mockMode) {
      return lecturesData.some((l) => l.id === initialLectureId)
        ? initialLectureId
        : "all";
    }
    return initialLectureId;
  });
  const [masteryFilter, setMasteryFilter] = useState<MasteryFilter>(() =>
    typeof window !== "undefined" && new URLSearchParams(location.search).has("due") ? "due" : "all"
  );
  const [currentIndex, setCurrentIndex] = useState(0);
  const [isFlipped, setIsFlipped] = useState(false);
  const [showHint, setShowHint] = useState(false);
  const reviewed = useRef(new Set<string>());
  const [editing, setEditing] = useState<Flashcard | null>(null);
  const [organizing, setOrganizing] = useState(false);
  const [reviewedCount, setReviewedCount] = useState(0);
  const [sessionDone, setSessionDone] = useState(false);

  const [addOpen, setAddOpen] = useState(false);
  const [newLectureId, setNewLectureId] = useState(() =>
    mockMode ? (lecturesData[0]?.id ?? "1") : ""
  );
  const [newFront, setNewFront] = useState("");
  const [newBack, setNewBack] = useState("");
  const [newHint, setNewHint] = useState("");
  const [newTopic, setNewTopic] = useState("");
  const [newDifficulty, setNewDifficulty] = useState("Medium");
  const [submittingCard, setSubmittingCard] = useState(false);
  const [formError, setFormError] = useState("");

  const [genOpen, setGenOpen] = useState(false);
  const [genLectureId, setGenLectureId] = useState(() =>
    mockMode ? (lecturesData[0]?.id ?? "1") : ""
  );
  const [genTopic, setGenTopic] = useState("");
  const [genDifficulty, setGenDifficulty] = useState("Medium");
  const [genCount, setGenCount] = useState(5);
  const [generatingCards, setGeneratingCards] = useState(false);

  useEffect(() => {
    if (mockMode) {
      return;
    }

    let cancelled = false;
    void Promise.all([fetchFlashcards(), fetchLectures()])
      .then(([loadedCards, loadedLectures]) => {
        if (cancelled) {
          return;
        }
        const readyLectures = loadedLectures.filter((l) => l.status === "ready");
        setCards(loadedCards);
        setLectures(readyLectures);
        const firstId = readyLectures[0]?.id || loadedLectures[0]?.id || "";
        setNewLectureId((prev) => prev || firstId);
        setGenLectureId((prev) => prev || firstId);
        setLoadError("");
      })
      .catch((err) => {
        if (!cancelled) {
          setLoadError(extractApiErrorMessage(err).message);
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
  }, [mockMode]);

  const [queue, setQueue] = useState<string[] | null>(null);
  const [reviewSaving, setReviewSaving] = useState(false);
  const savingRef = useRef(false);
  const [deckName,setDeckName]=useState("");
  const [newDeck,setNewDeck]=useState("General");
  const [paused,setPaused]=useState(false);
  const [shortcuts,setShortcuts]=useState(true);
  const [allowOffline,setAllowOffline]=useState(false);
  const [pending,setPending]=useState(0);
  const [conflicts, setConflicts] = useState<PendingReview[]>([]);
  const syncing = useRef(false);
  const [now,setNow]=useState(0);
  const flush=useCallback(async(historyOnlyKey?: string)=>{
    if (syncing.current || !navigator.onLine) return;
    syncing.current = true;
    try {
      const blocked = await syncReviews(saved=>setCards(rows=>rows.map(c=>c.id===saved.id?saved:c)), historyOnlyKey);
      setConflicts(blocked);
      setLoadError("");
    } catch(err){ setLoadError(extractApiErrorMessage(err).message); }
    finally {syncing.current = false; setPending(pendingReviews().length);}
  },[]);
  useEffect(()=>{
    if(mockMode) return;
    const refresh=async()=>{
      setNow(Date.now());
      setPending(pendingReviews().length);
      if (!navigator.onLine || savingRef.current || editing || organizing || loading) return;
      if (pendingReviews().length) await flush();
      if (savingRef.current || syncing.current) return;
      try {
        const updated = await fetchFlashcards();
        if (!savingRef.current) setCards(updated);
      } catch (err) {setLoadError(extractApiErrorMessage(err).message);}
    };
    const timer=window.setInterval(()=>setNow(Date.now()),30000);
    const first=window.setTimeout(()=>{
      setNow(Date.now());
      setPending(pendingReviews().length);
      if (!loading && pendingReviews().length) void flush();
    },0);
    window.addEventListener("focus",refresh);
    window.addEventListener("online",refresh);
    return ()=>{clearTimeout(first);clearInterval(timer);window.removeEventListener("focus",refresh);window.removeEventListener("online",refresh);};
  },[mockMode,flush,loading,editing,organizing]);
  const [cardSearch, setCardSearch] = useState("");
  const deck = useMemo(() => {
    if (queue) {
      const byId = new Map(cards.map(c => [c.id, c]));
      return queue.map(id => byId.get(id)).filter((c): c is Flashcard => Boolean(c));
    }
    return cards.filter((card) => {
      if (Boolean(card.suspended)!==paused || (deckName && (card.deck || "General")!==deckName)) return false;
      if (cardSearch && ![card.front, card.back, card.topic].join(" ").toLowerCase().includes(cardSearch.toLowerCase())) return false;
      const matchesLecture =
        lectureFilter === "all" || card.lectureId === lectureFilter;
      if (!matchesLecture) {
        return false;
      }
      if (masteryFilter === "due") {
        return card.nextReviewAt && now ? Date.parse(card.nextReviewAt)<=now : card.isDue ?? card.mastery !== "mastered";
      }
      if (masteryFilter === "bookmarked") {
        return Boolean(card.isBookmarked);
      }
      return masteryFilter === "all" || card.mastery === masteryFilter;
    });
  }, [cards, lectureFilter, masteryFilter, queue, cardSearch, deckName, paused, now]);

  const safeIndex = deck.length > 0 ? Math.min(currentIndex, deck.length - 1) : 0;
  const currentCard = deck[safeIndex];

  const handleRate = useCallback(
    (
      nextMastery: FlashcardMastery,
      nextReviewLabel: string,
      ratingValue?: "again" | "hard" | "good" | "easy"
    ) => {
      if (!currentCard || currentCard.suspended || savingRef.current) {
        return;
      }

      const resolvedRating =
        ratingValue ??
        (nextReviewLabel === "In 10 min"
          ? "again"
          : nextReviewLabel === "In 1 day"
            ? "hard"
            : nextReviewLabel === "In 4 days"
              ? "good"
              : "easy");

      savingRef.current = true;
      setReviewSaving(true);
      if (!queue) setQueue(deck.map(card => card.id));
      const targetCardId = currentCard.id;
      const previousCard = currentCard;
      const previousIndex = safeIndex;

      setLoadError("");
      setCards((prev) =>
        prev.map((item) =>
          item.id === targetCardId
            ? { ...item, mastery: nextMastery, nextReviewLabel }
            : item
        )
      );
      const alreadyRated = reviewed.current.has(targetCardId);
      reviewed.current.add(targetCardId);
      setReviewedCount(reviewed.current.size);
      setIsFlipped(false);
      setShowHint(false);

      const nextIndex = deck.findIndex((card, i) => i > safeIndex && !reviewed.current.has(card.id));
      const next = nextIndex >= 0 ? nextIndex : deck.findIndex(card => !reviewed.current.has(card.id));
      if (next === -1) {
        setSessionDone(true);
      } else {
        setCurrentIndex(next);
      }

      const payload = {
        taskId: next === -1 ? Number(new URLSearchParams(location.search).get("taskId")) || undefined : undefined,
        eventId:crypto.randomUUID(), expectedUpdate:currentCard.updatedAt, reviewedAt:new Date().toISOString(),
        flashcardId:targetCardId, rating:resolvedRating, nextMastery, nextReviewLabel,
      };
      const save=async()=>{
        if(allowOffline && (!navigator.onLine || queuedRatings().some(r => r.event.flashcardId === targetCardId))){
          queueReview(payload);setPending(pendingReviews().length);return;
        }
        try { return await reviewFlashcard(payload); }
        catch (err) {
          if (!allowOffline || extractApiErrorMessage(err).status !== 0) throw err;
          queueReview(payload);
          setPending(pendingReviews().length);
        }
      };
      void save()
        .then((updated) => {
          if (updated) {
            setCards((prev) =>
              prev.map((item) => (item.id === targetCardId ? updated : item))
            );
          }
        })
        .catch((err) => {
          setCards((prev) =>
            prev.map((item) => (item.id === targetCardId ? previousCard : item))
          );
          if (!alreadyRated) reviewed.current.delete(targetCardId);
          setReviewedCount(reviewed.current.size);
          setSessionDone(false);
          setCurrentIndex(previousIndex);
          setLoadError(extractApiErrorMessage(err).message);
        }).finally(() => {
          savingRef.current = false;
          setReviewSaving(false);
        });
    },
    [currentCard, deck, safeIndex, queue, allowOffline]
  );

  useEffect(() => {
    function handleKeyDown(event: KeyboardEvent) {
      if (!shortcuts || organizing || event.repeat || event.metaKey || event.ctrlKey || addOpen || genOpen || sessionDone || !currentCard) {
        return;
      }

      const target = event.target;
      if (
        target instanceof HTMLInputElement ||
        target instanceof HTMLTextAreaElement ||
        target instanceof HTMLSelectElement ||
        (target instanceof HTMLElement && (target.isContentEditable || Boolean(target.closest("button, a, [role=button]"))))
      ) {
        return;
      }

      if (event.code === "Space") {
        event.preventDefault();
        setIsFlipped((prev) => !prev);
        return;
      }

      const rating = ratingActions.find((item) => item.key === event.key);
      if (rating && isFlipped) {
        event.preventDefault();
        handleRate(rating.nextMastery, rating.nextReviewLabel, rating.rating);
      }
    }

    window.addEventListener("keydown", handleKeyDown);
    return () => window.removeEventListener("keydown", handleKeyDown);
  }, [shortcuts, organizing, addOpen, genOpen, currentCard, handleRate, isFlipped, sessionDone]);

  function resetSession(nextLecture = lectureFilter, nextMastery = masteryFilter) {
    if (savingRef.current) return;
    setQueue(null);
    setLectureFilter(nextLecture);
    setMasteryFilter(nextMastery);
    setCurrentIndex(0);
    setIsFlipped(false);
    setShowHint(false);
    reviewed.current.clear();
    setReviewedCount(0);
    setSessionDone(false);
  }

  function handleShuffleDeck() {
    if (savingRef.current) return;
    reviewed.current.clear();
    setReviewedCount(0);
    setQueue(() => {
      const next = deck.map(c => c.id);
      for (let i = next.length - 1; i > 0; i -= 1) {
        const j = Math.floor(Math.random() * (i + 1));
        [next[i], next[j]] = [next[j], next[i]];
      }
      return next;
    });
    setCurrentIndex(0);
    setIsFlipped(false);
    setShowHint(false);
    setSessionDone(false);
  }

  async function handleToggleFlag(
    card: Flashcard,
    field: "isBookmarked" | "isKnown"
  ) {
    const nextVal = !Boolean(card[field]);
    const prevCard = card;
    setCards((prev) =>
      prev.map((item) =>
        item.id === card.id ? { ...item, [field]: nextVal } : item
      )
    );
    try {
      const updated = await updateFlashcard(card.id, { [field]: nextVal, expectedUpdate: card.updatedAt });
      setCards((prev) =>
        prev.map((item) => (item.id === card.id ? updated : item))
      );
    } catch (err) {
      setCards((prev) =>
        prev.map((item) => (item.id === card.id ? prevCard : item))
      );
      setLoadError(extractApiErrorMessage(err).message);
    }
  }

  async function handleAddCard(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    if (!newFront.trim() || !newBack.trim() || !newLectureId || submittingCard) {
      return;
    }

    setSubmittingCard(true);
    setFormError("");
    try {
      if (editing) {
        const changes = { deck:newDeck, front: newFront.trim(), back: newBack.trim(), hint: newHint.trim(), topic: newTopic.trim(), difficulty: newDifficulty };
        const saved = mockMode ? changes : await updateFlashcard(editing.id, { ...changes, expectedUpdate: editing.updatedAt });
        setCards(list => list.map(card => card.id === editing.id ? {...card, ...saved} : card));
        setEditing(null);
        setAddOpen(false);
        return;
      }
      const created = await createFlashcard({
        deck:newDeck,
        lectureId: newLectureId,
        front: newFront.trim(),
        back: newBack.trim(),
        hint: newHint.trim() || undefined,
        topic: newTopic.trim() || undefined,
        difficulty: newDifficulty,
      });

      setDeckName(created.deck || "");setPaused(false);
      resetSession(newLectureId, 'all');
      setCards((prev) => [created, ...prev]);
      setNewFront("");
      setNewBack("");
      setNewHint("");
      setNewTopic("");
      setAddOpen(false);
      setCurrentIndex(0);
      setSessionDone(false);
      setIsFlipped(false);
    } catch (err) {
      setFormError(extractApiErrorMessage(err).message);
    } finally {
      setSubmittingCard(false);
    }
  }

  async function handleGenerateCards(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    if (!genLectureId || generatingCards) {
      return;
    }
    setGeneratingCards(true);
    setFormError("");
    try {
      const generated = await generateFlashcards({
        deck:newDeck,
        lectureId: genLectureId,
        topic: genTopic.trim() || undefined,
        difficulty: genDifficulty,
        count: genCount,
      });
      reviewed.current.clear();
      setReviewedCount(0);
      setQueue(generated.map(c => c.id));
      setCards((prev) => [...generated, ...prev]);
      setGenTopic("");
      setGenOpen(false);
      setLectureFilter(genLectureId);
      setCurrentIndex(0);
      setSessionDone(false);
      setIsFlipped(false);
    } catch (err) {
      setFormError(extractApiErrorMessage(err).message);
    } finally {
      setGeneratingCards(false);
    }
  }

  const progressPercent =
    deck.length === 0
      ? 0
      : sessionDone
        ? 100
        : Math.round(((safeIndex + (isFlipped ? 0.5 : 0)) / deck.length) * 100);

  return (
    <div className="space-y-6">
      <div className="flex flex-col gap-4 sm:flex-row sm:items-center sm:justify-between">
        <div>
          <h1 className="text-3xl font-bold text-foreground">Flashcards</h1>
          <p className="mt-1.5 text-muted-foreground">
            Reinforce key concepts with active recall, topic tags, and SM-2 spaced repetition.
          </p>
        </div>

        <div className="flex flex-wrap gap-2">
          <Button
            type="button"
            variant="outline"
            disabled={deck.length < 2}
            onClick={handleShuffleDeck}
            className="h-10 rounded-xl px-3.5 text-sm"
          >
            <Shuffle size={15} />
            Shuffle
          </Button>
          <Button
            type="button"
            variant="outline"
            disabled={lectures.length === 0}
            onClick={() => setGenOpen(true)}
            className="h-10 rounded-xl px-3.5 text-sm"
          >
            <Wand2 size={15} />
            Generate Deck
          </Button>
          <Button
            type="button"
            disabled={lectures.length === 0}
            onClick={() => {
                setEditing(null); setNewFront(""); setNewBack(""); setNewTopic(""); setNewHint(""); setAddOpen(true);
              }}
            className="h-10 shrink-0 rounded-xl px-4 text-sm font-semibold"
          >
            <Plus size={17} />
            Add Flashcard
          </Button>
        </div>
      </div>

      <div className="flex flex-col gap-3 lg:flex-row lg:items-center lg:justify-between">
        <div className="flex flex-wrap items-center gap-2">
          <label htmlFor="deck-lecture" className="text-xs font-medium text-muted-foreground">
            Deck:
          </label>
          <select
            id="deck-lecture"
            value={lectureFilter}
            onChange={(event) => resetSession(event.target.value, masteryFilter)}
            className="h-9 rounded-lg border border-border bg-card px-3 text-sm text-foreground outline-none focus:ring-2 focus:ring-ring"
          >
            <option value="all">All Lectures ({cards.length})</option>
            {lectures.map((lecture) => (
              <option key={lecture.id} value={lecture.id}>
                {lecture.title}
              </option>
            ))}
          </select>
        </div>

        <div className="flex flex-wrap gap-2">
          {(
            ["all", "due", "bookmarked", "new", "learning", "mastered"] as MasteryFilter[]
          ).map((filter) => (
            <Button
              key={filter}
              type="button"
              size="sm"
              variant={masteryFilter === filter ? "default" : "outline"}
              onClick={() => resetSession(lectureFilter, filter)}
              className="rounded-full capitalize"
            >
              {filter === "all"
                ? "All Cards"
                : filter === "due"
                  ? "Due Review"
                  : filter === "bookmarked"
                    ? "Bookmarked"
                    : masteryBadgeLabel[filter]}
            </Button>
          ))}
        </div>
      </div>

      <div className="flex flex-wrap gap-2">
        <select aria-label="Named deck" className="h-10 max-w-full rounded-lg border bg-background px-2" value={deckName} onChange={e=>{setDeckName(e.target.value);resetSession();}}>
          <option value="">All named decks</option>
          {Array.from(new Set(cards.map(c=>c.deck || "General"))).map(d=><option key={d}>{d}</option>)}
        </select>
        <label><input type="checkbox" checked={shortcuts} onChange={e=>setShortcuts(e.target.checked)}/> Keyboard shortcuts</label>
        {!mockMode && <>
          <Button variant="outline" disabled={!cards.length || pending > 0 || reviewSaving}
            onClick={() => setOrganizing(true)}>Organize cards</Button>
          {organizing && <CardOrganizer
            cards={cards.filter(card => (lectureFilter === "all" || card.lectureId === lectureFilter)
              && (!deckName || (card.deck || "General") === deckName))}
            decks={Array.from(new Set(cards.map(card => card.deck || "General")))}
            close={() => setOrganizing(false)}
            onSaved={(updated, destination, removed) => {
              const byId = new Map(updated.map(card => [card.id, card]));
              setCards(rows => rows.filter(card => !removed?.includes(card.id)).map(card => byId.get(card.id) ?? card));
              if (removed) setDeckName(updated[0].deck || "General");
              if (destination) setDeckName(destination);
              else setPaused(Boolean(updated[0].suspended));
              setCardSearch("");
              setOrganizing(false);
              resetSession(lectureFilter, "all");
            }}
          />}
          <label><input type="checkbox" checked={paused} onChange={e=>{setPaused(e.target.checked);resetSession();}}/> Suspended cards</label>
          <label><input type="checkbox" checked={allowOffline} onChange={e=>setAllowOffline(e.target.checked)}/> Queue offline ratings on this device</label>
          {pending>0 && <><Button variant="outline" onClick={()=>void flush()}>Sync {pending} pending</Button>
          <Button variant="outline" onClick={()=>{
            if(window.confirm("Discard unsynced ratings?")){pendingReviews().forEach(k=>localStorage.removeItem(k));setPending(0);setConflicts([]);window.location.reload();}
          }}>Discard pending</Button></>}
        </>}
        <input type="search" className="h-10 rounded-lg border px-3 text-sm" placeholder="Find a card or topic" aria-label="Find a card or topic" value={cardSearch} disabled={reviewSaving} onChange={event => { setCardSearch(event.target.value); resetSession(); }} />
        <Button variant="outline" disabled={!deck.length} onClick={() => downloadDeck(deck,"csv")}>Export CSV</Button>
        <Button variant="outline" disabled={!deck.length} title="Save a private, standalone copy without synced reviews" onClick={() => downloadDeck(deck,"html")}>Save offline deck</Button>
      </div>
      {!mockMode && <ReviewHistory />}
      {conflicts.map(({key, event}) => <div key={key} className="space-y-2 rounded-xl border p-4 text-sm">
        <p role="alert">This card changed or is unavailable. The saved schedule is unchanged.</p>
        <p>{cards.find(card => card.id === event.flashcardId)?.front ?? "Unavailable card"} · {event.rating}
          {event.reviewedAt && " · " + new Date(event.reviewedAt).toLocaleString()}</p>
        <div className="flex flex-wrap gap-2">
          {cards.some(card => card.id === event.flashcardId) && <Button size="sm" variant="outline"
            onClick={() => void flush(key)}>Save to history only</Button>}
          <Button size="sm" variant="outline" onClick={() => {
            if (!window.confirm("Remove just this unsynced rating from this device?")) return;
            localStorage.removeItem(key);
            setConflicts(rows => rows.filter(row => row.key !== key));
            setPending(pendingReviews().length);
            void flush();
          }}>Discard this rating</Button>
        </div>
      </div>)}
      {loadError && (
        <p
          role="alert"
          className="rounded-xl border border-destructive/30 bg-destructive/10 px-4 py-3 text-sm text-destructive"
        >
          {loadError}
        </p>
      )}

      {loading ? (
        <Card className="rounded-2xl py-12 text-center shadow-sm">
          <CardContent className="flex items-center justify-center gap-2 text-sm text-muted-foreground">
            <Loader2 size={18} className="animate-spin text-primary" />
            Loading flashcards...
          </CardContent>
        </Card>
      ) : deck.length === 0 ? (
        <Card className="rounded-2xl py-12 text-center shadow-sm">
          <CardContent className="space-y-3 px-6">
            <Sparkles size={28} className="mx-auto text-primary" />
            <h2 className="text-lg font-semibold text-foreground">
              No flashcards in this filter
            </h2>
            <p className="text-sm text-muted-foreground">
              Switch your lecture or mastery filter, or create/generate flashcards.
            </p>
            <div className="pt-2">
              <Button
                type="button"
                variant="outline"
                onClick={() => resetSession("all", "all")}
              >
                Show all flashcards
              </Button>
            </div>
          </CardContent>
        </Card>
      ) : sessionDone && reviewSaving ? (<p role="status">Saving review…</p>) : sessionDone ? (
        <Card className="mx-auto max-w-2xl rounded-2xl py-10 text-center shadow-sm">
          <CardContent className="space-y-4 px-6">
            <div className="mx-auto flex h-14 w-14 items-center justify-center rounded-2xl bg-emerald-500/15 text-emerald-600 dark:text-emerald-400">
              <CheckCircle2 size={28} />
            </div>
            <h2 className="text-2xl font-bold text-foreground">
              Deck review complete!
            </h2>
            <p className="text-sm text-muted-foreground">
              You reviewed {reviewedCount} flashcard{reviewedCount === 1 ? "" : "s"} in this session.
            </p>
            <div className="pt-2">
              <Button
                type="button"
                onClick={() => resetSession(lectureFilter, masteryFilter)}
              >
                <RotateCcw size={16} />
                Review Deck Again
              </Button>
            </div>
          </CardContent>
        </Card>
      ) : (
        <div className="mx-auto max-w-3xl space-y-5">
          <div className="space-y-2">
            <div className="flex items-center justify-between text-xs text-muted-foreground">
              <span>
                Card {safeIndex + 1} of {deck.length}
              </span>
              <span>{shortcuts ? "Space to flip · Keys 1–4 to rate" : "Shortcuts disabled"}</span>
            </div>
            <Progress aria-label="Review session" value={progressPercent} />
          </div>

          <Card className="rounded-2xl py-6 shadow-sm">
            <CardHeader className="flex flex-row flex-wrap items-center justify-between gap-2 px-6">
              <div className="flex flex-wrap items-center gap-2">
                <Badge variant="secondary">{currentCard.subject}</Badge>
                <Badge variant="outline">
                  {masteryBadgeLabel[currentCard.mastery]}
                </Badge>
                {currentCard.topic && (
                  <Badge variant="outline">{currentCard.topic}</Badge>
                )}
                {currentCard.difficulty && (
                  <Badge variant="outline">{currentCard.difficulty}</Badge>
                )}
              </div>

              <div className="flex flex-wrap items-center gap-1.5">
                <CardDescription className="mr-1 text-xs">
                  {currentCard.lectureTitle} · {currentCard.nextReviewLabel}
                  {currentCard.sourceRef ? ` · ${currentCard.sourceRef}` : ""}
                </CardDescription>
                <Button
                  type="button"
                  size="icon-xs"
                  variant={currentCard.isBookmarked ? "default" : "ghost"}
                  onClick={() =>
                    void handleToggleFlag(currentCard, "isBookmarked")
                  }
                  aria-label="Bookmark flashcard"
                >
                  <Bookmark size={13} />
                </Button>
                <Button
                  type="button"
                  size="xs"
                  variant={currentCard.isKnown ? "secondary" : "outline"}
                  onClick={() => void handleToggleFlag(currentCard, "isKnown")}
                >
                  <Check size={12} />
                  {currentCard.isKnown ? "Known" : "Mark Known"}
                </Button>
              </div>
            </CardHeader>

            <CardContent className="space-y-6 px-6">
              <button
                type="button"
                onClick={() => setIsFlipped((prev) => !prev)}
                className="flex min-h-60 w-full flex-col items-center justify-center rounded-2xl border border-border bg-muted/30 p-8 text-center transition hover:border-primary/40 hover:bg-muted/50"
              >
                <Badge variant={isFlipped ? "default" : "secondary"}>
                  {isFlipped ? "Answer" : "Question"}
                </Badge>

                <p className="mt-5 max-w-xl text-lg font-semibold leading-relaxed text-foreground md:text-xl">
                  {isFlipped ? currentCard.back : currentCard.front}
                </p>

                <span className="mt-6 inline-flex items-center gap-1.5 text-xs text-muted-foreground">
                  <Eye size={14} />
                  {isFlipped
                    ? "Click to show question"
                    : "Click or press Space to reveal answer"}
                </span>
              </button>

              {currentCard.outdated && <p role="status">The source transcript changed. Check this card before studying.</p>}
              <div className="flex flex-wrap justify-center gap-2">
                {!mockMode && <Button variant="ghost" size="sm" disabled={reviewSaving} onClick={async()=>{
                  try{
                    const saved = await updateFlashcard(currentCard.id,{suspended:!currentCard.suspended, expectedUpdate:currentCard.updatedAt});
                    setCards(items=>items.map(c=>c.id===saved.id?saved:c));resetSession();
                  } catch(err){setLoadError(extractApiErrorMessage(err).message);}
                }}>{currentCard.suspended?"Resume card":"Suspend card"}</Button>}
                <Button variant="ghost" size="sm" disabled={reviewSaving} onClick={() => {
                  setNewDeck(currentCard.deck || "General"); setEditing(currentCard); setNewLectureId(currentCard.lectureId);
                  setNewFront(currentCard.front); setNewBack(currentCard.back);
                  setNewHint(currentCard.hint ?? ""); setNewTopic(currentCard.topic ?? "");
                  setNewDifficulty(currentCard.difficulty ?? "Medium"); setAddOpen(true);
                }}>Edit card</Button>
                <Button variant="ghost" size="sm" disabled={reviewSaving} onClick={async () => {
                  if (!window.confirm("Permanently delete this card and its review history?")) return;
                  try {
                    await deleteFlashcard(currentCard.id);
                    setCards(list => list.filter(card => card.id !== currentCard.id));
                    resetSession();
                  } catch (err) { setLoadError(extractApiErrorMessage(err).message); }
                }}>Delete card</Button>
              </div>
              {!isFlipped && currentCard.hint && (
                <div className="flex flex-col items-center gap-2">
                  <Button
                    type="button"
                    variant="ghost"
                    size="sm"
                    onClick={() => setShowHint((prev) => !prev)}
                  >
                    <Lightbulb size={15} />
                    {showHint ? "Hide hint" : "Show hint"}
                  </Button>

                  {showHint && (
                    <p className="rounded-xl bg-amber-500/10 px-4 py-2 text-center text-xs text-amber-700 dark:text-amber-300">
                      {currentCard.hint}
                    </p>
                  )}
                </div>
              )}

              {isFlipped ? (
                <div className="space-y-2">
                  <p className="text-center text-xs font-medium text-muted-foreground">
                    How well did you recall this?
                  </p>
                  <div className="grid grid-cols-2 gap-2 sm:grid-cols-4">
                    {ratingActions.map((action) => (
                      <Button
                        key={action.label}
                        disabled={reviewSaving || currentCard.suspended}
                        type="button"
                        variant={action.variant}
                        onClick={() =>
                          handleRate(
                            action.nextMastery,
                            action.nextReviewLabel,
                            action.rating
                          )
                        }
                        className="h-auto flex-col gap-0.5 py-2.5"
                      >
                        <span className="text-sm font-semibold">
                          {action.key}. {action.label}
                        </span>
                        <span className="text-[11px] opacity-80">
                          {currentCard.intervals?.[action.rating] ?? action.nextReviewLabel}
                        </span>
                      </Button>
                    ))}
                  </div>
                </div>
              ) : (
                <Button
                  type="button"
                  size="lg"
                  onClick={() => setIsFlipped(true)}
                  className="h-11 w-full rounded-xl text-sm font-semibold"
                >
                  Reveal Answer
                </Button>
              )}

              <div className="flex items-center justify-between border-t border-border pt-3">
                <Button
                  type="button"
                  variant="ghost"
                  size="sm"
                  disabled={safeIndex === 0}
                  onClick={() => {
                    setCurrentIndex((idx) => Math.max(0, idx - 1));
                    setIsFlipped(false);
                    setShowHint(false);
                  }}
                >
                  <ChevronLeft size={15} />
                  Previous
                </Button>
                <Button
                  type="button"
                  variant="ghost"
                  size="sm"
                  disabled={safeIndex + 1 >= deck.length}
                  onClick={() => {
                    setCurrentIndex((idx) =>
                      Math.min(deck.length - 1, idx + 1)
                    );
                    setIsFlipped(false);
                    setShowHint(false);
                  }}
                >
                  Next
                  <ChevronRight size={15} />
                </Button>
              </div>
            </CardContent>
          </Card>
        </div>
      )}

      <Dialog open={addOpen} onOpenChange={setAddOpen}>
        <DialogContent className="sm:max-w-lg">
          <DialogHeader>
            <DialogTitle>{editing ? "Edit flashcard" : "Create flashcard"}</DialogTitle>
            <DialogDescription>
              Add a custom question-and-answer card to your study deck.
            </DialogDescription>
          </DialogHeader>

          <form onSubmit={handleAddCard} className="space-y-4">
            <label className="block text-sm">Deck name<Input required maxLength={100} value={newDeck} onChange={event=>setNewDeck(event.target.value)} /></label>
            <div className="space-y-1.5">
              <label htmlFor="new-card-lecture" className="text-xs font-medium">
                Lecture
              </label>
              <select
                disabled={Boolean(editing)}
                id="new-card-lecture"
                value={newLectureId}
                onChange={(event) => setNewLectureId(event.target.value)}
                className="h-9 w-full rounded-lg border border-border bg-background px-3 text-sm"
              >
                {lectures.map((lecture) => (
                  <option key={lecture.id} value={lecture.id}>
                    {lecture.title}
                  </option>
                ))}
              </select>
            </div>

            <div className="grid grid-cols-2 gap-3">
              <div className="space-y-1.5">
                <label htmlFor="new-card-topic" className="text-xs font-medium">
                  Topic
                </label>
                <Input
                  id="new-card-topic"
                  value={newTopic}
                  onChange={(e) => setNewTopic(e.target.value)}
                  placeholder="e.g. Regularization"
                />
              </div>
              <div className="space-y-1.5">
                <label htmlFor="new-card-diff" className="text-xs font-medium">
                  Difficulty
                </label>
                <select
                  id="new-card-diff"
                  value={newDifficulty}
                  onChange={(e) => setNewDifficulty(e.target.value)}
                  className="h-9 w-full rounded-lg border border-border bg-background px-3 text-sm"
                >
                  <option value="Easy">Easy</option>
                  <option value="Medium">Medium</option>
                  <option value="Hard">Hard</option>
                </select>
              </div>
            </div>

            <div className="space-y-1.5">
              <label htmlFor="new-card-front" className="text-xs font-medium">
                Question (Front)
              </label>
              <Textarea
                id="new-card-front"
                required
                value={newFront}
                onChange={(event) => setNewFront(event.target.value)}
                placeholder="e.g. Why is regularization used in linear regression?"
              />
            </div>

            <div className="space-y-1.5">
              <label htmlFor="new-card-back" className="text-xs font-medium">
                Answer (Back)
              </label>
              <Textarea
                id="new-card-back"
                required
                value={newBack}
                onChange={(event) => setNewBack(event.target.value)}
                placeholder="Penalizes large weights to prevent overfitting..."
              />
            </div>

            <div className="space-y-1.5">
              <label htmlFor="new-card-hint" className="text-xs font-medium">
                Hint (Optional)
              </label>
              <Input
                id="new-card-hint"
                value={newHint}
                onChange={(event) => setNewHint(event.target.value)}
                placeholder="Optional memory cue"
              />
            </div>

            {formError && (
              <p
                role="alert"
                className="rounded-lg border border-destructive/30 bg-destructive/10 px-3 py-2 text-xs text-destructive"
              >
                {formError}
              </p>
            )}

            <DialogFooter>
              <Button
                type="button"
                variant="outline"
                onClick={() => setAddOpen(false)}
              >
                Cancel
              </Button>
              <Button type="submit" disabled={submittingCard}>
                {submittingCard && <Loader2 size={14} className="animate-spin" />}
                Save Flashcard
              </Button>
            </DialogFooter>
          </form>
        </DialogContent>
      </Dialog>

      <Dialog open={genOpen} onOpenChange={setGenOpen}>
        <DialogContent className="sm:max-w-md">
          <DialogHeader>
            <DialogTitle>Generate Targeted Flashcards</DialogTitle>
            <DialogDescription>
              Create AI active-recall cards for a specific lecture topic and difficulty.
            </DialogDescription>
          </DialogHeader>

          <form onSubmit={handleGenerateCards} className="space-y-4">
            <label className="block text-sm">Deck name<Input required maxLength={100} value={newDeck} onChange={event=>setNewDeck(event.target.value)} /></label>
            <div className="space-y-1.5">
              <label htmlFor="gen-card-lecture" className="text-xs font-medium">
                Lecture
              </label>
              <select
                id="gen-card-lecture"
                value={genLectureId}
                onChange={(e) => setGenLectureId(e.target.value)}
                className="h-9 w-full rounded-lg border border-border bg-background px-3 text-sm"
              >
                {lectures.map((lecture) => (
                  <option key={lecture.id} value={lecture.id}>
                    {lecture.title}
                  </option>
                ))}
              </select>
            </div>
            <div className="space-y-1.5">
              <label htmlFor="gen-card-topic" className="text-xs font-medium">
                Topic Focus (Optional)
              </label>
              <Input
                id="gen-card-topic"
                value={genTopic}
                onChange={(e) => setGenTopic(e.target.value)}
                placeholder="Leave blank for entire lecture"
              />
            </div>
            <div className="grid grid-cols-2 gap-3">
              <div className="space-y-1.5">
                <label htmlFor="gen-card-diff" className="text-xs font-medium">
                  Difficulty
                </label>
                <select
                  id="gen-card-diff"
                  value={genDifficulty}
                  onChange={(e) => setGenDifficulty(e.target.value)}
                  className="h-9 w-full rounded-lg border border-border bg-background px-3 text-sm"
                >
                  <option value="Easy">Easy</option>
                  <option value="Medium">Medium</option>
                  <option value="Hard">Hard</option>
                </select>
              </div>
              <div className="space-y-1.5">
                <label htmlFor="gen-card-count" className="text-xs font-medium">
                  Card Count
                </label>
                <Input
                  id="gen-card-count"
                  type="number"
                  min={1}
                  max={20}
                  value={genCount}
                  onChange={(e) =>
                    setGenCount(Math.min(20, Math.max(1, Number(e.target.value) || 5)))
                  }
                />
              </div>
            </div>
            <DialogFooter>
              <Button
                type="button"
                variant="outline"
                onClick={() => setGenOpen(false)}
              >
                Cancel
              </Button>
              <Button type="submit" disabled={generatingCards}>
                {generatingCards && <Loader2 size={14} className="animate-spin" />}
                Generate Cards
              </Button>
            </DialogFooter>
          </form>
        </DialogContent>
      </Dialog>
    </div>
  );
}
