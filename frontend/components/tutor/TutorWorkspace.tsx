"use client";

import { useEffect, useRef, useState, type FormEvent, type KeyboardEvent } from "react";
import Link from "next/link";
import {
  BookOpen,
  Loader2,
  RotateCcw,
  Send,
  Sparkles,
} from "lucide-react";
import { Avatar, AvatarFallback } from "@/components/ui/avatar";
import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import { Card, CardContent, CardHeader, CardTitle } from "@/components/ui/card";
import { Textarea } from "@/components/ui/textarea";
import { apiClient, extractApiErrorMessage, isMockModeEnabled } from "@/lib/api-client";
import { initialTutorMessages, lecturesData } from "@/lib/mock-data";
import {
  askTutor,
  fetchLectures,
  fetchTutorHistory,
  fetchThreads,
} from "@/lib/services/study-service";
import type {
  Lecture,
  TutorMessage,
  TutorMode,
  TutorResponseStyle,
} from "@/types/study";

const TUTOR_RESPONSE_STYLES: { value: TutorResponseStyle; label: string }[] = [
  { value: "hint", label: "Hint first" },
  { value: "explanation", label: "Concept Explanation" },
  { value: "step_by_step", label: "Step-by-Step" },
  { value: "example", label: "With Examples" },
  { value: "comparison", label: "Comparison" },
  { value: "exam", label: "Exam-Oriented" },
  { value: "formula", label: "Formulas" },
  { value: "practice", label: "Practice Qs" },
];

const suggestedPromptsByScope: Record<string, string[]> = {
  all: [
    "Summarize the main concepts across my uploaded lectures",
    "What are the most important definitions I should remember?",
    "Give me 3 practice questions based on my lecture notes",
  ],
  "1": [
    "Explain the bias-variance tradeoff in simple terms",
    "Why do we need a validation split separately from a test split?",
    "How does mini-batch gradient descent update weights?",
  ],
  "2": [
    "Walk through the 5-state process lifecycle",
    "What happens during a context switch?",
    "Compare Round Robin vs. FCFS scheduling",
  ],
  "3": [
    "Give an example of a partial dependency violating 2NF",
    "When does a 3NF table still violate BCNF?",
    "What anomalies happen in unnormalized tables?",
  ],
};

export interface TutorWorkspaceProps {
  initialLectureId?: string;
}

