"use client";

import { useEffect, useState, useSyncExternalStore, type FormEvent } from "react";
import { useRouter } from "next/navigation";
import {
  Activity,
  AlertCircle,
  CheckCircle2,
  KeyRound,
  Laptop,
  Loader2,
  LogOut,
  Monitor,
  Moon,
  Shield,
  Sun,
  Trash2,
} from "lucide-react";
import AccountEmail from "./AccountEmail";
import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import {
  Card,
  CardContent,
  CardDescription,
  CardHeader,
  CardTitle,
} from "@/components/ui/card";
import { Input } from "@/components/ui/input";
import { Skeleton } from "@/components/ui/skeleton";
import { Tabs, TabsContent, TabsList, TabsTrigger } from "@/components/ui/tabs";
import { Textarea } from "@/components/ui/textarea";
import {
  API_BASE_URL,
  clearAccessToken,
  dispatchWorkspaceEvent,
  extractApiErrorMessage,
  isMockModeEnabled,
} from "@/lib/api-client";
import {
  changePassword,
  downloadStudyArchive,
  checkBackendHealth,
  fetchCurrentUser,
  fetchUserSessions,
  logoutAllSessions,
  logoutUser,
  revokeUserSession,
  updateUserProfile,
} from "@/lib/services/study-service";
import type { UserSessionItem } from "@/types/api";

type ThemeChoice = "light" | "dark" | "system";

function subscribeThemeStorage(callback: () => void): () => void {
  window.addEventListener("theme-change", callback);
  window.addEventListener("storage", callback);
  return () => {
    window.removeEventListener("theme-change", callback);
    window.removeEventListener("storage", callback);
  };
}

function getStoredTheme(): ThemeChoice {
  try {
    const value = localStorage.getItem("theme");
    if (value === "light" || value === "dark") {
      return value;
    }
  } catch {
    // Ignore storage read errors.
  }
  return "system";
}

function formatSessionDate(isoValue: string): string {
  const parsed = Date.parse(isoValue);
  if (Number.isNaN(parsed)) {
    return isoValue;
  }
  return new Date(parsed).toLocaleString(undefined, {
    month: "short",
    day: "numeric",
    hour: "2-digit",
    minute: "2-digit",
  });
}

