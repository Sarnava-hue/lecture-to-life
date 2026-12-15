"use client";

import { useState } from "react";
import { apiClient, extractApiErrorMessage } from "@/lib/api-client";
import { Button } from "@/components/ui/button";
import { Input } from "@/components/ui/input";

type Week = {minutes: number[]; examDate: string | null; timezone: string; custom: boolean};
const url = "/api/v1/planner/availability";
const weekdays = ["Monday", "Tuesday", "Wednesday", "Thursday", "Friday", "Saturday", "Sunday"];

export default function Availability() {
  const [week, setWeek] = useState<Week>();
  const [message, setMessage] = useState("");
  const [busy, setBusy] = useState(false);
  async function update(form?: FormData) {
    setMessage("");
    setBusy(true);
    try {
      const result = form ? await apiClient.put<Week>(url, {
        minutes: form.has("reset") ? null : weekdays.map(day => Number(form.get(day))),
        examDate: form.get("exam") || null,
      }) : await apiClient.get<Week>(url);
      setWeek(result.data);
      if (form) setMessage("Availability saved. Existing tasks stay on their current dates.");
    } catch (err) { setMessage(extractApiErrorMessage(err).message); }
    finally { setBusy(false); }
  }
  return <details className="rounded-lg border p-4" onToggle={event=>{
    if (event.currentTarget.open && !week && !busy) void update();
  }}>
    <summary className="cursor-pointer font-medium">Weekly availability and exam date</summary>
    {week && <form key={JSON.stringify(week)} className="space-y-3 pt-3" onSubmit={e=>{
      e.preventDefault(); void update(new FormData(e.currentTarget));
    }}>
      <p className="text-sm">Minutes available per day in {week.timezone}. Use 0 for a day off. Auto-scheduling uses the next seven days up to the day before your exam.</p>
      <div className="grid grid-cols-2 gap-3 sm:grid-cols-4 xl:grid-cols-7">
        {weekdays.map((day,i) => <label key={day}>{day}
          <Input required type="number" name={day} min="0" max="480" defaultValue={week.minutes[i]} /></label>)}
      </div>
      <label className="block max-w-xs">Exam date (optional)<Input type="date" name="exam" defaultValue={week.examDate ?? ""} /></label>
      <label className="block"><input type="checkbox" name="reset" /> Use the daily goal from Settings for every day</label>
      <Button disabled={busy} type="submit">Save availability</Button>
    </form>}
    <p role="status">{message}</p>
  </details>;
}
