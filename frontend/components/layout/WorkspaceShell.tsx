"use client";

import { useEffect, useRef, useState, useSyncExternalStore, type ReactNode } from "react";
import { usePathname, useRouter } from "next/navigation";
import JobMonitor from "./JobMonitor";
import StudyTimer from "./StudyTimer";
import Sidebar from "@/components/layout/Sidebar";
import Navbar from "@/components/layout/Navbar";
import { Skeleton } from "@/components/ui/skeleton";
import { SESSION_MARKER, getAccessToken, hasBrowserSession, rotateAccessToken, clearAccessToken, isMockModeEnabled } from "@/lib/api-client";

function subscribeAuthStore(callback: () => void): () => void {
  window.addEventListener("auth:updated", callback);
  window.addEventListener("auth:unauthorized", callback);
  window.addEventListener("storage", callback);
  return () => {
    window.removeEventListener("auth:updated", callback);
    window.removeEventListener("auth:unauthorized", callback);
    window.removeEventListener("storage", callback);
  };
}

function getHasTokenSnapshot(): boolean {
  return Boolean(getAccessToken());
}

export default function WorkspaceShell({ children }: { children: ReactNode }) {
  const pathname = usePathname();
  const router = useRouter();
  const mockMode = isMockModeEnabled();

  const [openPathname, setOpenPathname] = useState<string | null>(null);
  const hasToken = useSyncExternalStore(
    subscribeAuthStore,
    getHasTokenSnapshot,
    () => null
  );
  const [authError, setAuthError] = useState(false);
  const authReady = mockMode || hasToken;
  const mobileNavOpen = openPathname === pathname;
  const panel = useRef<HTMLDivElement>(null);

  useEffect(() => {
    function syncAccount(event: StorageEvent) {
      if (event.key === SESSION_MARKER && event.oldValue !== event.newValue) {
        window.location.reload();
      }
    }
    window.addEventListener("storage", syncAccount);
    return () => window.removeEventListener("storage", syncAccount);
  }, []);

  useEffect(() => {
    if (!mockMode && hasToken === false) {
      const redirect = () => {
        clearAccessToken();
        const next = location.pathname + location.search + location.hash;
        router.replace(`/login?next=${encodeURIComponent(next)}`);
      };
      if (!hasBrowserSession()) return redirect();
      let active = true;
      void rotateAccessToken().then(token => {
        if (active && !token) redirect();
      }).catch(() => { if (active) setAuthError(true); });
      return () => { active = false; };
    }
  }, [hasToken, mockMode, pathname, router]);

  useEffect(() => {
    if (!mobileNavOpen) {
      return;
    }

    const trigger = document.activeElement;
    panel.current?.querySelector<HTMLElement>("button,a")?.focus();
    const previousOverflow = document.body.style.overflow;
    document.body.style.overflow = "hidden";

    function handleKeyDown(event: KeyboardEvent) {
      if (event.key === "Tab" && panel.current) {
        const focusable = Array.from(panel.current.querySelectorAll<HTMLElement>("button:not(:disabled), a[href]"));
        const first = focusable[0];
        const last = focusable.at(-1);
        if (event.shiftKey && document.activeElement === first) {
          event.preventDefault();
          last?.focus();
        } else if (!event.shiftKey && document.activeElement === last) {
          event.preventDefault();
          first?.focus();
        }
      }
      if (event.key === "Escape") {
        setOpenPathname(null);
      }
    }

    window.addEventListener("keydown", handleKeyDown);
    return () => {
      document.body.style.overflow = previousOverflow;
      if (trigger instanceof HTMLElement) trigger.focus();
      window.removeEventListener("keydown", handleKeyDown);
    };
  }, [mobileNavOpen]);

  return (
    <div className="flex min-h-screen bg-background text-foreground">
      <a href="#workspace-content" className="sr-only focus:not-sr-only focus:fixed focus:z-50 focus:bg-background focus:p-3">Skip to study content</a>
      <div className="hidden md:block md:w-64 md:shrink-0">
        <div className="sticky top-0 h-screen">
          <Sidebar />
        </div>
      </div>

      {mobileNavOpen && (
        <div
          className="fixed inset-0 z-50 flex md:hidden"
          ref={panel}
          role="dialog"
          aria-modal="true"
          aria-label="Mobile navigation"
        >
          <div
            className="fixed inset-0 bg-black/45 backdrop-blur-xs"
            onClick={() => setOpenPathname(null)}
          />
          <div className="relative z-10 h-full w-72 max-w-[85vw] shadow-xl">
            <Sidebar onClose={() => setOpenPathname(null)} />
          </div>
        </div>
      )}

      <div inert={mobileNavOpen} className="flex min-w-0 flex-1 flex-col">
        {authReady && !mockMode && <StudyTimer />}
        {authReady && <Navbar onOpenMobileNav={() => setOpenPathname(pathname)} />}

        <main id="workspace-content" tabIndex={-1} className="mx-auto w-full max-w-[1440px] flex-1 p-4 md:p-6 lg:p-8">
          {authError && !authReady && <button onClick={() => window.location.reload()}>Could not reach your workspace. Retry</button>}
          {authReady && !mockMode && <JobMonitor />}
          {authReady ? (
            children
          ) : (
            <div className="space-y-6">
              <div className="space-y-2">
                <Skeleton className="h-8 w-56" />
                <Skeleton className="h-4 w-80 max-w-full" />
              </div>
              <div className="grid gap-4 sm:grid-cols-2 xl:grid-cols-4">
                {[1, 2, 3, 4].map((slot) => (
                  <Skeleton key={slot} className="h-36 rounded-2xl" />
                ))}
              </div>
              <Skeleton className="h-64 rounded-2xl" />
            </div>
          )}
        </main>
      </div>
    </div>
  );
}
