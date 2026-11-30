import {
  ApiError,
  apiClient,
  clearAccessToken,
  dispatchWorkspaceEvent,
  getRefreshToken,
  isMockModeEnabled,
  setAuthTokens,
} from "@/lib/api-client";
import {
  flashcardsData,
  initialTutorMessages,
  lecturesData,
  quizzesData,
  quizScoreTrendData,
  subjectMasteryData,
  weeklyStudyData,
} from "@/lib/mock-data";
import type {
  AuthResponse,
  ChangePasswordRequest,
  CheckQuizQuestionRequest,
  CourseItem,
  CreateFlashcardRequest,
  CreateStudyPlanTaskRequest,
  DashboardSummaryResponse,
  FolderItem,
  GenerateFlashcardsRequest,
  GenerateQuizRequest,
  GenerateStudyNoteRequest,
  GenerationTarget,
  HealthResponse,
  LectureFilterParams,
  LectureStatusResponse,
  LoginRequest,
  MessageResponse,
  ProgressAnalyticsResponse,
  QuizAttemptHistoryItem,
  QuizQuestionResult,
  RegisterRequest,
  ReviewFlashcardRequest,
  SubjectItem,
  SubmitQuizRequest,
  SubmitQuizResponse,
  SummarizeLectureRequest,
  TagItem,
  TutorAskRequest,
  TutorAskResponse,
  UpdateFlashcardRequest,
  UpdateLectureRequest,
  UpdateStudyNoteRequest,
  UpdateStudyPlanTaskRequest,
  UploadLectureMetadata,
  UploadLectureResponse,
  UserProfile,
  UserProfileUpdateRequest,
  UserSessionItem,
} from "@/types/api";
import type {
  Flashcard,
  Lecture,
  LectureSummaryVariant,
  ProcessingJob,
  Quiz,
  StudyNote,
  StudyPlanTask,
  TutorMessage,
} from "@/types/study";

const API_PREFIX = "/api/v1";

function delay(ms: number, signal?: AbortSignal): Promise<void> {
  return new Promise((resolve, reject) => {
    if (signal?.aborted) {
      reject(new DOMException("Aborted", "AbortError"));
      return;
    }

    const timer = setTimeout(() => {
      signal?.removeEventListener("abort", onAbort);
      resolve();
    }, ms);

    function onAbort() {
      clearTimeout(timer);
      reject(new DOMException("Aborted", "AbortError"));
    }

    signal?.addEventListener("abort", onAbort, { once: true });
  });
}

export async function checkBackendHealth(): Promise<{
  reachable: boolean;
  status: string;
}> {
  try {
    const response = await apiClient.get<HealthResponse>("/health", {
      timeout: 3000,
    });
    return {
      reachable: true,
      status: response.data?.status ?? "healthy",
    };
  } catch {
    return {
      reachable: false,
      status: "offline",
    };
  }
}

export async function loginUser(payload: LoginRequest): Promise<AuthResponse> {
  if (isMockModeEnabled()) {
    await delay(450);
    const mockAuth: AuthResponse = {
      access_token: "preview-mock-token",
      refresh_token: "preview-mock-refresh",
      token_type: "bearer",
      user: {
        id: "preview-user",
        name: "Anushka Dey",
        email: payload.email,
      },
    };
    setAuthTokens(mockAuth.access_token, mockAuth.refresh_token);
    dispatchWorkspaceEvent("auth:updated");
    return mockAuth;
  }

  const response = await apiClient.post<AuthResponse>(
    `${API_PREFIX}/auth/login`,
    payload
  );
  if (response.data.access_token) {
    setAuthTokens(response.data.access_token, response.data.refresh_token);
    dispatchWorkspaceEvent("auth:updated");
  }
  return response.data;
}

export async function registerUser(
  payload: RegisterRequest
): Promise<AuthResponse> {
  if (isMockModeEnabled()) {
    await delay(500);
    const mockAuth: AuthResponse = {
      access_token: "preview-mock-token",
      refresh_token: "preview-mock-refresh",
      token_type: "bearer",
      user: {
        id: "preview-user",
        name: payload.name,
        email: payload.email,
      },
    };
    setAuthTokens(mockAuth.access_token, mockAuth.refresh_token);
    dispatchWorkspaceEvent("auth:updated");
    return mockAuth;
  }

  const response = await apiClient.post<AuthResponse>(
    `${API_PREFIX}/auth/register`,
    payload
  );
  if (response.data.access_token) {
    setAuthTokens(response.data.access_token, response.data.refresh_token);
    dispatchWorkspaceEvent("auth:updated");
  }
  return response.data;
}

export async function logoutUser(): Promise<void> {
  try {
    if (!isMockModeEnabled()) {
      const refreshToken = getRefreshToken();
      await apiClient.post(`${API_PREFIX}/auth/logout`, {
        refresh_token: refreshToken,
      });
    }
  } catch {
    // Always clear client tokens even if server session already expired.
  } finally {
    clearAccessToken();
    dispatchWorkspaceEvent("auth:updated");
  }
}

