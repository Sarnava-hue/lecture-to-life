import type {
  ExplanationLevel,
  FlashcardMastery,
  Lecture,
  LectureStatus,
  QuizScorePoint,
  StudyNoteAnnotation,
  StudyNoteHighlight,
  SubjectMasteryPoint,
  SummaryMode,
  TutorCitation,
  TutorMode,
  TutorResponseStyle,
  WeeklyStudyPoint,
} from "@/types/study";

export interface HealthResponse {
  status: string;
}

export interface LoginRequest {
  email: string;
  password: string;
}

export interface RegisterRequest {
  name: string;
  email: string;
  password: string;
}

export interface UserProfile {
  id: string;
  name: string;
  email: string;
  is_active?: boolean;
  fieldOfStudy?: string;
  bio?: string;
  dailyCardsGoal?: number;
  dailyStudyMinutesGoal?: number;
  preferredQuizDifficulty?: "Easy" | "Medium" | "Hard" | string;
  preferredExplanationLevel?:
    | "Beginner"
    | "Intermediate"
    | "Advanced"
    | "University Exam"
    | string;
  createdAt?: string | null;
}

export interface AuthResponse {
  access_token: string;
  refresh_token?: string | null;
  session_id?: string | null;
  token_type: string;
  user?: UserProfile;
}

export interface UserProfileUpdateRequest {
  name?: string;
  email?: string;
  fieldOfStudy?: string;
  bio?: string;
  dailyCardsGoal?: number;
  dailyStudyMinutesGoal?: number;
  preferredQuizDifficulty?: "Easy" | "Medium" | "Hard";
  preferredExplanationLevel?:
    | "Beginner"
    | "Intermediate"
    | "Advanced"
    | "University Exam";
}

export interface ChangePasswordRequest {
  currentPassword: string;
  newPassword: string;
}

export interface ForgotPasswordRequest {
  email: string;
}

export interface ResetPasswordRequest {
  token: string;
  newPassword: string;
}

export interface UserSessionItem {
  id: string;
  userAgent: string;
  ipAddress: string;
  createdAt: string;
  lastActiveAt: string;
  expiresAt: string;
  isCurrent: boolean;
}

export interface MessageResponse {
  message: string;
}

export type GenerationTarget = "summary" | "flashcards" | "quiz" | "conceptMap";

export interface UploadLectureMetadata {
  title: string;
  subject: string;
  targets: GenerationTarget[];
  subjectId?: string | null;
  courseId?: string | null;
  folderId?: string | null;
  tags?: string[];
  allowDuplicate?: boolean;
}

export interface UpdateLectureRequest {
  title?: string;
  subject?: string;
  subjectId?: number | null;
  courseId?: number | null;
  folderId?: number | null;
  tags?: string[];
  isArchived?: boolean;
}

export interface LectureFilterParams {
  subject_id?: string;
  course_id?: string;
  folder_id?: string;
  tag?: string;
  source_type?: string;
  status?: string;
  q?: string;
}

export interface SubjectItem {
  id: string;
  name: string;
  color: string;
  description: string;
  lectureCount: number;
}

export interface CourseItem {
  id: string;
  subjectId?: string | null;
  subjectName?: string | null;
  code: string;
  title: string;
  instructor: string;
  term: string;
  lectureCount: number;
}

export interface FolderItem {
  id: string;
  name: string;
  parentId?: string | null;
  subjectId?: string | null;
  lectureCount: number;
}

export interface TagItem {
  id: string;
  name: string;
  color: string;
  lectureCount: number;
}

export interface UploadLectureResponse {
  lecture_id: string;
  status: LectureStatus;
  job_id?: string | null;
  message?: string;
}

export interface LectureStatusResponse {
  lecture_id: string;
  status: LectureStatus;
  progress?: number;
  error?: string;
  job_id?: string | null;
  stage?: string | null;
  attempts?: number | null;
  max_attempts?: number | null;
  queue_backend?: string | null;
}

export interface CreateFlashcardRequest {
  lectureId: string;
  front: string;
  back: string;
  hint?: string;
}

