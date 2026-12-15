"use client";

import { useState } from "react";
import { Button } from "@/components/ui/button";
import { apiClient, extractApiErrorMessage } from "@/lib/api-client";
import type { Lecture } from "@/types/study";

export interface SharedContent {
  title: string;
  revision: number;
  summary: string;
  passages: {reference:string; text:string}[];
}
type LinkRecord = {id:number; title:string; lectureId:number; expiresAt:string; revision:number};
type Preview = {content:SharedContent; previewHash:string};

export function SharedReading({content}: {content: SharedContent}) {
  return <article className="space-y-4 whitespace-pre-wrap break-words rounded-xl border bg-card p-5">
    <p className="text-xs text-muted-foreground">Lecture to Life · Shared reading · Revision {content.revision}</p>
    <h1 className="text-2xl font-semibold">{content.title}</h1>
    {content.summary && <section><h2 className="font-semibold">Summary</h2>{content.summary}</section>}
    {content.passages.map((p, i) => <section key={i}><h2 className="font-semibold">{p.reference}</h2>{p.text}</section>)}
  </article>;
}

export default function SharePanel({lecture}: {lecture:Lecture}) {
  const [sections, setSections] = useState<string[]>([]);
  const [summary, setSummary] = useState(false);
  const [days, setDays] = useState(7);
  const [preview, setPreview] = useState<Preview>();
  const [url, setUrl] = useState("");
  const [links, setLinks] = useState<LinkRecord[]>([]);
  const [busy, setBusy] = useState(false);
  const [problem, setProblem] = useState("");
  const payload = { lectureId:Number(lecture.id), sections, summary, days };
  const clear = () => { setPreview(undefined); setUrl(""); setProblem(""); };
  async function task(action:()=>Promise<void>) {
    setBusy(true); setProblem("");
    try { await action(); } catch(err) { setProblem(extractApiErrorMessage(err).message); }
    finally {setBusy(false);}
  }
  async function refresh() {
    const response = await apiClient.get<LinkRecord[]>("/api/v1/shares");
    setLinks(response.data.filter(link => String(link.lectureId) === lecture.id));
  }

  return <details className="rounded-xl border bg-card p-4 text-sm" onToggle={event => {
    if(event.currentTarget.open) void task(refresh);
  }}>
    <summary className="cursor-pointer font-medium">Share selected passages · Manage links</summary>
    <p className="my-3">Anyone with a link can read and copy the preview until expiry or revocation. Only share material you have permission to distribute. Personal notes, chat, files and scores stay private.</p>
    <fieldset disabled={busy} className="space-y-3">
      {lecture.summary && <label className="block"><input type="checkbox" checked={summary} onChange={event => {
        clear(); setSummary(event.target.checked);
      }}/> Include the lecture summary</label>}
      <div className="max-h-44 space-y-1 overflow-auto">
        {lecture.segments.map(s => <label className="block break-words p-1" key={s.id}>
          <input type="checkbox" checked={sections.includes(s.id)} onChange={event => {
            clear(); setSections(event.target.checked ? [...sections,s.id] : sections.filter(id=>id!==s.id));
          }}/> {s.reference} · {s.text.slice(0,90)}
        </label>)}
      </div>
      <div className="flex flex-wrap items-center gap-3">
        <label>Expires in <select className="rounded border bg-background p-2" value={days} onChange={e=>{clear();setDays(Number(e.target.value));}}>
          <option value={1}>1 day</option><option value={7}>7 days</option><option value={30}>30 days</option>
        </select></label>
        <Button disabled={!summary && !sections.length} variant="outline" onClick={()=>void task(async()=>{
          clear(); setPreview((await apiClient.post<Preview>("/api/v1/shares/preview",payload)).data);
        })}>Preview shared reading</Button>
      </div>
      {preview && <><SharedReading content={preview.content}/>
        {url ? <label className="block">Copy this private link now. It is only shown once.
          <input className="mt-1 w-full rounded border p-2" readOnly value={url} onFocus={e=>e.target.select()}/>
        </label> : <Button onClick={()=>void task(async()=>{
          const response = await apiClient.post<{token:string}>("/api/v1/shares",{...payload,previewHash:preview.previewHash});
          setUrl(window.location.origin + "/shared#" + response.data.token);
          await refresh();
        })}>Create read-only link</Button>}
      </>}
      {links.map(link=><div key={link.id} className="flex flex-wrap items-center justify-between gap-2 border-t pt-2">
        <span>Link {link.id} · Revision {link.revision} · Ends {new Date(link.expiresAt).toLocaleString()}</span>
        <Button variant="outline" onClick={()=>void task(async()=>{
          await apiClient.delete("/api/v1/shares/"+link.id); clear(); await refresh();
        })}>Revoke link {link.id}</Button>
      </div>)}
    </fieldset>
    {problem && <p role="alert" className="text-destructive">{problem}</p>}
  </details>;
}
