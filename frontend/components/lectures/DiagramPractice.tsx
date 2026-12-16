"use client";

import { useState } from "react";
import { Button } from "@/components/ui/button";
import { Input } from "@/components/ui/input";
import { apiClient, extractApiErrorMessage } from "@/lib/api-client";
import type { Lecture, DiagramMask } from "@/types/study";

const initial = { left: 40, top: 45, width: 20, height: 10 };
type Box = typeof initial;
const style = (box: Box) => ({
  left: box.left + "%", top: box.top + "%", width: box.width + "%", height: box.height + "%",
});

export default function DiagramPractice({ lecture, src, onSaved, panel = 0 }: {
  panel?: number;
  lecture: Lecture;
  src: string;
  onSaved: (masks: DiagramMask[]) => void;
}) {
  const masks = lecture.diagramMasks ?? [];
  const [revealed, setRevealed] = useState<number[]>([]);
  const [box, setBox] = useState<Box | null>(null);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState("");

  const [textOnly, setTextOnly] = useState(false);
  const [feedback, setFeedback] = useState<Record<number, boolean>>({});
  async function check(index: number, answer: string) {
    setBusy(true);
    setError("");
    try {
      const { data } = await apiClient.post<{correct: boolean}>(`/api/v1/recall/${lecture.id}`, {
        index, panel, prompt: masks[index].prompt, answer, kind: textOnly ? "text" : "diagram",
      });
      setFeedback(prev => ({ ...prev, [index]: data.correct }));
      setRevealed(prev => [...prev, index]);
    } catch (err) {
      setError(extractApiErrorMessage(err).message);
    } finally { setBusy(false); }
  }

  async function save(next: DiagramMask[]) {
    setBusy(true);
    setError("");
    try {
      const { data } = await apiClient.put<DiagramMask[]>(`/api/v1/lectures/${lecture.id}/diagram`, {
        previous: masks, masks: next,
      }, { params: {panel} });
      onSaved(data);
      setFeedback({});
      setRevealed([]);
      setBox(null);
    } catch (err) {
      setError(extractApiErrorMessage(err).message);
    } finally {
      setBusy(false);
    }
  }

  return (
    <section aria-label="Diagram practice" className="space-y-3 text-sm">
      {!!masks.length && <div className="space-y-1">
        <label><input type="checkbox" checked={textOnly} disabled={busy || !!box} onChange={e => {
          setRevealed([]); setFeedback({}); setTextOnly(e.target.checked);
        }}/> Practice without the picture</label>
        <p>Check records a result in Progress. Reveal skips scoring. Try again tomorrow to measure recall.</p>
      </div>}
      <div hidden={textOnly} className="relative mx-auto w-fit max-w-full">
        {/* eslint-disable-next-line @next/next/no-img-element */}
        <img src={src} alt={lecture.title} draggable={false} className="block max-h-[51vh] max-w-full rounded-lg" />
        {masks.map((mask, i) => !revealed.includes(i) && (
          <span key={i} aria-hidden="true" style={style(mask)}
            className="absolute grid place-items-center overflow-hidden rounded-sm bg-primary font-semibold text-primary-foreground">
            {i + 1}
          </span>
        ))}
        {box && <>
          <button type="button" aria-label="Position label on diagram"
            className="absolute inset-0 cursor-crosshair" onClick={event => {
              if (!event.detail) return;
              const rect = event.currentTarget.getBoundingClientRect();
              const place = (fraction: number, size: number) =>
                Math.max(0, Math.min(100 - size, Math.round(fraction * 100 - size / 2)));
              setBox({ ...box, left: place((event.clientX - rect.left) / rect.width, box.width),
                top: place((event.clientY - rect.top) / rect.height, box.height) });
            }} />
          <span style={style(box)} className="pointer-events-none absolute border-2 border-primary bg-primary/40" />
        </>}
      </div>
      {error && <p role="alert" className="text-destructive">{error}</p>}
      {masks.map((mask, i) => {
        const open = revealed.includes(i);
        return <div key={i} className="flex flex-wrap items-center gap-2 rounded-lg border bg-card p-2">
          <p className="min-w-0 flex-1 break-words">{i + 1}. {mask.prompt}
            {open && <strong className="block" role="status">{feedback[i] === undefined ? "" : feedback[i] ? "Correct. " : "Expected answer — "}{mask.answer}</strong>}
          </p>
          {!open && <form className="flex max-w-full gap-1" key={String(textOnly)} onSubmit={event => {
            event.preventDefault();
            void check(i, String(new FormData(event.currentTarget).get("answer")));
          }}>
            <Input name="answer" aria-label={`Your answer for label ${i+1}`} required maxLength={300} autoComplete="off" />
            <Button disabled={busy} size="sm" type="submit">Check {i+1}</Button>
          </form>}
          <Button type="button" size="sm" disabled={busy} aria-expanded={open} onClick={() => {
            setFeedback(prev => Object.fromEntries(Object.entries(prev).filter(([key]) => Number(key)!==i)));
            setRevealed(open ? revealed.filter(index => index !== i) : [...revealed, i]);
          }}>{open ? "Hide" : "Reveal"} {i + 1}</Button>
          <Button type="button" size="sm" variant="outline" disabled={busy || !!box} onClick={() => {
            if (window.confirm("Remove this practice label?")) { setTextOnly(false); void save(masks.filter((_, index) => index !== i)); }
          }}>Remove {i + 1}</Button>
        </div>;
      })}
      {box ? (
        <form className="space-y-3" onSubmit={event => {
          event.preventDefault();
          const values = new FormData(event.currentTarget);
          void save([...masks, { ...box, prompt: String(values.get("prompt")).trim(),
            answer: String(values.get("answer")).trim() }]);
        }}>
          <p>Tap a label on the image or use the sliders to cover it. Your original stays unchanged.</p>
          <div className="grid grid-cols-2 gap-x-4 gap-y-2">
            {(["left", "top", "width", "height"] as const).map(key => (
              <label key={key} className="capitalize">{key} {box[key]}%
                <input type="range" className="block w-full" value={box[key]}
                  min={key === "top" || key === "left" ? 0 : 1}
                  max={100 - box[({ left: "width", top: "height", width: "left", height: "top" } as const)[key]]}
                  onChange={e => setBox({ ...box, [key]: Number(e.target.value) })} />
              </label>
            ))}
          </div>
          <label className="block">Text prompt<Input required name="prompt" maxLength={180} /></label>
          <label className="block">Hidden answer<Input required name="answer" maxLength={300} /></label>
          <div className="flex gap-2">
            <Button type="submit" disabled={busy}>Save label</Button>
            <Button type="button" variant="outline" disabled={busy} onClick={() => setBox(null)}>Cancel</Button>
          </div>
        </form>
      ) : (
        <Button type="button" variant="outline" disabled={textOnly || busy || masks.length >= 50}
          onClick={() => setBox(initial)}>Add practice label</Button>
      )}
    </section>
  );
}