export async function fetchCurrentUser(): Promise<UserProfile> {
  if (isMockModeEnabled()) {
    return {
      id: "preview-user",
      name: "Anushka Dey",
      email: "student@lecturetolife.app",
      fieldOfStudy: "Computer Science & AI",
      bio: "",
      dailyCardsGoal: 25,
      dailyStudyMinutesGoal: 45,
      preferredQuizDifficulty: "Medium",
      preferredExplanationLevel: "Intermediate",
    };
  }
  const response = await apiClient.get<UserProfile>(`${API_PREFIX}/auth/profile`);
  return response.data;
}

export async function updateUserProfile(
  payload: UserProfileUpdateRequest
): Promise<UserProfile> {
  if (isMockModeEnabled()) {
    return {
      id: "preview-user",
      name: payload.name ?? "Anushka Dey",
      email: payload.email ?? "student@lecturetolife.app",
      fieldOfStudy: payload.fieldOfStudy ?? "",
      bio: payload.bio ?? "",
      dailyCardsGoal: payload.dailyCardsGoal ?? 20,
      dailyStudyMinutesGoal: payload.dailyStudyMinutesGoal ?? 45,
      preferredQuizDifficulty: payload.preferredQuizDifficulty ?? "Medium",
      preferredExplanationLevel:
        payload.preferredExplanationLevel ?? "Intermediate",
    };
  }
  const response = await apiClient.patch<UserProfile>(
    `${API_PREFIX}/auth/profile`,
    payload
  );
  dispatchWorkspaceEvent("auth:updated");
  return response.data;
}

export async function changePassword(
  payload: ChangePasswordRequest
): Promise<MessageResponse> {
  const response = await apiClient.post<MessageResponse>(
    `${API_PREFIX}/auth/change-password`,
    payload
  );
  return response.data;
}

export async function requestPasswordReset(
  email: string
): Promise<MessageResponse> {
  const response = await apiClient.post<MessageResponse>(
    `${API_PREFIX}/auth/forgot-password`,
    { email }
  );
  return response.data;
}

export async function confirmPasswordReset(
  token: string,
  newPassword: string
): Promise<MessageResponse> {
  const response = await apiClient.post<MessageResponse>(
    `${API_PREFIX}/auth/reset-password`,
    { token, newPassword }
  );
  return response.data;
}

export async function fetchUserSessions(): Promise<UserSessionItem[]> {
  if (isMockModeEnabled()) {
    return [];
  }
  const response = await apiClient.get<UserSessionItem[]>(
    `${API_PREFIX}/auth/sessions`
  );
  return response.data;
}

export async function revokeUserSession(sessionId: string): Promise<void> {
  await apiClient.delete(`${API_PREFIX}/auth/sessions/${sessionId}`);
}

export async function logoutAllSessions(
  keepCurrent = true
): Promise<MessageResponse> {
  const response = await apiClient.post<MessageResponse>(
    `${API_PREFIX}/auth/logout-all`,
    { keepCurrent }
  );
  if (!keepCurrent) {
    clearAccessToken();
    dispatchWorkspaceEvent("auth:updated");
  }
  return response.data;
}

export async function fetchLectures(
  filters?: LectureFilterParams
): Promise<Lecture[]> {
  if (isMockModeEnabled()) {
    return lecturesData;
  }
  const response = await apiClient.get<Lecture[]>(`${API_PREFIX}/lectures`, {
    params: filters,
  });
  return response.data;
}

export async function updateLecture(
  lectureId: string,
  payload: UpdateLectureRequest
): Promise<Lecture> {
  if (isMockModeEnabled()) {
    const existing =
      lecturesData.find((item) => item.id === lectureId) ?? lecturesData[0];
    return {
      ...existing,
      title: payload.title ?? existing.title,
      subject: payload.subject ?? existing.subject,
      tags: payload.tags ?? existing.tags,
    };
  }
  const response = await apiClient.patch<Lecture>(
    `${API_PREFIX}/lectures/${lectureId}`,
    payload
  );
  dispatchWorkspaceEvent("lectures:updated");
  return response.data;
}

export async function fetchLecturePreviewBlob(
  lectureId: string
): Promise<{ blobUrl: string; contentType: string }> {
  const response = await apiClient.get<Blob>(
    `${API_PREFIX}/lectures/${lectureId}/preview`,
    { responseType: "blob" }
  );
  const contentType =
    String(response.headers?.["content-type"] ?? "") ||
    response.data.type ||
    "application/octet-stream";
  const blobUrl = URL.createObjectURL(response.data);
  return { blobUrl, contentType };
}

export async function fetchLectureById(id: string): Promise<Lecture | null> {
  if (isMockModeEnabled()) {
    return lecturesData.find((item) => item.id === id) ?? null;
  }
  try {
    const response = await apiClient.get<Lecture>(`${API_PREFIX}/lectures/${id}`);
    return response.data;
  } catch (err) {
    if (err instanceof ApiError && err.status === 404) {
      return null;
    }
    throw err;
  }
}

