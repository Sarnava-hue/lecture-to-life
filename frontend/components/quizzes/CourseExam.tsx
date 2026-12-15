"use client";

import {useState} from "react";
import {Button} from "@/components/ui/button";
import {Input} from "@/components/ui/input";
import {Textarea} from "@/components/ui/textarea";
import {apiClient, extractApiErrorMessage} from "@/lib/api-client";
import type {Lecture, Quiz} from "@/types/study";

type Objective = {objective:string; passages: {title:string; quote:string; lectureId:string; reference:string; segmentId:string}[]};

export default function CourseExam({lectures, onCreated}:{lectures:Lecture[]; onCreated:(quiz:Quiz)=>void}) {
  const [ids,setIds] = useState<string[]>([]);
  const [terms,setTerms] = useState("");
  const [coverage,setCoverage] = useState<Objective[]>([]);
  const [message,setMessage] = useState("");
  const [busy,setBusy] = useState(false);
  const [made,setMade] = useState<Quiz>();
  function reset(){setCoverage([]);setMessage("");setMade(undefined);}
  return <details className="space-y-4 rounded-xl border bg-card p-4 text-sm">
    <summary className="cursor-pointer font-semibold">Course exam · Check your syllabus</summary>
    <p>Select up to 20 lectures. Enter up to 30 key terms, one per line. Matches show exact mentions in source sentences, so check the excerpts for depth. This tool creates fresh fill-in questions with choices locally.</p>
    <form onSubmit={async event=>{
      event.preventDefault();
      const form = new FormData(event.currentTarget);
      const payload = {title:form.get("title"),minutes:Number(form.get("minutes")),count:Number(form.get("count")),
        lectureIds:ids.map(Number), objectives:terms.split("\n").map(t=>t.trim()).filter(Boolean)};
      setBusy(true);setMessage("");
      try{
        if(!coverage.length){
          setCoverage((await apiClient.post<Objective[]>("/api/v1/course-exams/coverage",payload)).data);
        } else {
          const quiz=(await apiClient.post<Quiz>("/api/v1/course-exams",payload)).data;
          setMade(quiz);onCreated(quiz);
        }
      }catch(err){setMessage(extractApiErrorMessage(err).message);}
      finally{setBusy(false);}
    }}>
      <fieldset disabled={busy} className="space-y-4">
        <div className="max-h-44 overflow-auto rounded-lg border p-2">
          {lectures.map(l=><label key={l.id} className="block break-words p-1">
            <input type="checkbox" checked={ids.includes(l.id)} onChange={e=>{
              reset();setIds(e.target.checked?[...ids,l.id]:ids.filter(id=>id!==l.id));
            }}/> {l.courseTitle || l.subject} · {l.title}
          </label>)}
        </div>
        <label className="block">Syllabus terms<Textarea required placeholder={"Evaporation\nCondensation\nRunoff"} value={terms} onChange={e=>{reset();setTerms(e.target.value);}}/></label>
        <div className="grid gap-3 sm:grid-cols-3">
          <label>Exam title<Input name="title" maxLength={150} defaultValue="Course mock exam"/></label>
          <label>Time in minutes<Input type="number" name="minutes" min={1} max={180} required defaultValue={20}/></label>
          <label>Maximum questions<Input type="number" name="count" min={1} max={40} required defaultValue={10}/></label>
        </div>
        {!!coverage.length && <div className="space-y-2">
          <p role="status">{coverage.filter(c=>c.passages.length).length} of {coverage.length} terms found</p>
          {coverage.map(o=><details key={o.objective} className="rounded-lg bg-muted p-2">
            <summary className="cursor-pointer">{o.objective} · {o.passages.length ? "View evidence" : "No matching sentence"}</summary>
            {o.passages.map((p,i)=><p className="my-2" key={i}>
              <a className="underline" target="_blank" rel="noreferrer" href={`/lectures/${p.lectureId}#source-${encodeURIComponent(p.segmentId)}`}>{p.title} · {p.reference}</a> — {p.quote}
            </p>)}
          </details>)}
        </div>}
        {made ? <a className="block font-medium text-primary underline" href={`/quizzes?resumeQuiz=${made.id}`}>Start {made.title} · {made.questions.length} questions · {made.estimatedMinutes} minutes</a>
          : <Button disabled={!ids.length || !terms.trim() || (!!coverage.length && !coverage.some(c=>c.passages.length))}>{busy?"Working…":coverage.length?"Create timed exam":"Check syllabus"}</Button>}
      </fieldset>
    </form>
    {message && <p role="alert" className="text-destructive">{message}</p>}
  </details>;
}
