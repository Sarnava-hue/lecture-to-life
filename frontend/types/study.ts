export type LectureStatus = "pending" | "ready" | "processing" | "failed";

export interface ProcessingJob {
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

export type LectureSourceType =
  | "pdf"
  | "docx"
  | "txt"
  | "pptx"
  | "ppt"
  | "image"
  | "audio"
  | "video";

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

export interface Lecture {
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
  duration: string;
  status: LectureStatus;
  errorMessage?: string | null;
  processingStage?: string | null;
  processingAttempts?: number;
  latestJob?: ProcessingJob | null;
  sourceType: LectureSourceType;
  uploadedAt: string;
  summary: string;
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

export type FlashcardMastery = "new" | "learning" | "mastered";

export interface Flashcard {
  id: string;
  lectureId: string;
  lectureTitle: string;
  subject: string;
  front: string;
  back: string;
  hint?: string;
  mastery: FlashcardMastery;
  nextReviewLabel: string;
}

export interface QuizQuestion {
  id: string;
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
  estimatedMinutes: number;
  questions: QuizQuestion[];
}

export interface TutorCitation {
  lectureId: string;
  lectureTitle: string;
  reference: string;
}

export interface TutorMessage {
  id: string;
  role: "user" | "assistant";
  content: string;
  timestamp: string;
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
}

export interface SubjectMasteryPoint {
  subject: string;
  mastery: number;
  lectures: number;
}