export async function uploadLecture(
  file: File,
  metadata: UploadLectureMetadata,
  options?: {
    onProgress?: (percent: number) => void;
    signal?: AbortSignal;
  }
): Promise<UploadLectureResponse> {
  if (isMockModeEnabled()) {
    options?.onProgress?.(25);
    await delay(650, options?.signal);
    options?.onProgress?.(58);
    await delay(750, options?.signal);
    options?.onProgress?.(85);
    return {
      lecture_id: "1",
      status: "processing",
      message: "Mock upload accepted",
    };
  }

  const formData = new FormData();
  formData.append("file", file);
  formData.append("title", metadata.title);
  formData.append("subject", metadata.subject);
  formData.append("targets", JSON.stringify(metadata.targets));
  if (metadata.subjectId) {
    formData.append("subject_id", metadata.subjectId);
  }
  if (metadata.courseId) {
    formData.append("course_id", metadata.courseId);
  }
  if (metadata.folderId) {
    formData.append("folder_id", metadata.folderId);
  }
  if (metadata.tags && metadata.tags.length > 0) {
    formData.append("tags", JSON.stringify(metadata.tags));
  }
  if (metadata.allowDuplicate) {
    formData.append("allow_duplicate", "true");
  }

  const response = await apiClient.post<UploadLectureResponse>(
    `${API_PREFIX}/lectures/upload`,
    formData,
    {
      headers: { "Content-Type": "multipart/form-data" },
      signal: options?.signal,
      onUploadProgress: (progressEvent) => {
        if (progressEvent.total && progressEvent.total > 0) {
          const pct = Math.min(
            95,
            Math.round((progressEvent.loaded / progressEvent.total) * 100)
          );
          options?.onProgress?.(pct);
        }
      },
    }
  );
  dispatchWorkspaceEvent("lectures:updated");
  return response.data;
}

export async function reprocessLecture(
  lectureId: string,
  targets?: GenerationTarget[]
): Promise<UploadLectureResponse> {
  if (isMockModeEnabled()) {
    return {
      lecture_id: lectureId,
      status: "processing",
      message: "Mock reprocess started",
    };
  }
  const response = await apiClient.post<UploadLectureResponse>(
    `${API_PREFIX}/lectures/${lectureId}/reprocess`,
    targets ? { targets } : undefined
  );
  dispatchWorkspaceEvent("lectures:updated");
  return response.data;
}

export async function downloadLectureFile(
  lectureId: string,
  filename: string
): Promise<void> {
  if (isMockModeEnabled()) {
    return;
  }
  const response = await apiClient.get<Blob>(
    `${API_PREFIX}/lectures/${lectureId}/download`,
    { responseType: "blob" }
  );
  const blobUrl = URL.createObjectURL(response.data);
  const anchor = document.createElement("a");
  anchor.href = blobUrl;
  anchor.download = filename || `lecture-${lectureId}`;
  document.body.appendChild(anchor);
  anchor.click();
  anchor.remove();
  URL.revokeObjectURL(blobUrl);
}

export async function generateFlashcards(
  payload: GenerateFlashcardsRequest
): Promise<Flashcard[]> {
  if (isMockModeEnabled()) {
    const lecture =
      lecturesData.find((item) => item.id === payload.lectureId) ??
      lecturesData[0];
    return [
      {
        id: `fc-gen-${Date.now()}`,
        lectureId: lecture.id,
        lectureTitle: lecture.title,
        subject: lecture.subject,
        front: `Key concept in ${payload.topic || lecture.title}`,
        back: lecture.keyTakeaways[0] || lecture.summary,
        topic: payload.topic || lecture.subject,
        difficulty: payload.difficulty || "Medium",
        mastery: "new",
        nextReviewLabel: "New card",
        isDue: true,
      },
    ];
  }
  const response = await apiClient.post<Flashcard[]>(
    `${API_PREFIX}/flashcards/generate`,
    payload
  );
  return response.data;
}

export async function updateFlashcard(
  flashcardId: string,
  payload: UpdateFlashcardRequest
): Promise<Flashcard> {
  if (isMockModeEnabled()) {
    const base =
      flashcardsData.find((c) => c.id === flashcardId) ?? flashcardsData[0];
    return { ...base, ...payload };
  }
  const response = await apiClient.patch<Flashcard>(
    `${API_PREFIX}/flashcards/${flashcardId}`,
    payload
  );
  return response.data;
}

export async function generateQuiz(
  payload: GenerateQuizRequest
): Promise<Quiz> {
  if (isMockModeEnabled()) {
    const base = quizzesData[0];
    return {
      ...base,
      id: `quiz-gen-${Date.now()}`,
      title: payload.topic
        ? `${base.lectureTitle} — ${payload.topic}`
        : base.title,
      difficulty: payload.difficulty ?? "Medium",
      quizMode: payload.mode ?? "practice",
      timeLimitSeconds: payload.timeLimitMinutes
        ? payload.timeLimitMinutes * 60
        : null,
    };
  }
  const response = await apiClient.post<Quiz>(
    `${API_PREFIX}/quizzes/generate`,
    payload
  );
  return response.data;
}

export async function fetchQuizAttempts(
  quizId?: string
): Promise<QuizAttemptHistoryItem[]> {
  if (isMockModeEnabled()) {
    return [];
  }
  const response = await apiClient.get<QuizAttemptHistoryItem[]>(
    `${API_PREFIX}/quizzes/attempts`,
    { params: quizId ? { quiz_id: quizId } : undefined }
  );
  return response.data;
}

