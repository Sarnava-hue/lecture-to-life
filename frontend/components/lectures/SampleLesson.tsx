"use client";

import { useState } from "react";
import Link from "next/link";

export default function SampleLesson() {
  const [choice, setChoice] = useState("");
  return <section className="mx-auto my-6 max-w-4xl rounded-2xl border bg-card p-6 text-card-foreground" aria-label="Sample study session">
    <p className="text-xs font-semibold uppercase tracking-wide text-primary">Try a sample · no progress recorded</p>
    <h2 className="mt-2 text-xl font-semibold">Where do cloud droplets come from?</h2>
    <blockquote className="my-4 border-l-2 border-primary pl-4 text-sm leading-6">
      Evaporation turns liquid water into vapor. As moist air cools, water vapor condenses into tiny liquid droplets. When droplets grow heavy enough to fall, precipitation begins.
      <footer className="mt-2 text-xs text-muted-foreground">The water cycle · Section 1</footer>
    </blockquote>
    <p className="font-medium">Which process changes vapor back into liquid?</p>
    <div className="my-3 flex flex-wrap gap-2">{["Precipitation", "Condensation", "Evaporation"].map(answer =>
      <button key={answer} className="rounded-lg border px-3 py-2 text-sm aria-pressed:bg-primary aria-pressed:text-primary-foreground" aria-pressed={choice === answer} onClick={() => setChoice(answer)}>{answer}</button>)}</div>
    <p aria-live="polite" className="min-h-6 text-sm">{choice && (choice === "Condensation" ?
      "Correct. Cooling causes water vapor to condense into liquid droplets." :
      choice === "Evaporation" ? "Evaporation goes from liquid to vapor. Look for the reverse process." :
      "Precipitation happens after droplets form. Try the step just before it.")}</p>
    <Link href="/lectures/upload" className="mt-3 inline-block font-semibold text-primary underline">Try your own lecture</Link>
  </section>;
}
