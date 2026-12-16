import type { LectureStatus, SummaryMode, ExplanationLevel, TutorMode, TutorResponseStyle, LectureSourceType, FlashcardMastery, QuizQuestionType } from "./generated";
export type { LectureStatus, SummaryMode, ExplanationLevel, TutorMode, TutorResponseStyle, LectureSourceType, FlashcardMastery, QuizQuestionType } from "./generated";

export interface SummarySection {
  heading: string;
  content: string;
  sourceRef?: string;
}

export interface LectureSummaryVariant {
  generationVersion?: number;
  sourceRevision?: number;
  method?: string;
  lectureId?: string;
  mode: SummaryMode;
  explanationLevel: ExplanationLevel;
  summary: string;
  keyTakeaways: string[];
  sections: SummarySection[];
  updatedAt: string;
}

export interface StudyNoteSection {
  heading: string;
  subheading?: string;
  explanation: string;
  sourceRef?: string;
}

export interface StudyNoteDefinition {
  term: string;
  definition: string;
  sourceRef?: string;
}

export interface StudyNoteFormula {
  name: string;
  expression: string;
  explanation?: string;
  sourceRef?: string;
}

export interface StudyNoteExample {
  title: string;
  content: string;
  sourceRef?: string;
}

export interface StudyNoteComparison {
  title: string;
  leftLabel: string;
  leftPoints: string[];
  rightLabel: string;
  rightPoints: string[];
  summary?: string;
}

export interface StudyNoteProsCons {
  topic: string;
  advantages: string[];
  disadvantages: string[];
}

export interface StudyNoteHighlight {
  id: string;
  text: string;
  color: string;
  section?: string;
  note?: string;
}

export interface StudyNoteAnnotation {
  id: string;
  target?: string;
  content: string;
  createdAt?: string;
}

export interface StudyNote {
  outdated?: boolean;
  id: string;
  lectureId: string;
  lectureTitle: string;
  subject: string;
  title: string;
  summaryMode: SummaryMode;
  explanationLevel: ExplanationLevel;
  summaryText: string;
  sections: StudyNoteSection[];
  definitions: StudyNoteDefinition[];
  importantConcepts: string[];
  formulas: StudyNoteFormula[];
  examples: StudyNoteExample[];
  comparisons: StudyNoteComparison[];
  advantagesDisadvantages: StudyNoteProsCons[];
  keyFacts: string[];
  examPoints: string[];
  revisionPoints: string[];
  sourceReferences: string[];
  highlights: StudyNoteHighlight[];
  annotations: StudyNoteAnnotation[];
  customMarkdown: string;
  createdAt: string;
  updatedAt: string;
}

export interface ProcessingJob {
  canRecover?: boolean;
  id: string;
  lectureId: string;
  jobType: string;
  status: LectureStatus;
  stage: string;
  progress: number;
  attempts: number;
  maxAttempts: number;
  queueBackend: string;
  celeryTaskId?: string | null;
  errorMessage?: string | null;
  details?: Record<string, unknown>;
  startedAt?: string | null;
  completedAt?: string | null;
  createdAt: string;
  updatedAt: string;
}

export interface LectureSegment {
  id: string;
  label: string;
  reference: string;
  text: string;
}

export interface ConceptNodeData {
  id: string;
  label: string;
  x: number;
  y: number;
  kind?: "root" | "branch" | "leaf";
}

export interface ConceptEdgeData {
  id: string;
  source: string;
  target: string;
  label?: string;
}

export interface DiagramMask {
  left: number;
  top: number;
  width: number;
  height: number;
  prompt: string;
  answer: string;
}

export interface Lecture {
  sourceRevision?: number;
  hasTranscriptOverride?: boolean;
  diagramMasks?: DiagramMask[];
  id: string;
  title: string;
  subject: string;
  subjectId?: string | null;
  courseId?: string | null;
  courseTitle?: string | null;
  folderId?: string | null;
  folderName?: string | null;
  tags?: string[];
  filename?: string;
  contentType?: string;
  fileSize?: number;
  fileHash?: string;
  isArchived?: boolean;
  updatedAt?: string;
  duration: string;
  status: LectureStatus;
  errorMessage?: string | null;
  processingStage?: string | null;
  processingAttempts?: number;
  latestJob?: ProcessingJob | null;
  sourceType: LectureSourceType;
  uploadedAt: string;
  summary: string;
  summaryVariants?: Record<string, LectureSummaryVariant>;
  keyTakeaways: string[];
  segments: LectureSegment[];
  conceptNodes: ConceptNodeData[];
  conceptEdges: ConceptEdgeData[];
  flashcardCount: number;
  quizCount: number;
}

export interface LecturePreview {
  id: string;
  title: string;
  subject: string;
  duration: string;
}

export interface Flashcard {
  outdated?: boolean;
  suspended?: boolean;
  updatedAt?: string;
  deck?: string;
  id: string;
  lectureId: string;
  lectureTitle: string;
  subject: string;
  front: string;
  back: string;
  hint?: string;
  topic?: string;
  difficulty?: string;
  sourceRef?: string;
  isBookmarked?: boolean;
  isKnown?: boolean;
  mastery: FlashcardMastery;
  nextReviewLabel: string;
  intervals?: Record<string, string>;
  nextReviewAt?: string | null;
  isDue?: boolean;
  intervalDays?: number;
  repetitions?: number;
  easeFactor?: number;
}

export interface QuizQuestion {
  sourceDocumentId?: string;
  sourceRevision?: number;
  disputed?: boolean;
  id: string;
  questionType?: QuizQuestionType;
  topic?: string;
  question: string;
  options: string[];
  correctIndex?: number | null;
  explanation?: string | null;
  sourceRef: string;
}

export interface Quiz {
  id: string;
  lectureId: string;
  lectureTitle: string;
  subject: string;
  title: string;
  difficulty: "Easy" | "Medium" | "Hard";
  topic?: string;
  timeLimitSeconds?: number | null;
  quizMode?: "practice" | "exam";
  estimatedMinutes: number;
  attemptCount?: number;
  bestScore?: number | null;
  questions: QuizQuestion[];
}

export interface StudyPlanTask {
  quizId?: string | null;
  id: string;
  lectureId?: string | null;
  title: string;
  subject: string;
  taskType: "revision" | "flashcards" | "quiz" | "reading" | "custom";
  scheduledDate: string;
  durationMinutes: number;
  priority: "high" | "medium" | "low";
  status: "pending" | "completed" | "skipped";
  notes?: string;
  completedAt?: string | null;
  createdAt: string;
}

export interface WeakArea {
  topic: string;
  lectureId?: string | null;
  lectureTitle?: string;
  subject: string;
  masteryPercent: number;
  reason: string;
  href: string;
}

export interface TutorCitation {
  quote?: string;
  segmentId?: string;
  lectureId: string;
  lectureTitle: string;
  reference: string;
}

export interface TutorMessage {
  id: string;
  role: "user" | "assistant";
  content: string;
  timestamp: string;
  mode?: TutorMode;
  responseStyle?: TutorResponseStyle;
  citations?: TutorCitation[];
}

export interface WeeklyStudyPoint {
  day: string;
  minutes: number;
  cards: number;
}

export interface QuizScorePoint {
  attempt: string;
  score: number;
  difficulty?: string;
  firstAttempt?: boolean;
}

export interface SubjectMasteryPoint {
  observations?: number;
  subject: string;
  mastery: number;
  lectures: number;
}