export async function regenerateMindMap(lectureId: string): Promise<Lecture> {
  if (isMockModeEnabled()) {
    return (
      lecturesData.find((l) => l.id === lectureId) ?? lecturesData[0]
    );
  }
  const response = await apiClient.post<Lecture>(
    `${API_PREFIX}/lectures/${lectureId}/mind-map`
  );
  dispatchWorkspaceEvent("lectures:updated");
  return response.data;
}

export async function fetchPlannerTasks(
  statusFilter?: "pending" | "completed" | "skipped"
): Promise<StudyPlanTask[]> {
  if (isMockModeEnabled()) {
    return [];
  }
  const response = await apiClient.get<StudyPlanTask[]>(
    `${API_PREFIX}/planner/tasks`,
    { params: statusFilter ? { status: statusFilter } : undefined }
  );
  return response.data;
}

export async function createPlannerTask(
  payload: CreateStudyPlanTaskRequest
): Promise<StudyPlanTask> {
  const response = await apiClient.post<StudyPlanTask>(
    `${API_PREFIX}/planner/tasks`,
    payload
  );
  return response.data;
}

export async function autoScheduleStudyPlan(): Promise<StudyPlanTask[]> {
  if (isMockModeEnabled()) {
    return [];
  }
  const response = await apiClient.post<StudyPlanTask[]>(
    `${API_PREFIX}/planner/auto-schedule`
  );
  return response.data;
}

export async function updatePlannerTask(
  taskId: string,
  payload: UpdateStudyPlanTaskRequest
): Promise<StudyPlanTask> {
  const response = await apiClient.patch<StudyPlanTask>(
    `${API_PREFIX}/planner/tasks/${taskId}`,
    payload
  );
  return response.data;
}

export async function deletePlannerTask(taskId: string): Promise<void> {
  await apiClient.delete(`${API_PREFIX}/planner/tasks/${taskId}`);
}

export async function fetchLectureStatus(
  lectureId: string
): Promise<LectureStatusResponse> {
  if (isMockModeEnabled()) {
    return {
      lecture_id: lectureId,
      status: "ready",
      progress: 100,
      stage: "completed",
      attempts: 1,
      max_attempts: 3,
      queue_backend: "mock",
    };
  }
  const response = await apiClient.get<LectureStatusResponse>(
    `${API_PREFIX}/lectures/${lectureId}/status`
  );
  return response.data;
}

export async function fetchLectureJobs(
  lectureId: string
): Promise<ProcessingJob[]> {
  if (isMockModeEnabled()) {
    return [];
  }
  const response = await apiClient.get<ProcessingJob[]>(
    `${API_PREFIX}/lectures/${lectureId}/jobs`
  );
  return response.data;
}

export async function pollLectureStatus(
  lectureId: string,
  options?: {
    onTick?: (status: LectureStatusResponse) => void;
    signal?: AbortSignal;
    intervalMs?: number;
    maxAttempts?: number;
  }
): Promise<LectureStatusResponse> {
  if (isMockModeEnabled()) {
    await delay(1400, options?.signal);
    const done: LectureStatusResponse = {
      lecture_id: lectureId,
      status: "ready",
      progress: 100,
    };
    options?.onTick?.(done);
    return done;
  }

  const intervalMs = options?.intervalMs ?? 2000;
  const maxAttempts = options?.maxAttempts ?? 45;

  for (let attempt = 0; attempt < maxAttempts; attempt += 1) {
    const response = await apiClient.get<LectureStatusResponse>(
      `${API_PREFIX}/lectures/${lectureId}/status`,
      { signal: options?.signal }
    );
    options?.onTick?.(response.data);

    if (
      response.data.status === "ready" ||
      response.data.status === "failed"
    ) {
      return response.data;
    }

    await delay(intervalMs, options?.signal);
  }

  return {
    lecture_id: lectureId,
    status: "processing",
  };
}

export async function deleteLecture(lectureId: string): Promise<void> {
  if (isMockModeEnabled()) {
    return;
  }
  await apiClient.delete(`${API_PREFIX}/lectures/${lectureId}`);
  dispatchWorkspaceEvent("lectures:updated");
}

export async function fetchFlashcards(
  lectureId?: string
): Promise<Flashcard[]> {
  if (isMockModeEnabled()) {
    return lectureId
      ? flashcardsData.filter((c) => c.lectureId === lectureId)
      : flashcardsData;
  }
  const response = await apiClient.get<Flashcard[]>(
    `${API_PREFIX}/flashcards`,
    { params: lectureId ? { lecture_id: lectureId } : undefined }
  );
  return response.data;
}

export async function createFlashcard(
  payload: CreateFlashcardRequest
): Promise<Flashcard> {
  if (isMockModeEnabled()) {
    const lecture = lecturesData.find((item) => item.id === payload.lectureId);
    return {
      id: `fc-custom-${Date.now()}`,
      lectureId: lecture?.id ?? payload.lectureId,
      lectureTitle: lecture?.title ?? "Custom Deck",
      subject: lecture?.subject ?? "General",
      front: payload.front,
      back: payload.back,
      hint: payload.hint,
      mastery: "new",
      nextReviewLabel: "New card",
    };
  }

  const response = await apiClient.post<Flashcard>(
    `${API_PREFIX}/flashcards`,
    payload
  );
  return response.data;
}

