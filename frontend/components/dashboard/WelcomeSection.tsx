import Link from "next/link";
import { ArrowRight, Flame, Sparkles, Upload } from "lucide-react";
import { Button } from "@/components/ui/button";

export interface WelcomeSectionProps {
  userName?: string;
  flashcardsDue?: number;
  streakDays?: number;
  continueHref?: string;
  continueTitle?: string;
}

export default function WelcomeSection({
  userName,
  flashcardsDue = 0,
  streakDays = 0,
  continueHref,
  continueTitle,
}: WelcomeSectionProps) {
  const firstName = userName?.trim().split(/\s+/)[0];

  return (
    <section className="relative overflow-hidden rounded-2xl bg-gradient-to-br from-indigo-600 via-indigo-600 to-violet-700 p-6 text-white shadow-sm dark:from-indigo-600 dark:to-indigo-900 md:p-8">
      <div className="flex flex-col gap-6 lg:flex-row lg:items-center lg:justify-between">
        <div className="max-w-2xl">
          <div className="flex flex-wrap items-center gap-3 text-indigo-100">
            <span className="inline-flex items-center gap-1.5 text-sm font-medium">
              <Sparkles size={16} />
              Personalized learning workspace
            </span>

            {streakDays > 0 && (
              <span className="inline-flex items-center gap-1 rounded-full bg-white/15 px-2.5 py-0.5 text-xs font-semibold text-white">
                <Flame size={13} />
                {streakDays}-day streak
              </span>
            )}
          </div>

          <h1 className="mt-3 text-2xl font-bold tracking-tight md:text-3xl">
            {firstName ? `Welcome back, ${firstName}.` : "Welcome back to your study workspace."}
          </h1>

          <p className="mt-2.5 max-w-xl text-sm leading-6 text-indigo-100 md:text-base">
            {flashcardsDue > 0
              ? `You have ${flashcardsDue} flashcard${flashcardsDue === 1 ? "" : "s"} due for review today. Keep your recall sharp or upload new material.`
              : "Upload lectures and recordings to generate structured summaries, concept maps, flashcards, quizzes, and cited AI tutoring."}
          </p>
        </div>

        <div className="flex flex-wrap items-center gap-3 shrink-0">
          {continueHref && continueTitle && (
            <Button
              render={<Link href={continueHref} />}
              nativeButton={false}
              size="lg"
              variant="outline"
              className="h-11 rounded-xl border-white/30 bg-white/10 px-4 text-sm font-semibold text-white hover:bg-white/20 hover:text-white"
            >
              <span className="max-w-44 truncate">Resume: {continueTitle}</span>
              <ArrowRight size={16} />
            </Button>
          )}

          <Button
            render={<Link href="/lectures/upload" />}
            nativeButton={false}
            size="lg"
            className="h-11 rounded-xl bg-white px-5 text-sm font-semibold text-indigo-700 shadow-sm hover:bg-indigo-50"
          >
            <Upload size={17} />
            Upload Lecture
          </Button>
        </div>
      </div>
    </section>
  );
}
