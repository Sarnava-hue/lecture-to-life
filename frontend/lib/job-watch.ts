import {workspaceKey} from "./api-client";

const foreground = new Set<string>();
const prefix = "job-";

export function trackJob(id: string) {
  try { sessionStorage.setItem(workspaceKey(prefix + id), String(Date.now())); }
  catch { /* Processing continues on the server. */ }
}

export function clearJob(id: string) {
  try { sessionStorage.removeItem(workspaceKey(prefix + id)); } catch { /* Storage unavailable */ }
}

export function setForeground(id:string, active:boolean) {
  if (active) foreground.add(id);
  else foreground.delete(id);
}

export function watchedJobs() {
  try {
    const base = workspaceKey(prefix);
    return Object.keys(sessionStorage).filter(k=>k.startsWith(base)).map(k=>k.slice(base.length))
      .filter(id=>/^\d+$/.test(id) && !foreground.has(id));
  } catch { return []; }
}