export async function reviewFlashcard(
  payload: ReviewFlashcardRequest
): Promise<Flashcard | void> {
  if (isMockModeEnabled()) {
    return;
  }
  const response = await apiClient.post<Flashcard>(
    `${API_PREFIX}/flashcards/${payload.flashcardId}/review`,
    payload
  );
  return response.data;
}

export async function fetchQuizzes(lectureId?: string): Promise<Quiz[]> {
  if (isMockModeEnabled()) {
    return lectureId
      ? quizzesData.filter((q) => q.lectureId === lectureId)
      : quizzesData;
  }
  const response = await apiClient.get<Quiz[]>(`${API_PREFIX}/quizzes`, {
    params: lectureId ? { lecture_id: lectureId } : undefined,
  });
  return response.data;
}

export async function checkQuizQuestion(
  payload: CheckQuizQuestionRequest
): Promise<QuizQuestionResult> {
  if (isMockModeEnabled()) {
    const quiz = quizzesData.find((item) => item.id === payload.quizId);
    const question = quiz?.questions.find((q) => q.id === payload.questionId);
    const correctIndex = question?.correctIndex ?? 0;
    return {
      questionId: payload.questionId,
      selectedIndex: payload.selectedIndex ?? null,
      answerText: payload.answerText ?? null,
      correctIndex,
      isCorrect: payload.selectedIndex === correctIndex,
      explanation: question?.explanation ?? "",
      sourceRef: question?.sourceRef ?? "",
    };
  }

  const response = await apiClient.post<QuizQuestionResult>(
    `${API_PREFIX}/quizzes/${payload.quizId}/check`,
    {
      questionId: payload.questionId,
      selectedIndex: payload.selectedIndex,
      answerText: payload.answerText,
    }
  );
  return response.data;
}

export async function submitQuizAttempt(
  payload: SubmitQuizRequest
): Promise<SubmitQuizResponse> {
  if (isMockModeEnabled()) {
    const quiz = quizzesData.find((item) => item.id === payload.quizId);
    const total = quiz?.questions.length ?? 0;
    const results: QuizQuestionResult[] = (quiz?.questions ?? []).map((q) => {
      const selectedIndex = payload.answers[q.id];
      const correctIndex = q.correctIndex ?? 0;
      return {
        questionId: q.id,
        selectedIndex: selectedIndex ?? null,
        correctIndex,
        isCorrect: selectedIndex === correctIndex,
        explanation: q.explanation ?? "",
        sourceRef: q.sourceRef,
      };
    });
    const correct = results.filter((r) => r.isCorrect).length;
    return {
      quizId: payload.quizId,
      correctCount: correct,
      totalQuestions: total,
      scorePercent: total > 0 ? Math.round((correct / total) * 100) : 0,
      results,
    };
  }

  const response = await apiClient.post<SubmitQuizResponse>(
    `${API_PREFIX}/quizzes/${payload.quizId}/attempt`,
    payload
  );
  return response.data;
}

export async function askTutor(
  payload: TutorAskRequest,
  signal?: AbortSignal
): Promise<TutorAskResponse> {
  if (isMockModeEnabled()) {
    await delay(550, signal);
    const pool =
      !payload.lectureId || payload.lectureId === "all"
        ? lecturesData
        : lecturesData.filter((lecture) => lecture.id === payload.lectureId);

    const tokens = payload.question
      .toLowerCase()
      .split(/\W+/)
      .filter((word) => word.length > 3);

    let bestLecture = pool[0] ?? lecturesData[0];
    let bestSegment = bestLecture.segments[0];
    let bestScore = -1;

    for (const lecture of pool) {
      for (const segment of lecture.segments) {
        const haystack =
          `${lecture.title} ${segment.label} ${segment.text}`.toLowerCase();
        const score = tokens.reduce(
          (acc, token) => (haystack.includes(token) ? acc + 1 : acc),
          0
        );
        if (score > bestScore) {
          bestScore = score;
          bestLecture = lecture;
          bestSegment = segment;
        }
      }
    }

    return {
      answer: `Based on "${bestLecture.title}" (${bestSegment.label}): ${bestSegment.text}\n\nKey takeaway: ${bestLecture.keyTakeaways[0]}`,
      citations: [
        {
          lectureId: bestLecture.id,
          lectureTitle: bestLecture.title,
          reference: bestSegment.reference,
        },
      ],
    };
  }

  const response = await apiClient.post<TutorAskResponse>(
    `${API_PREFIX}/tutor/ask`,
    payload,
    { signal }
  );
  return response.data;
}

export async function fetchTutorHistory(
  lectureId?: string
): Promise<TutorMessage[]> {
  if (isMockModeEnabled()) {
    return initialTutorMessages;
  }
  const response = await apiClient.get<TutorMessage[]>(
    `${API_PREFIX}/tutor/history`,
    {
      params:
        lectureId && lectureId !== "all" ? { lecture_id: lectureId } : undefined,
    }
  );
  return response.data;
}

