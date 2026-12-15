"use client";

import { useEffect, useState } from "react";
import { SharedReading, type SharedContent } from "@/components/lectures/SharePanel";
import { API_BASE_URL } from "@/lib/api-client";

export default function SharedPage() {
  const [content, setContent] = useState<SharedContent>();
  const [message, setMessage] = useState("Checking link…");
  useEffect(() => {
    let active = true;
    const controller = new AbortController();
    async function read() {
      try {
        const response = await fetch(API_BASE_URL + "/api/v1/shares/view", {
          method:"POST", credentials:"omit", headers:{"Content-Type":"application/json"},
          body: JSON.stringify({token:location.hash.slice(1)}), cache:"no-store",
          referrerPolicy:"no-referrer", signal: controller.signal,
        });
        if (!response.ok) throw Error();
        const data = await response.json();
        if (active) setContent(data);
      } catch {
        if (active) {setContent(undefined); setMessage("Reading unavailable. Check the link, expiry and your connection.");}
      }
    }
    void read();
    const refresh = () => { if (!document.hidden) void read(); };
    window.addEventListener("pageshow", refresh);
    document.addEventListener("visibilitychange",refresh);
    return () => {active=false; controller.abort(); window.removeEventListener("pageshow",refresh);
      document.removeEventListener("visibilitychange",refresh);};
  }, []);
  return <main className="mx-auto max-w-3xl px-4 py-10">
    {content ? <SharedReading content={content}/> : <p role="status">{message}</p>}
  </main>;
}
