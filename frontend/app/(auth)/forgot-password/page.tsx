"use client";

import { useState, type FormEvent } from "react";
import Link from "next/link";
import { ArrowLeft, CheckCircle2, Loader2, Mail } from "lucide-react";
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
import { requestPasswordReset } from "@/lib/services/study-service";

export default function ForgotPasswordPage() {
  const [email, setEmail] = useState("");
  const [submitting, setSubmitting] = useState(false);
  const [error, setError] = useState("");
  const [submittedMessage, setSubmittedMessage] = useState("");

  async function handleSubmit(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    setError("");
    if (!email.includes("@")) {
      setError("Please enter a valid email address.");
      return;
    }

    setSubmitting(true);
    try {
      const response = await requestPasswordReset(email.trim());
      setSubmittedMessage(response.message);
    } catch (err) {
      setError(extractApiErrorMessage(err).message);
    } finally {
      setSubmitting(false);
    }
  }

  return (
    <Card className="rounded-2xl py-6 shadow-md">
      <CardHeader className="px-6">
        <CardTitle className="text-xl font-bold">Reset your password</CardTitle>
        <CardDescription>
          Enter your account email and we&apos;ll send a one-time password reset link.
        </CardDescription>
      </CardHeader>

      <CardContent className="px-6">
        {submittedMessage ? (
          <div className="space-y-4">
            <div className="flex items-start gap-3 rounded-xl border border-emerald-500/30 bg-emerald-500/10 p-4 text-sm text-emerald-700 dark:text-emerald-300">
              <CheckCircle2 size={18} className="mt-0.5 shrink-0" />
              <div className="space-y-1">
                <p className="font-medium">{submittedMessage}</p>
                <p className="text-xs opacity-90">
                  In local development without SMTP configured, check the FastAPI terminal output for the one-time reset link.
                </p>
              </div>
            </div>

            <Button
              render={<Link href="/reset-password" />}
              nativeButton={false}
              variant="outline"
              className="w-full rounded-xl"
            >
              Already have a reset token? Enter it here
            </Button>
          </div>
        ) : (
          <form onSubmit={handleSubmit} className="space-y-4">
            <div className="space-y-1.5">
              <label htmlFor="reset-email" className="text-xs font-medium">
                Email Address
              </label>
              <Input
                id="reset-email"
                type="email"
                value={email}
                onChange={(event) => setEmail(event.target.value)}
                placeholder="you@university.edu"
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
                <Mail size={16} />
              )}
              Send Reset Instructions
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