export async function fetchProgressAnalytics(): Promise<ProgressAnalyticsResponse> {
  if (isMockModeEnabled()) {
    return {
      weeklyStudy: weeklyStudyData,
      quizTrend: quizScoreTrendData,
      subjectMastery: subjectMasteryData,
      recentLectures: lecturesData,
      totalLectures: lecturesData.length,
      totalStudyMinutes: weeklyStudyData.reduce((s, p) => s + p.minutes, 0),
      totalFlashcards: flashcardsData.length,
      flashcardsDue: flashcardsData.filter((c) => c.mastery !== "mastered").length,
      totalQuizzes: quizzesData.length,
      averageQuizScore: 83,
      streakDays: 7,
    };
  }
  const response = await apiClient.get<ProgressAnalyticsResponse>(
    `${API_PREFIX}/progress`
  );
  return response.data;
}

export async function fetchDashboardSummary(): Promise<DashboardSummaryResponse> {
  if (isMockModeEnabled()) {
    const dueCards = flashcardsData.filter((c) => c.mastery !== "mastered");
    return {
      userName: "Anushka Dey",
      totalLectures: lecturesData.length,
      totalMaterials: lecturesData.length,
      totalStudyMinutes: weeklyStudyData.reduce((s, p) => s + p.minutes, 0),
      generatedNotes: lecturesData.length,
      flashcardsDue: dueCards.length,
      totalFlashcards: flashcardsData.length,
      masteredFlashcards: flashcardsData.filter((c) => c.mastery === "mastered").length,
      totalQuizzes: quizzesData.length,
      totalQuizAttempts: quizScoreTrendData.length,
      averageQuizScore: 83,
      streakDays: 7,
      cardsReviewedToday: 14,
      studyMinutesToday: 30,
      dailyCardsGoal: 25,
      dailyStudyMinutesGoal: 45,
      learningProgressPercent: 78,
      recentLectures: lecturesData,
      recentlyStudiedTopics: lecturesData.map((l) => ({
        lectureId: l.id,
        lectureTitle: l.title,
        subject: l.subject,
        activityType: "lecture_processed",
        studiedAt: l.uploadedAt,
      })),
      recommendedActivities: [
        {
          id: "mock-rec-1",
          title: `Review ${dueCards.length} due flashcards`,
          description: "Keep spaced-repetition intervals sharp.",
          category: "Flashcards",
          href: "/flashcards",
          priority: "high",
        },
      ],
      upcomingRevisions: [
        {
          lectureId: "1",
          lectureTitle: lecturesData[0].title,
          subject: lecturesData[0].subject,
          dueCount: 2,
          reason: "2 flashcards due for review",
          href: "/flashcards?lectureId=1",
        },
      ],
      continueLearning: {
        lectureId: lecturesData[0].id,
        title: lecturesData[0].title,
        subject: lecturesData[0].subject,
        sourceType: lecturesData[0].sourceType,
        duration: lecturesData[0].duration,
        progressPercent: 78,
        lastActivityAt: lecturesData[0].uploadedAt,
        href: `/lectures/${lecturesData[0].id}`,
      },
      weeklyStudy: weeklyStudyData,
      subjectMastery: subjectMasteryData,
    };
  }
  const response = await apiClient.get<DashboardSummaryResponse>(
    `${API_PREFIX}/dashboard`
  );
  return response.data;
}

export async function fetchSubjects(): Promise<SubjectItem[]> {
  if (isMockModeEnabled()) {
    return [];
  }
  const res = await apiClient.get<SubjectItem[]>(`${API_PREFIX}/subjects`);
  return res.data;
}

export async function createSubject(payload: {
  name: string;
  color?: string;
  description?: string;
}): Promise<SubjectItem> {
  const res = await apiClient.post<SubjectItem>(`${API_PREFIX}/subjects`, payload);
  return res.data;
}

export async function deleteSubject(subjectId: string): Promise<void> {
  await apiClient.delete(`${API_PREFIX}/subjects/${subjectId}`);
}

export async function fetchCourses(subjectId?: string): Promise<CourseItem[]> {
  if (isMockModeEnabled()) {
    return [];
  }
  const res = await apiClient.get<CourseItem[]>(`${API_PREFIX}/courses`, {
    params: subjectId ? { subject_id: subjectId } : undefined,
  });
  return res.data;
}

export async function createCourse(payload: {
  title: string;
  code?: string;
  instructor?: string;
  term?: string;
  subjectId?: number | null;
}): Promise<CourseItem> {
  const res = await apiClient.post<CourseItem>(`${API_PREFIX}/courses`, payload);
  return res.data;
}

export async function deleteCourse(courseId: string): Promise<void> {
  await apiClient.delete(`${API_PREFIX}/courses/${courseId}`);
}

export async function fetchFolders(): Promise<FolderItem[]> {
  if (isMockModeEnabled()) {
    return [];
  }
  const res = await apiClient.get<FolderItem[]>(`${API_PREFIX}/folders`);
  return res.data;
}

export async function createFolder(payload: {
  name: string;
  parentId?: number | null;
  subjectId?: number | null;
}): Promise<FolderItem> {
  const res = await apiClient.post<FolderItem>(`${API_PREFIX}/folders`, payload);
  return res.data;
}

export async function deleteFolder(folderId: string): Promise<void> {
  await apiClient.delete(`${API_PREFIX}/folders/${folderId}`);
}

