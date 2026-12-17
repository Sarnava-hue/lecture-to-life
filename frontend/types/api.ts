import type {
  ExplanationLevel,
  FlashcardMastery,
  Lecture,
  LectureStatus,
  QuizQuestionType,
  QuizScorePoint,
  StudyNoteAnnotation,
  StudyNoteHighlight,
  SubjectMasteryPoint,
  SummaryMode,
  TutorCitation,
  TutorMode,
  TutorResponseStyle,
  WeakArea,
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
  localOnly?: boolean;
  timezoneName?: string;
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
  localOnly?: boolean;
  timezoneName?: string;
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
  uploadKey?: string;
  captions?: File;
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
  include_archived?: boolean;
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
  can_recover?: boolean;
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
  deck?: string;
  lectureId: string;
  front: string;
  back: string;
  hint?: string;
  topic?: string;
  difficulty?: string;
  sourceRef?: string;
}

export interface UpdateFlashcardRequest {
  expectedUpdate?: string;
  suspended?: boolean;
  deck?: string;
  front?: string;
  back?: string;
  hint?: string;
  topic?: string;
  difficulty?: string;
  isBookmarked?: boolean;
  isKnown?: boolean;
}

export interface GenerateFlashcardsRequest {
  deck?: string;
  lectureId: string;
  topic?: string;
  difficulty?: string;
  count?: number;
}

export interface ReviewFlashcardRequest {
  reviewedAt?: string;
  previousEvent?: string;
  historyOnly?: boolean;
  taskId?: number;
  eventId?: string;
  expectedUpdate?: string;
  flashcardId: string;
  rating: import("./generated").ReviewRating;
  nextMastery: FlashcardMastery;
  nextReviewLabel: string;
}

export interface CheckQuizQuestionRequest {
  quizId: string;
  questionId: string;
  selectedIndex?: number | null;
  answerText?: string | null;
}

export interface QuizQuestionResult {
  prompt?: string;
  choices?: string[];
  needsReview?: boolean;
  selfAssessed?: boolean;
  disputed?: boolean;
  questionId: string;
  questionType?: QuizQuestionType;
  topic?: string;
  selectedIndex?: number | null;
  answerText?: string | null;
  correctIndex: number;
  correctAnswer?: string | null;
  isCorrect: boolean;
  explanation: string;
  sourceRef: string;
}

export interface GenerateQuizRequest {
  lectureId: string;
  topic?: string;
  difficulty?: "Easy" | "Medium" | "Hard";
  questionCount?: number;
  questionTypes?: QuizQuestionType[];
  timeLimitMinutes?: number | null;
  mode?: "practice" | "exam";
}

export interface QuizRun {
  runId: string;
  elapsedSeconds: number;
  mode: "practice" | "exam";
  index?: number;
  version?: number;
  answers?: Record<string, number>;
  textAnswers?: Record<string, string>;
}

export interface SubmitQuizRequest {
  taskId?: number;
  runId?: string;
  quizId: string;
  answers: Record<string, number>;
  textAnswers?: Record<string, string>;
  elapsedSeconds: number;
  mode?: "practice" | "exam";
}

export interface SubmitQuizResponse {
  counted?: boolean;
  attemptId?: string | null;
  quizId: string;
  scorePercent: number;
  correctCount: number;
  totalQuestions: number;
  weakTopics?: string[];
  results?: QuizQuestionResult[];
}

export interface QuizAttemptHistoryItem {
  counted?: boolean;
  missed?: QuizQuestionResult[];
  id: string;
  quizId: string;
  quizTitle: string;
  lectureId: string;
  subject: string;
  mode: string;
  scorePercent: number;
  correctCount: number;
  totalQuestions: number;
  elapsedSeconds: number;
  weakTopics: string[];
  createdAt: string;
}

export interface CreateStudyPlanTaskRequest {
  lectureId?: string | null;
  title: string;
  subject?: string;
  taskType?: "revision" | "flashcards" | "quiz" | "reading" | "custom";
  scheduledDate?: string;
  durationMinutes?: number;
  priority?: "high" | "medium" | "low";
  notes?: string;
}

export interface UpdateStudyPlanTaskRequest {
  title?: string;
  subject?: string;
  taskType?: "revision" | "flashcards" | "quiz" | "reading" | "custom";
  scheduledDate?: string;
  durationMinutes?: number;
  priority?: "high" | "medium" | "low";
  status?: "pending" | "completed" | "skipped";
  notes?: string;
}

export interface TutorAskRequest {
  threadId?: string;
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
  expectedUpdate?: string;
  sections?: import("./study").StudyNoteSection[];
  formulas?: import("./study").StudyNoteFormula[];
  definitions?: import("./study").StudyNoteDefinition[];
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
  totalQuizAttempts?: number;
  delayedRecall?: { quizzes: number; first: number | null; later: number | null };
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
  weakAreas?: WeakArea[];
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
  localOnly?: boolean;
  timezoneName?: string;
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
  weakAreas?: WeakArea[];
}
