"use client";

import { useState, useSyncExternalStore, type FormEvent } from "react";
import Link from "next/link";
import { ArrowLeft, CheckCircle2, Eye, EyeOff, KeyRound, Loader2 } from "lucide-react";
import { Button } from "@/components/ui/button";
import {
  Card,
  CardContent,
  CardDescription,
  CardFooter,
  CardHeader,
  CardTitle,
} from "@/components/ui/card";
import { Input } from "@/components/ui/input";
import { extractApiErrorMessage } from "@/lib/api-client";
import { confirmPasswordReset } from "@/lib/services/study-service";

const emptySubscribe = () => () => {};

function readTokenFromUrl(): string {
  return new URLSearchParams(window.location.search).get("token") ?? "";
}

export default function ResetPasswordPage() {
  const urlToken = useSyncExternalStore(
    emptySubscribe,
    readTokenFromUrl,
    () => ""
  );
  const [tokenDraft, setTokenDraft] = useState<string | null>(null);
  const token = tokenDraft ?? urlToken;
  const [newPassword, setNewPassword] = useState("");
  const [confirmPassword, setConfirmPassword] = useState("");
  const [showPassword, setShowPassword] = useState(false);
  const [submitting, setSubmitting] = useState(false);
  const [error, setError] = useState("");
  const [doneMessage, setDoneMessage] = useState("");

  async function handleSubmit(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    setError("");

    if (!token.trim()) {
      setError("A valid reset token is required.");
      return;
    }
    if (newPassword.length < 8) {
      setError("New password must be at least 8 characters.");
      return;
    }
    if (newPassword !== confirmPassword) {
      setError("Passwords do not match.");
      return;
    }

    setSubmitting(true);
    try {
      const response = await confirmPasswordReset(token.trim(), newPassword);
      setDoneMessage(response.message);
    } catch (err) {
      setError(extractApiErrorMessage(err).message);
    } finally {
      setSubmitting(false);
    }
  }

  return (
    <Card className="rounded-2xl py-6 shadow-md">
      <CardHeader className="px-6">
        <CardTitle className="text-xl font-bold">Choose a new password</CardTitle>
        <CardDescription>
          Setting a new password will also sign out any previously active sessions.
        </CardDescription>
      </CardHeader>

      <CardContent className="px-6">
        {doneMessage ? (
          <div className="space-y-4">
            <div className="flex items-start gap-3 rounded-xl border border-emerald-500/30 bg-emerald-500/10 p-4 text-sm text-emerald-700 dark:text-emerald-300">
              <CheckCircle2 size={18} className="mt-0.5 shrink-0" />
              <p className="font-medium">{doneMessage}</p>
            </div>
            <Button
              render={<Link href="/login" />}
              nativeButton={false}
              className="h-10 w-full rounded-xl font-semibold"
            >
              Continue to Sign In
            </Button>
          </div>
        ) : (
          <form onSubmit={handleSubmit} className="space-y-4">
            <div className="space-y-1.5">
              <label htmlFor="reset-token" className="text-xs font-medium">
                Reset Token
              </label>
              <Input
                id="reset-token"
                value={token}
                onChange={(event) => setTokenDraft(event.target.value)}
                placeholder="Paste reset token"
                required
              />
            </div>

            <div className="space-y-1.5">
              <label htmlFor="reset-new-password" className="text-xs font-medium">
                New Password
              </label>
              <div className="relative">
                <Input
                  id="reset-new-password"
                  type={showPassword ? "text" : "password"}
                  value={newPassword}
                  onChange={(event) => setNewPassword(event.target.value)}
                  placeholder="At least 8 characters"
                  className="pr-9"
                  required
                />
                <button
                  type="button"
                  onClick={() => setShowPassword((prev) => !prev)}
                  aria-label={showPassword ? "Hide password" : "Show password"}
                  className="absolute right-2.5 top-1/2 -translate-y-1/2 text-muted-foreground hover:text-foreground"
                >
                  {showPassword ? <EyeOff size={16} /> : <Eye size={16} />}
                </button>
              </div>
            </div>

            <div className="space-y-1.5">
              <label
                htmlFor="reset-confirm-password"
                className="text-xs font-medium"
              >
                Confirm New Password
              </label>
              <Input
                id="reset-confirm-password"
                type={showPassword ? "text" : "password"}
                value={confirmPassword}
                onChange={(event) => setConfirmPassword(event.target.value)}
                placeholder="Re-enter new password"
                required
              />
            </div>

            {error && (
              <p
                role="alert"
                className="rounded-lg border border-destructive/30 bg-destructive/10 px-3 py-2 text-xs text-destructive"
              >
                {error}
              </p>
            )}

            <Button
              type="submit"
              disabled={submitting}
              className="h-10 w-full rounded-xl font-semibold"
            >
              {submitting ? (
                <Loader2 size={16} className="animate-spin" />
              ) : (
                <KeyRound size={16} />
              )}
              Update Password
            </Button>
          </form>
        )}
      </CardContent>

      <CardFooter className="justify-center bg-transparent px-6 pt-3 text-xs text-muted-foreground">
        <Link
          href="/login"
          className="inline-flex items-center gap-1.5 font-medium text-primary hover:underline"
        >
          <ArrowLeft size={14} />
          Back to Sign In
        </Link>
      </CardFooter>
    </Card>
  );
}
