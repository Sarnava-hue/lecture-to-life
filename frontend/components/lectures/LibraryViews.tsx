"use client";

import Link from "next/link";
import { useState } from "react";
import { workspaceKey, workspaceSearches } from "@/lib/api-client";
import { Button } from "@/components/ui/button";
import type { Lecture } from "@/types/study";
import type { FolderItem } from "@/types/api";

export function folderPath(folders: FolderItem[], id: string) {
  const parts: string[] = [];
  const seen = new Set<string>();
  let current = folders.find(f => f.id === id);
  while (current && !seen.has(current.id)) {
    seen.add(current.id);
    parts.unshift(current.name);
    const parent = current.parentId;
    current = parent ? folders.find(f => f.id === parent) : undefined;
  }
  return parts.join(" / ");
}

export function matchesLibraryQuery(lecture: Lecture, text: string) {
  return [lecture.title, lecture.filename, lecture.subject, lecture.summary, ...(lecture.tags ?? [])]
    .some(field => field?.toLowerCase().includes(text));
}

export function useLibraryQuery() {
  const [query, setQuery] = useState(() => {
    if (typeof window === "undefined") return "";
    try {
      const key = workspaceKey("library-search");
      return workspaceSearches.get(key) ?? sessionStorage.getItem(key) ?? "";
    } catch { return ""; }
  });
  function change(value: string) {
    setQuery(value);
    try {
      workspaceSearches.set(workspaceKey("library-search"), value);
    } catch { /* This view still works with browser storage disabled. */ }
  }
  return [query, change] as const;
}

export default function LibraryViews({ organize, query }: { organize: boolean; query: string }) {
  const [message, setMessage] = useState("");
  return <div className="flex flex-wrap items-center gap-2">
    <nav aria-label="Library views" className="inline-flex rounded-lg border bg-card p-1">
      {["Study", "Organize"].map((label, index) => {
        const active = organize === Boolean(index);
        return <Link key={label} href={index ? "/materials" : "/lectures"}
          aria-current={active ? "page" : undefined}
          className={"rounded-md px-4 py-2 text-sm font-medium " + (active ? "bg-primary text-primary-foreground" : "hover:bg-muted")}>
          {label}
        </Link>;
      })}
    </nav>
    <Button size="sm" variant="ghost" onClick={() => {
      try {
        const key = workspaceKey("library-search");
        if (query.trim()) sessionStorage.setItem(key, query);
        else sessionStorage.removeItem(key);
        setMessage(query.trim() ? "Search saved for this tab." : "Saved search removed.");
      } catch { setMessage("Browser storage unavailable."); }
    }}>{query.trim() ? "Save search in tab" : "Forget saved search"}</Button>
    <span className="text-xs" role="status">{message}</span>
  </div>;
}
