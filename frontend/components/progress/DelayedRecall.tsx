"use client";

import { useEffect, useState } from "react";
import { apiClient, extractApiErrorMessage } from "@/lib/api-client";

const groups = {quiz: "New quiz questions", diagram: "Diagram labels", text: "Labels without the image"};
type Result = Record<keyof typeof groups, {
  paired: number; eligible: number; waiting: number; before: number; after: number;
}>;

export default function DelayedRecall() {
  const [report, setReport] = useState<Result>();
  const [error, setError] = useState("");
  useEffect(() => {
    const controller = new AbortController();
    void apiClient.get<Result>("/api/v1/recall", {signal: controller.signal})
      .then(res => setReport(res.data))
      .catch(err => { if (!controller.signal.aborted) setError(extractApiErrorMessage(err).message); });
    return () => controller.abort();
  }, []);
  return <details className="rounded-xl border p-4">
    <summary className="cursor-pointer font-semibold">What did I remember after a day?</summary>
    <p className="my-3 text-sm">Each pair compares your first response with the first check at least 24 hours later.
      Quiz pairs use different questions on the same lecture topic. Label pairs repeat the same prompt in the same mode.
      The window covers up to 200 scored attempts and 5,000 label checks. Practice choices can affect the results.</p>
    {error && <p role="alert">{error}</p>}
    {report?.quiz && <div className="grid gap-3 md:grid-cols-3">{(Object.keys(groups) as (keyof Result)[]).map(key => {
      const row = report[key];
      return <div key={key} className="rounded-lg border p-3 text-sm">
        <h3 className="font-semibold">{groups[key]}</h3>
        <p>{row.paired ? `Correct on ${row.before} of ${row.paired} initially and ${row.after} of ${row.paired} later.` : "No matched checks yet."}</p>
        <p>{row.eligible-row.paired} awaiting a repeat · {row.waiting} less than a day old</p>
      </div>;
    })}</div>}
  </details>;
}
