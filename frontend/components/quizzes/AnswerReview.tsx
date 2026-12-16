"use client";

import {useState} from "react";
import {Button} from "@/components/ui/button";
import {apiClient, extractApiErrorMessage} from "@/lib/api-client";
import type {QuizQuestionResult, SubmitQuizResponse} from "@/types/api";
import type {Quiz, QuizQuestion} from "@/types/study";

export default function AnswerReview({attempt, result, question, onChange, onPractice}:{
  attempt:SubmitQuizResponse; result: QuizQuestionResult; question: QuizQuestion; onChange:(value:SubmitQuizResponse)=>void; onPractice:(value:Quiz)=>void;
}) {
  const [message,setMessage]=useState("");
  const [busy,setBusy]=useState(false);
  const [reason,setReason]=useState("");
  const [answer,setAnswer]=useState("");
  async function run(action:()=>Promise<void>){
    setBusy(true);setMessage("");
    try{await action();}catch(err){setMessage(extractApiErrorMessage(err).message);}
    finally{setBusy(false);}
  }
  const reflect=(met:boolean)=>run(async()=>{
    const res=await apiClient.post<SubmitQuizResponse>(`/api/v1/quizzes/attempts/${attempt.attemptId}/reflect`,{questionId:question.id,met});
    onChange(res.data);
  });
  return <fieldset className="space-y-2 text-sm" disabled={busy}>
    {result.needsReview && <div className="space-y-2 rounded-lg bg-muted p-3">
      <p>Self-review the key facts, relationships and units against the reference. Did you include every key idea without contradicting the source?</p>
      <div className="flex flex-wrap gap-2"><Button size="sm" onClick={()=>void reflect(true)}>Met the criteria</Button>
        <Button variant="outline" size="sm" onClick={()=>void reflect(false)}>Needs practice</Button></div>
    </div>}
    {result.selfAssessed && <p>Self-assessed</p>}
    {question.sourceDocumentId && <a className="underline" href={`/lectures/${question.sourceDocumentId}?reference=${encodeURIComponent(result.sourceRef)}`}>Check {result.sourceRef || "source"}</a>}
    {!result.isCorrect && !result.needsReview && !result.disputed && !question.disputed && <div className="flex flex-wrap gap-2">
      <Button size="sm" onClick={()=>void run(async()=>{
        const {data}=await apiClient.post<Quiz>(`/api/v1/course-exams/practice/${attempt.attemptId}/${question.id}`);
        onPractice(data);
      })}>Try a new question</Button>
      <Button size="sm" variant="outline" onClick={()=>void run(async()=>{
        await apiClient.post(`/api/v1/course-exams/practice/${attempt.attemptId}/${question.id}?later=true`);
        setMessage("Added a new question to Planner. Wait at least 24 hours for a delayed recall check.");
      })}>Plan a later check</Button>
    </div>}
    <details>
      <summary className="cursor-pointer">Report or correct this question</summary>
      <p className="my-2">The original answers remain in your history. Reporting or changing a key excludes scores for this version from automatic progress.</p>
      <label className="block">Reason or corrected explanation
        <textarea className="block w-full rounded border p-2" maxLength={300} value={reason} onChange={e=>setReason(e.target.value)}/>
      </label>
      <label className="my-2 block">Replacement answer (optional)
        {question.options.length ? <select className="block w-full rounded border bg-background p-2" value={answer} onChange={e=>setAnswer(e.target.value)}>
          <option value="">Report only</option>{question.options.map(choice=><option key={choice}>{choice}</option>)}
        </select> : <input className="block w-full rounded border p-2" value={answer} maxLength={2000} onChange={e=>setAnswer(e.target.value)}/>}
      </label>
      <Button variant="outline" disabled={!reason.trim()} onClick={()=>void run(async()=>{
        await apiClient.patch(`/api/v1/quizzes/${attempt.quizId}/questions/${question.id}`,{reason,answer:answer.trim()||null});
        onChange({...attempt,counted:false});
        setMessage(answer.trim()?"Answer updated for future attempts.":"Question flagged for review.");
      })}>{answer.trim()?"Save correction":"Report question"}</Button>
    </details>
    {message && <p role="status">{message}</p>}
  </fieldset>;
}
