"use client";

import { useEffect } from "react";
import { usePathname } from "next/navigation";
import { apiClient } from "@/lib/api-client";

export default function StudyTimer() {
  const path = usePathname();
  useEffect(() => {
    if (!/^\/(notes|flashcards|quizzes|tutor|mind-maps|lectures\/\d+)$/.test(path)) return;
    let lastInteraction = 0;
    let active = 0;
    let lastTick = Date.now();
    const interact = () => { lastInteraction = Date.now(); };
    const report = () => {
      const seconds = Math.min(30, Math.floor(active / 1000));
      if (!seconds) return;
      active -= seconds * 1000;
      void apiClient.post("/api/v1/progress/activity", {seconds}).catch(() => {
        // Never replay an old interval into another session or day.
      });
    };
    const tick = () => {
      const now = Date.now();
      if (document.hasFocus() && !document.hidden && now - lastInteraction < 60000) {
        active += Math.min(1500, now - lastTick);
      }
      lastTick = now;
      if (active >= 20000) report();
    };
    const events = ["pointerdown", "keydown", "scroll"];
    for (const event of events) window.addEventListener(event, interact, true);
    const timer = window.setInterval(tick, 1000);
    window.addEventListener("blur", report);
    return () => {
      clearInterval(timer);
      for (const event of events) window.removeEventListener(event, interact, true);
      window.removeEventListener("blur", report);
      report();
    };
  }, [path]);
  return null;
}