export default function TutorWorkspace({
  initialLectureId,
}: TutorWorkspaceProps) {
  const mockMode = isMockModeEnabled();

  const [lectures, setLectures] = useState<Lecture[]>(() =>
    mockMode ? lecturesData : []
  );
  const [scopeId, setScopeId] = useState(() => {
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
  const abortRef = useRef<AbortController | null>(null);
  const [chatSession, setChatSession] = useState(() => typeof window === "undefined" ? "" : new URLSearchParams(location.search).get("thread") || "");
  const [archived,setArchived]=useState<{id:string; title:string}[]>([]);
  const [notice,setNotice]=useState("");
  async function manageThread(id:string,change:{title?:string;archived?:boolean}|null){
    const url="/api/v1/tutor/threads/"+encodeURIComponent(id);
    const params={lecture_id:scopeId};
    try{
      if(change) await apiClient.patch(url,change,{params});
      else await apiClient.delete(url,{params});
      setThreads(await fetchThreads(scopeId));
      setArchived((await apiClient.get("/api/v1/tutor/threads",{params:{...params,archived:true}})).data);
      if(!change || change.archived) handleResetChat();
      else if(change.archived===false) selectChat(id);
    }catch(err){setHistoryError(extractApiErrorMessage(err).message);}
  }
  const [threads, setThreads] = useState<{id: string; title: string}[]>([]);
  const [loading, setLoading] = useState(!mockMode);
  function selectChat(id: string, scope = scopeId) {
    abortRef.current?.abort();
    setIsResponding(false);
    setMessages(initialTutorMessages);
    setLoading(!mockMode);
    const url=new URL(location.href);
    url.searchParams.set("lectureId",scope);
    if(id) url.searchParams.set("thread",id); else url.searchParams.delete("thread");
    window.history.replaceState(null,"",url);
    setArchived([]);setNotice("");
    setScopeId(scope);
    setChatSession(id);
    setInput("");
  }
  const [tutorMode, setTutorMode] = useState<TutorMode>("lecture");
  const [responseStyle, setResponseStyle] =
    useState<TutorResponseStyle>("explanation");
  const [messages, setMessages] = useState<TutorMessage[]>(initialTutorMessages);
  const [input, setInput] = useState("");
  const [isResponding, setIsResponding] = useState(false);
  const [historyError, setHistoryError] = useState("");

  const bottomRef = useRef<HTMLDivElement | null>(null);

  useEffect(() => {
    return () => abortRef.current?.abort();
  }, []);

  useEffect(() => {
    if (mockMode) {
      return;
    }

    let cancelled = false;
    void fetchLectures()
      .then((loaded) => {
        if (!cancelled) {
          setLectures(loaded);
        }
      })
      .catch(() => {
        // Ignore non-critical lecture scope fetch failures.
      });

    return () => {
      cancelled = true;
    };
  }, [mockMode]);

  useEffect(() => {
    if (mockMode) {
      return;
    }

    let cancelled = false;
    void apiClient.get("/api/v1/tutor/threads",{params:{lecture_id:scopeId,archived:true}})
      .then(res=>{if(!cancelled)setArchived(res.data);}).catch(()=>{});
    void fetchThreads(scopeId).then((list) => {
      if (cancelled) return [];
      setThreads(list);
      const current = chatSession || list[0]?.id || "default";
      if (!chatSession) setChatSession(current);
      return fetchTutorHistory(scopeId, current);
    })
      .then((history) => {
        if (!cancelled) {
          setMessages(history.length > 0 ? history : initialTutorMessages);
          setHistoryError("");
        }
      })
      .catch((err) => {
        if (!cancelled) {
          setLoading(false);
          if (!chatSession) setChatSession("default");
          setHistoryError(extractApiErrorMessage(err).message);
        }
      }).finally(() => { if (!cancelled && chatSession) setLoading(false); });

    return () => {
      cancelled = true;
    };
  }, [mockMode, scopeId, chatSession]);

  useEffect(() => {
    if (typeof bottomRef.current?.scrollIntoView === "function") {
      bottomRef.current.scrollIntoView({ behavior: "smooth" });
    }
  }, [messages, isResponding]);

  function handleResetChat() {
    abortRef.current?.abort();
    setIsResponding(false);
    selectChat(crypto.randomUUID());
    setMessages(initialTutorMessages);
  }

  async function handleSendMessage(text: string, style=responseStyle) {
    const trimmed = text.trim();
    if (loading || !trimmed || isResponding) {
      return;
    }

    abortRef.current?.abort();
    const controller = new AbortController();
    abortRef.current = controller;

    const nextOrdinal = messages.length + 1;
    const userMsg: TutorMessage = {
      id: `u-${chatSession}-${nextOrdinal}`,
      role: "user",
      content: trimmed,
      timestamp: "Just now",
      mode: tutorMode,
      responseStyle,
    };

    setMessages((prev) => [...prev, userMsg]);
    setInput("");
    setIsResponding(true);

    try {
      const reply = await askTutor(
        {
          question: trimmed,
          threadId: chatSession,
          lectureId: scopeId === "all" ? undefined : scopeId,
          mode: tutorMode,
          responseStyle: style,
        },
        controller.signal
      );

      if (controller.signal.aborted) return;
      setThreads(prev => [{id: chatSession, title: prev.find(t=>t.id===chatSession)?.title || trimmed.slice(0,80)}, ...prev.filter(t => t.id !== chatSession)]);
      const aiMsg: TutorMessage = {
        id: `a-${chatSession}-${nextOrdinal + 1}`,
        role: "assistant",
        content: reply.answer,
        timestamp: "Just now",
        mode: reply.mode ?? tutorMode,
        responseStyle: reply.responseStyle ?? style,
        citations: reply.citations,
      };
      setMessages((prev) => [...prev, aiMsg]);
    } catch (err) {
      if (controller.signal.aborted) {
        return;
      }
      const normalized = extractApiErrorMessage(err);
      setMessages((prev) => [
        ...prev,
        {
          id: `err-${chatSession}-${nextOrdinal + 1}`,
          role: "assistant",
          content: `Could not reach tutor endpoint: ${normalized.message}`,
          timestamp: "Just now",
        },
      ]);
    } finally {
      if (!controller.signal.aborted) setIsResponding(false);
    }
  }

  function handleSubmit(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    void handleSendMessage(input);
  }

  function handleTextareaKeyDown(event: KeyboardEvent<HTMLTextAreaElement>) {
    if (event.key === "Enter" && !event.shiftKey) {
      event.preventDefault();
      void handleSendMessage(input);
    }
  }

  const selected = lectures.find(l=>l.id===scopeId);
  const prompts =
    mockMode ? suggestedPromptsByScope[scopeId] ?? suggestedPromptsByScope.all :
      selected ? ["Summarize the main points", "What are the key concepts?", ...selected.summary.split(/[.!?]/).filter(s=>s.trim().length>15).slice(0,2).map(s=>"Explain “"+s.trim().slice(0,90)+"”")] :
      lectures.length ? ["Summarize the main points", "What are the key concepts?"] : [];

  return (
    <div className="space-y-6">
      <div className="flex flex-col gap-3 sm:flex-row sm:items-center sm:justify-between">
        <div>
          <h1 className="text-3xl font-bold text-foreground">AI Tutor</h1>
          <p className="mt-1.5 text-muted-foreground">
            Ask questions grounded in your uploaded lectures with source citations.
            {!mockMode && " If cloud processing is enabled, Gemini can receive your question and relevant excerpts. Choose local-only in Settings to opt out."}
          </p>
        </div>

        {!mockMode && <details className="text-sm">
          <summary className="cursor-pointer">Manage chats</summary>
          <div className="mt-2 flex flex-wrap gap-2">
            {threads.some(t=>t.id===chatSession) && <>
              <Button variant="outline" size="sm" disabled={isResponding} onClick={()=>{
                const title=window.prompt("Conversation name");if(title?.trim())void manageThread(chatSession,{title});
              }}>Rename</Button>
              <Button variant="outline" size="sm" disabled={isResponding} onClick={()=>void manageThread(chatSession,{archived:true})}>Archive</Button>
              <Button variant="outline" size="sm" disabled={isResponding} onClick={()=>{if(window.confirm("Permanently delete this chat?"))void manageThread(chatSession,null);}}>Delete chat</Button>
            </>}
            {archived.map(t=><Button key={t.id} variant="outline" size="sm" onClick={()=>void manageThread(t.id,{archived:false})}>Restore {t.title.slice(0,30)}</Button>)}
            {!threads.length && !archived.length && "Your saved chats will appear here."}
          </div>
        </details>}
        {threads.length > 0 && <select aria-label="Conversation" className="max-w-64 border rounded-lg bg-background p-2" value={chatSession}
          onChange={event => selectChat(event.target.value)}>
          {!threads.some(t => t.id === chatSession) && <option value={chatSession}>New conversation</option>}
          {threads.map(t => <option key={t.id} value={t.id}>{t.title}</option>)}
        </select>}
        <Button
          type="button"
          variant="outline"
          size="sm"
          onClick={handleResetChat}
          className="self-start sm:self-auto"
        >
          <RotateCcw size={15} />
          New Chat
        </Button>
      </div>

      <div className="grid gap-6 lg:grid-cols-4">
        <Card className="h-fit rounded-2xl py-5 shadow-sm lg:col-span-1">
          <CardHeader className="px-5">
            <CardTitle className="text-sm font-semibold">Tutor Mode &amp; Scope</CardTitle>
          </CardHeader>

          <CardContent className="space-y-5 px-5">
            <div className="space-y-2">
              <p className="text-xs font-semibold uppercase tracking-wide text-muted-foreground">
                Grounding Mode
              </p>
              <div className="grid grid-cols-2 gap-1.5">
                <Button
                  type="button"
                  size="xs"
                  variant={tutorMode === "lecture" ? "default" : "outline"}
                  onClick={() => setTutorMode("lecture")}
                >
                  Lecture-Based
                </Button>
                <Button
                  type="button"
                  size="xs"
                  variant={tutorMode === "general" ? "default" : "outline"}
                  onClick={() => setTutorMode("general")}
                >
                  General Mode
                </Button>
              </div>
              <p className="text-[11px] leading-4 text-muted-foreground">
                {tutorMode === "lecture"
                  ? "Strictly grounded in your uploaded lectures with explicit gaps if missing."
                  : "Blends your cited lecture notes with broader subject context."}
              </p>
            </div>

            <div className="space-y-1.5 border-t border-border pt-4">
              <label
                htmlFor="tutor-style"
                className="text-xs font-semibold uppercase tracking-wide text-muted-foreground"
              >
                Answer Style
              </label>
              <select
                id="tutor-style"
                value={responseStyle}
                onChange={(e) =>
                  setResponseStyle(e.target.value as TutorResponseStyle)
                }
                className="h-8 w-full rounded-lg border border-input bg-background px-2.5 text-xs text-foreground"
              >
                {TUTOR_RESPONSE_STYLES.map((style) => (
                  <option key={style.value} value={style.value}>
                    {style.label}
                  </option>
                ))}
              </select>
            </div>

            <div className="space-y-1.5 border-t border-border pt-4">
              <Button
                type="button"
                variant={scopeId === "all" ? "default" : "ghost"}
                size="sm"
                onClick={() => selectChat("", "all")}
                className="w-full justify-start rounded-lg"
              >
                <Sparkles size={15} />
                All Lectures
              </Button>

              {lectures.map((lecture) => (
                <Button
                  key={lecture.id}
                  type="button"
                  variant={scopeId === lecture.id ? "default" : "ghost"}
                  size="sm"
                  onClick={() => selectChat("", lecture.id)}
                  className="h-auto w-full justify-start rounded-lg py-2 text-left"
                >
                  <BookOpen size={15} className="shrink-0" />
                  <span className="truncate">{lecture.title}</span>
                </Button>
              ))}
            </div>

            <div className="space-y-2 border-t border-border pt-4">
              <p className="text-xs font-semibold uppercase tracking-wide text-muted-foreground">
                Suggested prompts
              </p>

              <div className="space-y-2">
                {prompts.map((prompt) => (
                  <button
                    key={prompt}
                    type="button"
                    onClick={() => void handleSendMessage(prompt)}
                    className="w-full rounded-xl border border-border bg-muted/30 p-2.5 text-left text-xs leading-5 text-foreground transition hover:border-primary/40 hover:bg-muted/60"
                  >
                    {prompt}
                  </button>
                ))}
              </div>
            </div>
          </CardContent>
        </Card>

        <Card className="order-first lg:order-none flex h-[min(70dvh,600px)] min-w-0 flex-col rounded-2xl py-0 shadow-sm lg:col-span-3">
          {notice && <p role="status">{notice}</p>}
          {!mockMode && !lectures.length && <Link href="/lectures/upload" className="underline">Upload a lecture for source-based help</Link>}
          {historyError && (
            <p
              role="alert"
              className="mx-5 mt-4 rounded-lg border border-destructive/30 bg-destructive/10 px-3 py-2 text-xs text-destructive"
            >
              Could not load conversation history: {historyError}
            </p>
          )}
          <div className="flex-1 space-y-5 overflow-y-auto p-5">
            {messages.map((message) => {
              const isUser = message.role === "user";
              return (
                <div
                  key={message.id}
                  className={`flex gap-3 ${isUser ? "flex-row-reverse" : ""}`}
                >
                  <Avatar className="mt-0.5 shrink-0">
                    <AvatarFallback
                      className={
                        isUser
                          ? "bg-primary text-xs font-semibold text-primary-foreground"
                          : "bg-primary/10 text-xs font-semibold text-primary"
                      }
                    >
                      {isUser ? "YOU" : "AI"}
                    </AvatarFallback>
                  </Avatar>

                  <div
                    className={`max-w-[82%] space-y-2 rounded-2xl px-4 py-3 text-sm leading-6 ${
                      isUser
                        ? "bg-primary text-primary-foreground"
                        : "border border-border bg-muted/40 text-foreground"
                    }`}
                  >
                    <p className="whitespace-pre-line break-words">{message.content}</p>
                    {!isUser && message.responseStyle==="hint" && <Button disabled={isResponding} size="sm" variant="outline"
                      onClick={()=>void handleSendMessage("Explain that step and show the answer.","explanation")}>Reveal explanation</Button>}
                    {!mockMode && !isUser && message.citations?.[0]?.lectureId && message.responseStyle!=="hint" &&
                      <Button variant="outline" size="sm" onClick={async()=>{
                        const ref=message.citations?.[0];if(!ref)return;
                        try{
                          await apiClient.post("/api/v1/flashcards",{lectureId:ref.lectureId,
                            front:messages.slice(0,messages.indexOf(message)).reverse().find(m=>m.role==="user")?.content.slice(0,2000)||ref.reference,
                            back:message.content.slice(0,4000),sourceRef:ref.reference,deck:"Tutor practice"});
                          setNotice("Saved to Tutor practice in Flashcards.");
                        }catch(err){setNotice(extractApiErrorMessage(err).message);}
                      }}>Save as card</Button>}

                    {!isUser && message.mode && (
                      <div className="flex flex-wrap gap-1.5 pt-0.5">
                        <Badge variant="outline" className="text-[10px] uppercase">
                          {message.mode === "general"
                            ? "General + Lecture"
                            : "Lecture Grounded"}
                        </Badge>
                      </div>
                    )}

                    {message.citations && message.citations.length > 0 && (
                      <div className="flex flex-wrap gap-1.5 pt-1">
                        {message.citations.map((citation) => (
                          <Link
                            key={`${message.id}-${citation.lectureId}-${citation.reference}`}
                            title={citation.quote}
                            href={`/lectures/${citation.lectureId}${citation.segmentId ? `#source-${encodeURIComponent(citation.segmentId)}` : ""}`}
                          >
                            <Badge variant="secondary" className="hover:bg-primary/15">
                              {citation.lectureTitle} · {citation.reference}
                            </Badge>
                          </Link>
                        ))}
                      </div>
                    )}
                  </div>
                </div>
              );
            })}

            {isResponding && (
              <div className="flex items-center gap-3 text-sm text-muted-foreground">
                <Avatar className="shrink-0">
                  <AvatarFallback className="bg-primary/10 text-xs font-semibold text-primary">
                    AI
                  </AvatarFallback>
                </Avatar>
                <span className="inline-flex items-center gap-2 rounded-2xl border border-border bg-muted/40 px-4 py-2.5">
                  <Loader2 size={15} className="animate-spin text-primary" />
                  Searching lecture notes...
                </span>
              </div>
            )}

            <div ref={bottomRef} />
          </div>

          <form
            onSubmit={handleSubmit}
            className="flex items-end gap-2 border-t border-border bg-card p-4"
          >
            <Textarea
              value={input}
              disabled={loading}
              onChange={(event) => setInput(event.target.value)}
              onKeyDown={handleTextareaKeyDown}
              placeholder="Ask a question about your lectures (Enter to send, Shift+Enter for new line)..."
              className="max-h-32 min-h-11 resize-none"
            />
            <Button
              type="submit"
              size="icon"
              disabled={!input.trim() || isResponding}
              aria-label="Send message"
              className="h-11 w-11 shrink-0 rounded-xl"
            >
              <Send size={17} />
            </Button>
          </form>
        </Card>
      </div>
    </div>
  );
}