export interface ReviewFlashcardRequest {
  flashcardId: string;
  rating: "again" | "hard" | "good" | "easy";
  nextMastery: FlashcardMastery;
  nextReviewLabel: string;
}

export interface CheckQuizQuestionRequest {
  quizId: string;
  questionId: string;
  selectedIndex: number;
}

export interface QuizQuestionResult {
  questionId: string;
  selectedIndex?: number | null;
  correctIndex: number;
  isCorrect: boolean;
  explanation: string;
  sourceRef: string;
}

export interface SubmitQuizRequest {
  quizId: string;
  answers: Record<string, number>;
  elapsedSeconds: number;
}

export interface SubmitQuizResponse {
  quizId: string;
  scorePercent: number;
  correctCount: number;
  totalQuestions: number;
  results?: QuizQuestionResult[];
}

export interface TutorAskRequest {
  question: string;
  lectureId?: string;
  mode?: TutorMode;
  responseStyle?: TutorResponseStyle;
}

export interface TutorAskResponse {
  answer: string;
  citations: TutorCitation[];
  mode?: TutorMode;
  responseStyle?: TutorResponseStyle;
}

export interface SummarizeLectureRequest {
  mode: SummaryMode;
  explanationLevel?: ExplanationLevel;
  regenerate?: boolean;
}

export interface GenerateStudyNoteRequest {
  lectureId: string;
  summaryMode?: SummaryMode;
  explanationLevel?: ExplanationLevel;
  title?: string;
}

export interface UpdateStudyNoteRequest {
  title?: string;
  summaryMode?: SummaryMode;
  explanationLevel?: ExplanationLevel;
  summaryText?: string;
  importantConcepts?: string[];
  keyFacts?: string[];
  examPoints?: string[];
  revisionPoints?: string[];
  highlights?: StudyNoteHighlight[];
  annotations?: StudyNoteAnnotation[];
  customMarkdown?: string;
}

export interface ProgressAnalyticsResponse {
  weeklyStudy: WeeklyStudyPoint[];
  quizTrend: QuizScorePoint[];
  subjectMastery: SubjectMasteryPoint[];
  recentLectures: Lecture[];
  totalLectures?: number;
  totalStudyMinutes?: number;
  totalFlashcards: number;
  flashcardsDue?: number;
  totalQuizzes: number;
  averageQuizScore?: number | null;
  streakDays?: number;
}

export interface RecentTopic {
  lectureId: string;
  lectureTitle: string;
  subject: string;
  activityType: string;
  studiedAt: string;
}

export interface RecommendedActivity {
  id: string;
  title: string;
  description: string;
  category: string;
  href: string;
  priority: "high" | "medium" | "low";
}

export interface UpcomingRevision {
  lectureId: string;
  lectureTitle: string;
  subject: string;
  dueCount: number;
  reason: string;
  href: string;
}

export interface ContinueLearning {
  lectureId: string;
  title: string;
  subject: string;
  sourceType: string;
  duration: string;
  progressPercent: number;
  lastActivityAt: string;
  href: string;
}

export interface DashboardSummaryResponse {
  userName: string;
  totalLectures: number;
  totalMaterials: number;
  totalStudyMinutes: number;
  generatedNotes: number;
  flashcardsDue: number;
  totalFlashcards: number;
  masteredFlashcards: number;
  totalQuizzes: number;
  totalQuizAttempts: number;
  averageQuizScore: number | null;
  streakDays: number;
  cardsReviewedToday?: number;
  studyMinutesToday?: number;
  dailyCardsGoal?: number;
  dailyStudyMinutesGoal?: number;
  learningProgressPercent: number;
  recentLectures: Lecture[];
  recentlyStudiedTopics: RecentTopic[];
  recommendedActivities: RecommendedActivity[];
  upcomingRevisions: UpcomingRevision[];
  continueLearning: ContinueLearning | null;
  weeklyStudy: WeeklyStudyPoint[];
  subjectMastery: SubjectMasteryPoint[];
}