export async function fetchTags(): Promise<TagItem[]> {
  if (isMockModeEnabled()) {
    return [];
  }
  const res = await apiClient.get<TagItem[]>(`${API_PREFIX}/tags`);
  return res.data;
}

export async function deleteTag(tagId: string): Promise<void> {
  await apiClient.delete(`${API_PREFIX}/tags/${tagId}`);
}

export async function summarizeLecture(
  lectureId: string,
  payload: SummarizeLectureRequest
): Promise<LectureSummaryVariant> {
  if (isMockModeEnabled()) {
    const base =
      lecturesData.find((l) => l.id === lectureId) ?? lecturesData[0];
    return {
      lectureId,
      mode: payload.mode,
      explanationLevel: payload.explanationLevel ?? "Intermediate",
      summary: `[${payload.mode.toUpperCase()}] ${base.summary}`,
      keyTakeaways: base.keyTakeaways,
      sections: base.segments.slice(0, 4).map((s) => ({
        heading: s.label,
        content: s.text,
        sourceRef: s.reference,
      })),
      updatedAt: new Date().toISOString(),
    };
  }
  const response = await apiClient.post<LectureSummaryVariant>(
    `${API_PREFIX}/lectures/${lectureId}/summarize`,
    payload
  );
  dispatchWorkspaceEvent("lectures:updated");
  return response.data;
}

export async function fetchStudyNotes(params?: {
  lectureId?: string;
  q?: string;
}): Promise<StudyNote[]> {
  if (isMockModeEnabled()) {
    const query = (params?.q ?? "").trim().toLowerCase();
    const mapped: StudyNote[] = lecturesData
      .filter((l) => !params?.lectureId || l.id === params.lectureId)
      .map((l) => ({
        id: `mock-note-${l.id}`,
        lectureId: l.id,
        lectureTitle: l.title,
        subject: l.subject,
        title: `${l.title} — Study Notes`,
        summaryMode: "detailed",
        explanationLevel: "Intermediate",
        summaryText: l.summary,
        sections: l.segments.map((s) => ({
          heading: s.label,
          subheading: s.reference,
          explanation: s.text,
          sourceRef: s.reference,
        })),
        definitions: [],
        importantConcepts: l.keyTakeaways.slice(0, 3),
        formulas: [],
        examples: [],
        comparisons: [],
        advantagesDisadvantages: [],
        keyFacts: l.keyTakeaways,
        examPoints: l.keyTakeaways.slice(0, 2),
        revisionPoints: l.segments.map((s) => `${s.reference}: ${s.label}`),
        sourceReferences: l.segments.map((s) => s.reference),
        highlights: [],
        annotations: [],
        customMarkdown: "",
        createdAt: l.uploadedAt,
        updatedAt: l.uploadedAt,
      }));
    if (!query) {
      return mapped;
    }
    return mapped.filter(
      (n) =>
        n.title.toLowerCase().includes(query) ||
        n.summaryText.toLowerCase().includes(query)
    );
  }
  const res = await apiClient.get<StudyNote[]>(`${API_PREFIX}/notes`, {
    params: {
      ...(params?.lectureId ? { lecture_id: params.lectureId } : {}),
      ...(params?.q ? { q: params.q } : {}),
    },
  });
  return res.data;
}

export async function generateStudyNote(
  payload: GenerateStudyNoteRequest
): Promise<StudyNote> {
  if (isMockModeEnabled()) {
    const base =
      lecturesData.find((l) => l.id === payload.lectureId) ?? lecturesData[0];
    return {
      id: `mock-note-${Date.now()}`,
      lectureId: base.id,
      lectureTitle: base.title,
      subject: base.subject,
      title: payload.title || `${base.title} — Study Notes`,
      summaryMode: payload.summaryMode ?? "detailed",
      explanationLevel: payload.explanationLevel ?? "Intermediate",
      summaryText: base.summary,
      sections: base.segments.map((s) => ({
        heading: s.label,
        subheading: s.reference,
        explanation: s.text,
        sourceRef: s.reference,
      })),
      definitions: [],
      importantConcepts: base.keyTakeaways.slice(0, 3),
      formulas: [],
      examples: [],
      comparisons: [],
      advantagesDisadvantages: [],
      keyFacts: base.keyTakeaways,
      examPoints: base.keyTakeaways.slice(0, 2),
      revisionPoints: base.segments.map((s) => `${s.reference}: ${s.label}`),
      sourceReferences: base.segments.map((s) => s.reference),
      highlights: [],
      annotations: [],
      customMarkdown: "",
      createdAt: new Date().toISOString(),
      updatedAt: new Date().toISOString(),
    };
  }
  const res = await apiClient.post<StudyNote>(
    `${API_PREFIX}/notes/generate`,
    payload
  );
  return res.data;
}

export async function updateStudyNote(
  noteId: string,
  payload: UpdateStudyNoteRequest
): Promise<StudyNote> {
  const res = await apiClient.patch<StudyNote>(
    `${API_PREFIX}/notes/${noteId}`,
    payload
  );
  return res.data;
}

export async function deleteStudyNote(noteId: string): Promise<void> {
  if (isMockModeEnabled()) {
    return;
  }
  await apiClient.delete(`${API_PREFIX}/notes/${noteId}`);
}

