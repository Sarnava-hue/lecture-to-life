"use client";

import Link from "next/link";
import { useEffect, useState } from "react";
import { dispatchWorkspaceEvent, extractApiErrorMessage } from "@/lib/api-client";
import { clearJob, watchedJobs } from "@/lib/job-watch";
import { fetchLectureStatus } from "@/lib/services/study-service";

export default function JobMonitor() {
  const [results,setResults] = useState<Record<string,string>>({});
  useEffect(() => {
    let active = true;
    let timer = 0;
    let running = false;
    let offset = 0;
    async function refresh() {
      if (!active || running) return;
      clearTimeout(timer);
      running = true;
      const pending = watchedJobs();
      if (!document.hidden && navigator.onLine && pending.length) {
        const batch = Array.from({length: Math.min(3,pending.length)}, (_,i)=>pending[(offset+i)%pending.length]);
        offset += batch.length;
        await Promise.all(batch.map(async id => {
          try {
            const status = await fetchLectureStatus(id);
            if (!active || !watchedJobs().includes(id)) return;
            if (status.status === "ready" || status.status === "failed") {
              clearJob(id);
              const message = status.status === "ready" ? "Ready to study" : "Processing needs attention";
              setResults(old=>({...old,[id]:message}));
              dispatchWorkspaceEvent("lectures:updated");
            }
          } catch(err) {
            if (active && extractApiErrorMessage(err).status === 404) clearJob(id);
          }
        }));
      }
      running = false;
      if (active) timer = window.setTimeout(refresh, document.hidden ? 30000 : 5000);
    }
    void refresh();
    document.addEventListener("visibilitychange",refresh);
    window.addEventListener("online",refresh);
    return () => {
      active=false;
      clearTimeout(timer);
      document.removeEventListener("visibilitychange",refresh);
      window.removeEventListener("online",refresh);
    };
  }, []);
  return <div role="status" aria-live="polite">
    {Object.entries(results).map(([id,result]) => <div key={id} className="mb-3 flex flex-wrap justify-between gap-2 rounded-lg border p-3 text-sm">
      <Link className="underline" href={`/lectures/${id}`}>{result} · Open lecture {id}</Link>
      <button onClick={()=>setResults(old=>{const copy={...old};delete copy[id];return copy;})}>Dismiss</button>
    </div>)}
  </div>;
}
