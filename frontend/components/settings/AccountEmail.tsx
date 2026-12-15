"use client";

import { useState, type FormEvent } from "react";
import { Button } from "@/components/ui/button";
import { Card, CardHeader, CardTitle, CardDescription, CardContent } from "@/components/ui/card";
import { Input } from "@/components/ui/input";
import { extractApiErrorMessage } from "@/lib/api-client";
import { requestEmailChange, confirmEmailChange } from "@/lib/services/study-service";

export default function AccountEmail({ current, onVerified }: {
  current: string;
  onVerified: (address: string) => void;
}) {
  const [address, setAddress] = useState("");
  const [password, setPassword] = useState("");
  const [code, setCode] = useState("");
  const [sent, setSent] = useState(false);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState("");
  const [notice, setNotice] = useState("");

  async function submit(event: FormEvent) {
    event.preventDefault();
    if (busy) return;
    setBusy(true);
    setError("");
    setNotice("");
    try {
      if (sent) {
        const updated = await confirmEmailChange(code.trim());
        onVerified(updated.email);
        setAddress("");
        setCode("");
        setSent(false);
        setNotice("Email updated. Your other devices have been signed out.");
      } else {
        await requestEmailChange(address.trim(), password);
        setSent(true);
        setPassword("");
        setNotice(`Enter the code sent to ${address}. It expires in 15 minutes.`);
      }
    } catch (err) {
      setError(extractApiErrorMessage(err).message);
    } finally {
      setBusy(false);
    }
  }

  return (
    <Card className="rounded-2xl py-6 shadow-sm">
      <CardHeader>
        <CardTitle>Change sign-in email</CardTitle>
        <CardDescription className="break-words">
          Keep signing in with {current} until you verify the new address. Verification signs out your other devices.
        </CardDescription>
      </CardHeader>
      <CardContent>
        <form onSubmit={submit} className="space-y-4">
          {sent ? (
            <label className="block text-sm">Verification code
              <Input autoComplete="one-time-code" required maxLength={128} value={code}
                onChange={e => setCode(e.target.value)} />
            </label>
          ) : (
            <div className="grid gap-4 sm:grid-cols-2">
              <label className="text-sm">New email
                <Input type="email" required autoComplete="email" value={address}
                  onChange={e => setAddress(e.target.value)} />
              </label>
              <label className="text-sm">Confirm current password
                <Input type="password" required autoComplete="current-password" value={password}
                  onChange={e => setPassword(e.target.value)} />
              </label>
            </div>
          )}
          {notice && <p role="status" className="text-sm">{notice}</p>}
          {error && <p role="alert" className="text-sm text-destructive">{error}</p>}
          <div className="flex flex-wrap gap-2">
            <Button type="submit" disabled={busy}>{sent ? "Verify email" : "Send verification code"}</Button>
            {sent && <Button type="button" variant="outline" disabled={busy} onClick={() => {
              setSent(false);
              setError("");
              setCode("");
              setNotice("");
            }}>Start again</Button>}
          </div>
        </form>
      </CardContent>
    </Card>
  );
}