export default function SettingsPanel() {
  const router = useRouter();
  const mockMode = isMockModeEnabled();

  const [loadingProfile, setLoadingProfile] = useState(!mockMode);
  const [name, setName] = useState(mockMode ? "Anushka Dey" : "");
  const [email, setEmail] = useState(
    mockMode ? "student@lecturetolife.app" : ""
  );
  const [fieldOfStudy, setFieldOfStudy] = useState(
    mockMode ? "Computer Science & AI" : ""
  );
  const [bio, setBio] = useState("");
  const [dailyCardsGoal, setDailyCardsGoal] = useState("20");
  const [dailyMinutesGoal, setDailyMinutesGoal] = useState("45");
  const [quizDifficulty, setQuizDifficulty] = useState<"Easy" | "Medium" | "Hard">(
    "Medium"
  );
  const [explanationLevel, setExplanationLevel] = useState<
    "Beginner" | "Intermediate" | "Advanced" | "University Exam"
  >("Intermediate");

  const [savingProfile, setSavingProfile] = useState(false);
  const [localOnly, setLocalOnly] = useState(false);
  const [timezoneName, setTimezoneName] = useState("UTC");
  const [exportError, setExportError] = useState("");
  const [exporting, setExporting] = useState(false);
  const [profileError, setProfileError] = useState("");
  const [savedBanner, setSavedBanner] = useState(false);

  const [currentPassword, setCurrentPassword] = useState("");
  const [newPassword, setNewPassword] = useState("");
  const [confirmNewPassword, setConfirmNewPassword] = useState("");
  const [updatingPassword, setUpdatingPassword] = useState(false);
  const [passwordError, setPasswordError] = useState("");
  const [passwordSuccess, setPasswordSuccess] = useState("");

  const [sessions, setSessions] = useState<UserSessionItem[]>([]);
  const [loadingSessions, setLoadingSessions] = useState(!mockMode);
  const [sessionsError, setSessionsError] = useState("");
  const [revokingId, setRevokingId] = useState<string | null>(null);

  const [checkingHealth, setCheckingHealth] = useState(false);
  const [healthResult, setHealthResult] = useState<{
    reachable: boolean;
    status: string;
  } | null>(null);

  useEffect(() => {
    if (mockMode) {
      return;
    }

    let cancelled = false;
    void Promise.allSettled([fetchCurrentUser(), fetchUserSessions()])
      .then(([userRes, sessionsRes]) => {
        if (cancelled) {
          return;
        }
        if (userRes.status === "fulfilled") {
          const user = userRes.value;
          setLocalOnly(user.localOnly ?? false);
          setTimezoneName(user.timezoneName ?? "UTC");
          setName(user.name);
          setEmail(user.email);
          setFieldOfStudy(user.fieldOfStudy ?? "");
          setBio(user.bio ?? "");
          setDailyCardsGoal(String(user.dailyCardsGoal ?? 20));
          setDailyMinutesGoal(String(user.dailyStudyMinutesGoal ?? 45));
          if (
            user.preferredQuizDifficulty === "Easy" ||
            user.preferredQuizDifficulty === "Medium" ||
            user.preferredQuizDifficulty === "Hard"
          ) {
            setQuizDifficulty(user.preferredQuizDifficulty);
          }
          if (
            user.preferredExplanationLevel === "Beginner" ||
            user.preferredExplanationLevel === "Intermediate" ||
            user.preferredExplanationLevel === "Advanced" ||
            user.preferredExplanationLevel === "University Exam"
          ) {
            setExplanationLevel(user.preferredExplanationLevel);
          }
          setProfileError("");
        } else {
          setProfileError(extractApiErrorMessage(userRes.reason).message);
        }

        if (sessionsRes.status === "fulfilled") {
          setSessions(sessionsRes.value);
          setSessionsError("");
        } else {
          setSessionsError(extractApiErrorMessage(sessionsRes.reason).message);
        }
      })
      .finally(() => {
        if (!cancelled) {
          setLoadingProfile(false);
          setLoadingSessions(false);
        }
      });

    return () => {
      cancelled = true;
    };
  }, [mockMode]);

  const themeChoice = useSyncExternalStore<ThemeChoice>(
    subscribeThemeStorage,
    getStoredTheme,
    () => "system"
  );

  function applyTheme(choice: ThemeChoice) {
    try {
      if (choice === "system") {
        localStorage.removeItem("theme");
        const prefersDark = window.matchMedia(
          "(prefers-color-scheme: dark)"
        ).matches;
        document.documentElement.classList.toggle("dark", prefersDark);
      } else {
        localStorage.setItem("theme", choice);
        document.documentElement.classList.toggle("dark", choice === "dark");
      }
    } catch {
      // Ignore storage failures.
    }
    window.dispatchEvent(new Event("theme-change"));
  }

  async function handleSaveProfile(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    setProfileError("");
    setSavedBanner(false);

    if (name.trim().length < 2) {
      setProfileError("Name must be at least 2 characters.");
      return;
    }

    const cardsGoalNum = Math.min(200, Math.max(5, Number(dailyCardsGoal) || 20));
    const minutesGoalNum = Math.min(
      720,
      Math.max(5, Number(dailyMinutesGoal) || 45)
    );

    setSavingProfile(true);
    try {
      const updated = await updateUserProfile({
        name: name.trim(),
        fieldOfStudy: fieldOfStudy.trim(),
        bio: bio.trim(),
        dailyCardsGoal: cardsGoalNum,
        dailyStudyMinutesGoal: minutesGoalNum,
        preferredQuizDifficulty: quizDifficulty,
        localOnly, timezoneName,
        preferredExplanationLevel: explanationLevel,
      });
      setName(updated.name);
      setEmail(updated.email);
      setFieldOfStudy(updated.fieldOfStudy ?? "");
      setBio(updated.bio ?? "");
      setDailyCardsGoal(String(updated.dailyCardsGoal ?? cardsGoalNum));
      setDailyMinutesGoal(String(updated.dailyStudyMinutesGoal ?? minutesGoalNum));
      setSavedBanner(true);
      setTimeout(() => setSavedBanner(false), 3000);
    } catch (err) {
      setProfileError(extractApiErrorMessage(err).message);
    } finally {
      setSavingProfile(false);
    }
  }

  async function handleChangePassword(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    setPasswordError("");
    setPasswordSuccess("");

    if (newPassword.length < 8) {
      setPasswordError("New password must be at least 8 characters.");
      return;
    }
    if (newPassword !== confirmNewPassword) {
      setPasswordError("New passwords do not match.");
      return;
    }

    setUpdatingPassword(true);
    try {
      const res = await changePassword({
        currentPassword,
        newPassword,
      });
      setPasswordSuccess(res.message);
      setCurrentPassword("");
      setNewPassword("");
      setConfirmNewPassword("");
      if (!mockMode) {
        const refreshed = await fetchUserSessions();
        setSessions(refreshed);
      }
    } catch (err) {
      setPasswordError(extractApiErrorMessage(err).message);
    } finally {
      setUpdatingPassword(false);
    }
  }

  async function handleRevokeSession(session: UserSessionItem) {
    setRevokingId(session.id);
    setSessionsError("");
    try {
      await revokeUserSession(session.id);
      setSessions((prev) => prev.filter((item) => item.id !== session.id));
      if (session.isCurrent) {
        clearAccessToken();
        dispatchWorkspaceEvent("auth:updated");
        router.push("/login");
      }
    } catch (err) {
      setSessionsError(extractApiErrorMessage(err).message);
    } finally {
      setRevokingId(null);
    }
  }

  async function handleLogoutOtherDevices() {
    setSessionsError("");
    try {
      await logoutAllSessions(true);
      const refreshed = await fetchUserSessions();
      setSessions(refreshed);
    } catch (err) {
      setSessionsError(extractApiErrorMessage(err).message);
    }
  }

  async function handleSignOut() {
    await logoutUser();
    router.push("/login");
  }

  async function handleTestBackend() {
    setCheckingHealth(true);
    const result = await checkBackendHealth();
    setHealthResult(result);
    setCheckingHealth(false);
  }

  return (
    <div className="mx-auto max-w-4xl space-y-6">
      <div>
        <h1 className="text-3xl font-bold text-foreground">Settings</h1>
        <p className="mt-1.5 text-muted-foreground">
          Manage your student profile, study preferences, password, active sessions, and theme.
        </p>
      </div>

      <Tabs defaultValue="profile" className="space-y-5">
        <TabsList className="h-auto flex-wrap justify-start gap-1 bg-muted p-1">
          <TabsTrigger value="profile" className="px-3 py-1.5">
            Profile &amp; Goals
          </TabsTrigger>
          <TabsTrigger value="security" className="px-3 py-1.5">
            Security &amp; Sessions
          </TabsTrigger>
          <TabsTrigger value="appearance" className="px-3 py-1.5">
            Appearance
          </TabsTrigger>
          <TabsTrigger value="api" className="px-3 py-1.5">
            System Status
          </TabsTrigger>
        </TabsList>

        <TabsContent value="profile">
          <Card className="rounded-2xl py-6 shadow-sm">
            <CardHeader className="px-6">
              <CardTitle className="text-lg font-semibold">
                Student Profile &amp; Study Preferences
              </CardTitle>
              <CardDescription>
                Changes are saved directly to your account and personalize AI study tools.
              </CardDescription>
            </CardHeader>

            <CardContent className="px-6">
              {loadingProfile ? (
                <div className="space-y-4">
                  <Skeleton className="h-10 w-full" />
                  <Skeleton className="h-20 w-full" />
                  <Skeleton className="h-10 w-40" />
                </div>
              ) : (
                <form onSubmit={handleSaveProfile} className="space-y-5">
                  <div className="grid gap-4 sm:grid-cols-2">
                    <div className="space-y-1.5">
                      <label htmlFor="settings-name" className="text-xs font-medium">
                        Full Name
                      </label>
                      <Input
                        id="settings-name"
                        value={name}
                        onChange={(event) => setName(event.target.value)}
                        required
                      />
                    </div>

                    <div className="space-y-1.5">
                      <label htmlFor="settings-email" className="text-xs font-medium">
                        Email{!mockMode && " (change in Security & Sessions)"}
                      </label>
                      <Input
                        id="settings-email"
                        type="email"
                        value={email}
                        readOnly
                      />
                    </div>
                  </div>

                  <div className="grid gap-4 sm:grid-cols-2">
                    <div className="space-y-1.5">
                      <label htmlFor="settings-major" className="text-xs font-medium">
                        Field of Study / Major
                      </label>
                      <Input
                        id="settings-major"
                        value={fieldOfStudy}
                        onChange={(event) => setFieldOfStudy(event.target.value)}
                        placeholder="e.g. Computer Science & AI"
                      />
                    </div>

                    <div className="space-y-1.5">
                      <label
                        htmlFor="settings-explanation-level"
                        className="text-xs font-medium"
                      >
                        Preferred Explanation Depth
                      </label>
                      <select
                        id="settings-explanation-level"
                        value={explanationLevel}
                        onChange={(event) =>
                          setExplanationLevel(
                            event.target.value as
                              | "Beginner"
                              | "Intermediate"
                              | "Advanced"
                              | "University Exam"
                          )
                        }
                        className="h-9 w-full rounded-lg border border-input bg-background px-2.5 text-sm"
                      >
                        <option value="Beginner">Beginner</option>
                        <option value="Intermediate">Intermediate</option>
                        <option value="Advanced">Advanced</option>
                        <option value="University Exam">University Exam</option>
                      </select>
                    </div>
                  </div>

                  <div className="space-y-1.5">
                    <label htmlFor="settings-bio" className="text-xs font-medium">
                      Study Focus / Bio
                    </label>
                    <Textarea
                      id="settings-bio"
                      value={bio}
                      onChange={(event) => setBio(event.target.value)}
                      placeholder="Upcoming exams, courses, or learning goals..."
                      rows={3}
                    />
                  </div>

                  <div className="grid gap-4 sm:grid-cols-3">
                    <div className="space-y-1.5">
                      <label htmlFor="settings-cards" className="text-xs font-medium">
                        Daily Flashcard Goal
                      </label>
                      <Input
                        id="settings-cards"
                        type="number"
                        min={5}
                        max={200}
                        value={dailyCardsGoal}
                        onChange={(event) => setDailyCardsGoal(event.target.value)}
                      />
                    </div>

                    <div className="space-y-1.5">
                      <label htmlFor="settings-minutes" className="text-xs font-medium">
                        Daily Study Minutes Goal
                      </label>
                      <Input
                        id="settings-minutes"
                        type="number"
                        min={5}
                        max={720}
                        value={dailyMinutesGoal}
                        onChange={(event) => setDailyMinutesGoal(event.target.value)}
                      />
                    </div>

                    <div className="space-y-1.5">
                      <label
                        htmlFor="settings-difficulty"
                        className="text-xs font-medium"
                      >
                        Default Quiz Difficulty
                      </label>
                      <select
                        id="settings-difficulty"
                        value={quizDifficulty}
                        onChange={(event) =>
                          setQuizDifficulty(
                            event.target.value as "Easy" | "Medium" | "Hard"
                          )
                        }
                        className="h-9 w-full rounded-lg border border-input bg-background px-2.5 text-sm"
                      >
                        <option value="Easy">Easy</option>
                        <option value="Medium">Medium</option>
                        <option value="Hard">Hard</option>
                      </select>
                    </div>
                  </div>

                  <label className="flex gap-3 text-sm">
                    <input type="checkbox" checked={localOnly} onChange={e => setLocalOnly(e.target.checked)} />
                    <span>Use local processing only. After saving, new study requests use server-side extraction instead of Gemini. This may limit transcription and tutor responses. Work already running can finish.</span>
                  </label>
                  <label className="block text-sm font-medium">Study time zone
                    <Input value={timezoneName} onChange={e => setTimezoneName(e.target.value)} placeholder="Asia/Kolkata" />
                  </label>
                  <Button type="button" variant="outline" onClick={() => setTimezoneName(Intl.DateTimeFormat().resolvedOptions().timeZone)}>Use device time zone</Button>
                  {profileError && (
                    <p
                      role="alert"
                      className="flex items-center gap-2 rounded-lg border border-destructive/30 bg-destructive/10 px-3 py-2 text-xs text-destructive"
                    >
                      <AlertCircle size={14} />
                      {profileError}
                    </p>
                  )}

                  <div className="flex flex-wrap items-center gap-3 pt-1">
                    <Button type="submit" disabled={savingProfile}>
                      {savingProfile && <Loader2 size={14} className="animate-spin" />}
                      Save Profile &amp; Goals
                    </Button>

                    {savedBanner && (
                      <span className="inline-flex items-center gap-1.5 text-xs font-medium text-emerald-600 dark:text-emerald-400">
                        <CheckCircle2 size={15} />
                        Saved to your account
                      </span>
                    )}
                  </div>
                </form>
              )}
            </CardContent>
          </Card>
        </TabsContent>

        <TabsContent value="security" className="space-y-5">
          {!mockMode && (
            <Card>
              <CardHeader>
                <CardTitle>Download your study data</CardTitle>
                <CardDescription>
                  This private ZIP includes your profile, extracted text, notes, cards, quiz history, planner
                  and tutor conversations as JSON and JSON Lines. Download original files separately in Materials.
                  Archived lectures stay available until you permanently delete them.
                </CardDescription>
              </CardHeader>
              <CardContent>
                <Button variant="outline" disabled={exporting} onClick={async () => {
                  setExportError("");
                  setExporting(true);
                  try {
                    await downloadStudyArchive();
                  } catch {
                    setExportError("Could not export your data. Check your connection and try again.");
                  } finally {
                    setExporting(false);
                  }
                }}>{exporting ? "Preparing download…" : "Download private ZIP"}</Button>
                {exportError && <p role="alert" className="mt-2 text-sm text-destructive">{exportError}</p>}
              </CardContent>
            </Card>
          )}
          {!mockMode && <AccountEmail current={email} onVerified={address => {
            setEmail(address);
            setSessions(previous => previous.filter(session => session.isCurrent));
          }} />}
          <Card className="rounded-2xl py-6 shadow-sm">
            <CardHeader className="px-6">
              <CardTitle className="flex items-center gap-2 text-lg font-semibold">
                <KeyRound size={18} className="text-primary" />
                Change Password
              </CardTitle>
              <CardDescription>
                Updating your password automatically revokes your other active sessions.
              </CardDescription>
            </CardHeader>

            <CardContent className="px-6">
              <form onSubmit={handleChangePassword} className="space-y-4">
                <div className="grid gap-4 sm:grid-cols-3">
                  <div className="space-y-1.5">
                    <label
                      htmlFor="current-password"
                      className="text-xs font-medium"
                    >
                      Current Password
                    </label>
                    <Input
                      id="current-password"
                      type="password"
                      value={currentPassword}
                      onChange={(event) => setCurrentPassword(event.target.value)}
                      required
                    />
                  </div>
                  <div className="space-y-1.5">
                    <label htmlFor="new-password" className="text-xs font-medium">
                      New Password
                    </label>
                    <Input
                      id="new-password"
                      type="password"
                      value={newPassword}
                      onChange={(event) => setNewPassword(event.target.value)}
                      placeholder="Min 8 characters"
                      required
                    />
                  </div>
                  <div className="space-y-1.5">
                    <label
                      htmlFor="confirm-new-password"
                      className="text-xs font-medium"
                    >
                      Confirm New Password
                    </label>
                    <Input
                      id="confirm-new-password"
                      type="password"
                      value={confirmNewPassword}
                      onChange={(event) => setConfirmNewPassword(event.target.value)}
                      required
                    />
                  </div>
                </div>

                {passwordError && (
                  <p
                    role="alert"
                    className="rounded-lg border border-destructive/30 bg-destructive/10 px-3 py-2 text-xs text-destructive"
                  >
                    {passwordError}
                  </p>
                )}

                {passwordSuccess && (
                  <p className="inline-flex items-center gap-1.5 text-xs font-medium text-emerald-600 dark:text-emerald-400">
                    <CheckCircle2 size={15} />
                    {passwordSuccess}
                  </p>
                )}

                <div>
                  <Button type="submit" disabled={updatingPassword}>
                    {updatingPassword && (
                      <Loader2 size={14} className="animate-spin" />
                    )}
                    Update Password
                  </Button>
                </div>
              </form>
            </CardContent>
          </Card>

          <Card className="rounded-2xl py-6 shadow-sm">
            <CardHeader className="flex flex-col gap-3 px-6 sm:flex-row sm:items-center sm:justify-between">
              <div>
                <CardTitle className="flex items-center gap-2 text-lg font-semibold">
                  <Shield size={18} className="text-primary" />
                  Active Sessions
                </CardTitle>
                <CardDescription>
                  Inspect and revoke devices signed into your account.
                </CardDescription>
              </div>

              <div className="flex flex-wrap gap-2">
                {sessions.length > 1 && (
                  <Button
                    type="button"
                    variant="outline"
                    size="sm"
                    onClick={() => void handleLogoutOtherDevices()}
                  >
                    Sign Out Other Devices
                  </Button>
                )}
                <Button
                  type="button"
                  variant="outline"
                  size="sm"
                  onClick={() => void handleSignOut()}
                >
                  <LogOut size={14} />
                  Sign Out
                </Button>
              </div>
            </CardHeader>

            <CardContent className="space-y-3 px-6">
              {sessionsError && (
                <p
                  role="alert"
                  className="rounded-lg border border-destructive/30 bg-destructive/10 px-3 py-2 text-xs text-destructive"
                >
                  {sessionsError}
                </p>
              )}

              {loadingSessions ? (
                <Skeleton className="h-20 w-full" />
              ) : sessions.length === 0 ? (
                <p className="text-sm text-muted-foreground">
                  {mockMode
                    ? "Session management is disabled in offline preview mode."
                    : "No active sessions recorded."}
                </p>
              ) : (
                sessions.map((session) => (
                  <div
                    key={session.id}
                    className="flex flex-col justify-between gap-3 rounded-xl border border-border bg-muted/20 p-4 sm:flex-row sm:items-center"
                  >
                    <div className="flex min-w-0 items-start gap-3">
                      <div className="flex h-9 w-9 shrink-0 items-center justify-center rounded-lg bg-primary/10 text-primary">
                        <Laptop size={17} />
                      </div>
                      <div className="min-w-0">
                        <div className="flex flex-wrap items-center gap-2">
                          <p className="truncate text-sm font-medium text-foreground">
                            {session.userAgent}
                          </p>
                          {session.isCurrent && (
                            <Badge variant="default">Current</Badge>
                          )}
                        </div>
                        <p className="mt-0.5 text-xs text-muted-foreground">
                          IP: {session.ipAddress} · Last active{" "}
                          {formatSessionDate(session.lastActiveAt)}
                        </p>
                      </div>
                    </div>

                    <Button
                      type="button"
                      variant="ghost"
                      size="sm"
                      disabled={revokingId === session.id}
                      onClick={() => void handleRevokeSession(session)}
                      className="self-start text-muted-foreground hover:text-destructive sm:self-auto"
                    >
                      <Trash2 size={14} />
                      {revokingId === session.id ? "Revoking..." : "Revoke"}
                    </Button>
                  </div>
                ))
              )}
            </CardContent>
          </Card>
        </TabsContent>

        <TabsContent value="appearance">
          <Card className="rounded-2xl py-6 shadow-sm">
            <CardHeader className="px-6">
              <CardTitle className="text-lg font-semibold">Theme</CardTitle>
              <CardDescription>
                Choose how Lecture to Life looks across all study views.
              </CardDescription>
            </CardHeader>

            <CardContent className="grid gap-3 px-6 sm:grid-cols-3">
              {[
                { id: "light" as ThemeChoice, label: "Light", icon: Sun },
                { id: "dark" as ThemeChoice, label: "Dark", icon: Moon },
                { id: "system" as ThemeChoice, label: "System", icon: Monitor },
              ].map((option) => {
                const Icon = option.icon;
                const active = themeChoice === option.id;
                return (
                  <button
                    key={option.id}
                    type="button"
                    onClick={() => applyTheme(option.id)}
                    className={`flex items-center gap-3 rounded-xl border p-4 text-left text-sm font-medium transition ${
                      active
                        ? "border-primary bg-primary/10 text-primary"
                        : "border-border bg-card text-foreground hover:bg-muted/50"
                    }`}
                  >
                    <Icon size={18} />
                    <span>{option.label}</span>
                  </button>
                );
              })}
            </CardContent>
          </Card>
        </TabsContent>

        <TabsContent value="api">
          <Card className="rounded-2xl py-6 shadow-sm">
            <CardHeader className="px-6">
              <div className="flex items-center justify-between gap-2">
                <div>
                  <CardTitle className="text-lg font-semibold">
                    Backend Connection
                  </CardTitle>
                  <CardDescription className="mt-1">
                    API Base URL:{" "}
                    <code className="rounded bg-muted px-1.5 py-0.5 text-xs">
                      {API_BASE_URL}
                    </code>
                  </CardDescription>
                </div>
                <Badge variant={mockMode ? "secondary" : "default"}>
                  {mockMode ? "Mock Preview Mode" : "Live API Mode"}
                </Badge>
              </div>
            </CardHeader>

            <CardContent className="space-y-4 px-6">
              <div className="flex flex-wrap items-center gap-3">
                <Button
                  type="button"
                  variant="outline"
                  disabled={checkingHealth}
                  onClick={handleTestBackend}
                >
                  {checkingHealth ? (
                    <Loader2 size={15} className="animate-spin" />
                  ) : (
                    <Activity size={15} />
                  )}
                  Ping FastAPI /health
                </Button>

                {healthResult && (
                  <Badge
                    variant={healthResult.reachable ? "default" : "destructive"}
                  >
                    {healthResult.reachable
                      ? `Connected (${healthResult.status})`
                      : "Backend unreachable (check uvicorn & CORS)"}
                  </Badge>
                )}
              </div>
            </CardContent>
          </Card>
        </TabsContent>
      </Tabs>
    </div>
  );
}