export async function downloadStudyNoteExport(
  noteId: string,
  format: "pdf" | "docx",
  filenameBase: string
): Promise<void> {
  if (isMockModeEnabled()) {
    return;
  }
  const response = await apiClient.get<Blob>(
    `${API_PREFIX}/notes/${noteId}/export`,
    {
      params: { format },
      responseType: "blob",
    }
  );
  const blobUrl = URL.createObjectURL(response.data);
  const anchor = document.createElement("a");
  anchor.href = blobUrl;
  anchor.download = `${filenameBase || "study-notes"}.${format}`;
  document.body.appendChild(anchor);
  anchor.click();
  anchor.remove();
  URL.revokeObjectURL(blobUrl);
}

export async function generateFlashcards(
  payload: GenerateFlashcardsRequest
): Promise<Flashcard[]> {
  if (isMockModeEnabled()) {
    const lecture =
      lecturesData.find((item) => item.id === payload.lectureId) ??
      lecturesData[0];
    return [
      {
        id: `fc-gen-${Date.now()}`,
        lectureId: lecture.id,
        lectureTitle: lecture.title,
        subject: lecture.subject,
        front: `Key concept in ${payload.topic || lecture.title}`,
        back: lecture.keyTakeaways[0] || lecture.summary,
        topic: payload.topic || lecture.subject,
        difficulty: payload.difficulty || "Medium",
        mastery: "new",
        nextReviewLabel: "New card",
        isDue: true,
      },
    ];
  }
  const response = await apiClient.post<Flashcard[]>(
    `${API_PREFIX}/flashcards/generate`,
    payload
  );
  return response.data;
}

export async function updateFlashcard(
  flashcardId: string,
  payload: UpdateFlashcardRequest
): Promise<Flashcard> {
  if (isMockModeEnabled()) {
    const base =
      flashcardsData.find((c) => c.id === flashcardId) ?? flashcardsData[0];
    return { ...base, ...payload };
  }
  const response = await apiClient.patch<Flashcard>(
    `${API_PREFIX}/flashcards/${flashcardId}`,
    payload
  );
  return response.data;
}

export async function generateQuiz(
  payload: GenerateQuizRequest
): Promise<Quiz> {
  if (isMockModeEnabled()) {
    const base = quizzesData[0];
    return {
      ...base,
      id: `quiz-gen-${Date.now()}`,
      title: payload.topic
        ? `${base.lectureTitle} — ${payload.topic}`
        : base.title,
      difficulty: payload.difficulty ?? "Medium",
      quizMode: payload.mode ?? "practice",
      timeLimitSeconds: payload.timeLimitMinutes
        ? payload.timeLimitMinutes * 60
        : null,
    };
  }
  const response = await apiClient.post<Quiz>(
    `${API_PREFIX}/quizzes/generate`,
    payload
  );
  return response.data;
}

export async function fetchQuizAttempts(
  quizId?: string
): Promise<QuizAttemptHistoryItem[]> {
  if (isMockModeEnabled()) {
    return [];
  }
  const response = await apiClient.get<QuizAttemptHistoryItem[]>(
    `${API_PREFIX}/quizzes/attempts`,
    { params: quizId ? { quiz_id: quizId } : undefined }
  );
  return response.data;
}

export async function regenerateMindMap(lectureId: string): Promise<Lecture> {
  if (isMockModeEnabled()) {
    return (
      lecturesData.find((l) => l.id === lectureId) ?? lecturesData[0]
    );
  }
  const response = await apiClient.post<Lecture>(
    `${API_PREFIX}/lectures/${lectureId}/mind-map`
  );
  dispatchWorkspaceEvent("lectures:updated");
  return response.data;
}

export async function fetchPlannerTasks(
  statusFilter?: "pending" | "completed" | "skipped"
): Promise<StudyPlanTask[]> {
  if (isMockModeEnabled()) {
    return [];
  }
  const response = await apiClient.get<StudyPlanTask[]>(
    `${API_PREFIX}/planner/tasks`,
    { params: statusFilter ? { status: statusFilter } : undefined }
  );
  return response.data;
}

export async function createPlannerTask(
  payload: CreateStudyPlanTaskRequest
): Promise<StudyPlanTask> {
  const response = await apiClient.post<StudyPlanTask>(
    `${API_PREFIX}/planner/tasks`,
    payload
  );
  return response.data;
}

export async function autoScheduleStudyPlan(): Promise<StudyPlanTask[]> {
  if (isMockModeEnabled()) {
    return [];
  }
  const response = await apiClient.post<StudyPlanTask[]>(
    `${API_PREFIX}/planner/auto-schedule`
  );
  return response.data;
}

export async function updatePlannerTask(
  taskId: string,
  payload: UpdateStudyPlanTaskRequest
): Promise<StudyPlanTask> {
  const response = await apiClient.patch<StudyPlanTask>(
    `${API_PREFIX}/planner/tasks/${taskId}`,
    payload
  );
  return response.data;
}

export async function deletePlannerTask(taskId: string): Promise<void> {
  await apiClient.delete(`${API_PREFIX}/planner/tasks/${taskId}`);
}
