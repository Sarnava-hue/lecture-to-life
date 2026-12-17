"use client";

import {useState} from "react";
import {Button} from "@/components/ui/button";
import {replaceTranscriptSection} from "@/lib/recording";
import {apiClient, extractApiErrorMessage} from "@/lib/api-client";
import type {Lecture} from "@/types/study";

type Reading = {id:number; savedAt:string; content: Pick<Lecture, "summary"|"segments">};

export default function RevisionCompare({lecture}:{lecture:Lecture}) {
  const [reading, setReading] = useState<Reading>();
  const [index, setIndex] = useState(0);
  const [busy, setBusy] = useState(false);
  const [message, setMessage] = useState("");
  const [end, setEnd] = useState(false);
  async function load(before?:number) {
    if (busy) return;
    setBusy(true);
    setMessage("");
    try {
      const {data} = await apiClient.get<Reading[]>(`/api/v1/lectures/${lecture.id}/revisions`,{params:{limit:1,before}});
      setEnd(!data.length);
      if (data.length) {
        setReading(data[0]);
        setIndex(0);
      } else setMessage("No earlier versions available.");
    } catch (err) {setMessage(extractApiErrorMessage(err).message);}
    finally {setBusy(false);}
  }
  const old = reading?.content.segments[index];
  const current = lecture.segments[index];
  const count = Math.max(reading?.content.segments.length ?? 0, lecture.segments.length);
  function insert() {
    const field = document.querySelector<HTMLTextAreaElement>('textarea[name="transcript"]');
    if (!field || !old) return;
    const updated = replaceTranscriptSection(field.value, index, old.text);
    if (updated === undefined) {
      setMessage("Could not match this section to a caption. Check the cue times and edit the draft manually.");
      return;
    }
    if (!window.confirm("Use the earlier text in this draft section? Review the draft before processing.")) return;
    field.value = updated;
    field.closest("details")?.setAttribute("open","");
    field.focus();
    setMessage("Draft updated. Review it before choosing Process transcript.");
  }

  return <details className="space-y-3 rounded-xl border p-4 text-sm" onToggle={event=>{
    if (event.currentTarget.open && !reading) void load();
  }}>
    <summary className="cursor-pointer font-medium">Compare previous versions</summary>
    {reading && <>
      <div className="flex flex-wrap items-center gap-2">
        <p>Saved {new Date(reading.savedAt).toLocaleString()}</p>
        <Button size="sm" disabled={busy || end} onClick={()=>void load(reading.id)}>Older version</Button>
        <Button variant="outline" size="sm" disabled={busy} onClick={()=>void load()}>Most recent version</Button>
      </div>
      <details><summary className="cursor-pointer">Compare summaries</summary>
        <div className="grid gap-3 md:grid-cols-2">
          <p className="whitespace-pre-wrap break-words"><strong>Earlier</strong> {reading.content.summary}</p>
          <p className="whitespace-pre-wrap break-words"><strong>Current</strong> {lecture.summary}</p>
        </div>
      </details>
      <div className="flex flex-wrap items-center gap-2">
        <Button size="sm" variant="outline" disabled={!index} onClick={()=>setIndex(index-1)}>Previous section</Button>
        <span>{index+1} of {count} · {old?.text===current?.text?"Unchanged":"Changed"}</span>
        <Button size="sm" variant="outline" disabled={index+1>=count} onClick={()=>setIndex(index+1)}>Next section</Button>
      </div>
      <div className="grid gap-3 md:grid-cols-2">
        {[old,current].map((s,i)=><div key={i} className="min-w-0 rounded-lg border p-3">
          <strong>{i?"Current":"Earlier"} · {s?.reference}</strong>
          <p className="max-h-64 overflow-auto whitespace-pre-wrap break-words">{s?.text || "No corresponding section"}</p>
        </div>)}
      </div>
      <p>Sections appear in reading order. Paragraph numbering can change when you edit the draft.</p>
      <Button size="sm" variant="outline" disabled={!old || busy} onClick={insert}>Use earlier text in draft</Button>
    </>}
    <span role="status">{busy?"Loading versions…":message}</span>
  </details>;
}
