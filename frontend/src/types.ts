export type Stage =
  | "uploading"
  | "processing"
  | "reading_score"
  | "generating_audio"
  | "ready";

export const STAGE_ORDER: Stage[] = [
  "uploading",
  "processing",
  "reading_score",
  "generating_audio",
  "ready",
];

export const STAGE_LABELS: Record<Stage, string> = {
  uploading: "Uploading",
  processing: "Processing",
  reading_score: "Reading score",
  generating_audio: "Generating audio",
  ready: "Ready",
};

export type JobStatus =
  | "queued"
  | "running"
  | "needs_review"
  | "succeeded"
  | "failed";

export type Voice = "soprano" | "alto" | "tenor" | "bass" | "full";

export const VOICES: Voice[] = ["soprano", "alto", "tenor", "bass", "full"];

// The voices one person sings, without the full choir.
export const SINGLE_VOICES: Voice[] = VOICES.filter((voice) => voice !== "full");

export const VOICE_LABELS: Record<Voice, string> = {
  soprano: "Soprano",
  alto: "Alto",
  tenor: "Tenor",
  bass: "Bass",
  full: "Full Choir",
};

export const VOICE_COLORS: Record<Voice, string> = {
  soprano: "#e11d48",
  alto: "#7c3aed",
  tenor: "#0891b2",
  bass: "#15803d",
  full: "#d97706",
};

export interface DetectedPart {
  id: string;
  label: string;
  suggested_voice: Voice | null;
  confidence: number;
}

// What the parts are played on.
export type Sound = "piano" | "voice";

export const SOUNDS: Sound[] = ["piano", "voice"];

export const SOUND_LABELS: Record<Sound, string> = {
  piano: "Piano",
  voice: "Voices",
};

// A piece rendered in one sound.
export interface SoundTracks {
  // A voice on its own; "full" is the whole choir.
  solo: Partial<Record<Voice, string>>;
  // A voice in front of the others: what plays when that part is chosen.
  practice: Partial<Record<Voice, string>>;
}

// Where the music is at a given moment, in quarter notes from the start.
export interface Timeline {
  measures: number[]; // where each bar starts
  tempo: [number, number][]; // [position, quarter notes per minute]
  length: number; // where the last bar ends
}

export interface JobResult {
  musicxml_url: string | null;
  // Empty when the server has no synthesiser set up.
  sounds: Partial<Record<Sound, SoundTracks>>;
  timeline: Timeline | null;
  // Every voice's notes, for the player that plays them on the device.
  notes_url?: string | null;
  solfa: Partial<Record<Voice, string>>;
  solfa_combined_url: string | null;
  // Printable sol-fa sheets (PDF); empty when they could not be written.
  solfa_pdf: Partial<Record<Voice, string>>;
  solfa_combined_pdf_url: string | null;
}

export interface Job {
  id: string;
  status: JobStatus;
  stage: Stage;
  progress: number;
  filename: string;
  page_count: number;
  omr_method: string | null;
  omr_confidence: number | null;
  detected_parts: DetectedPart[];
  page_image_urls: string[];
  // Small pictures of the pages, shown while the song is being read.
  page_thumb_urls?: string[];
  result: JobResult;
  error: string | null;
  created_at: number;
  updated_at: number;
}

export interface UploadResponse {
  job_id: string;
  status: JobStatus;
  stage: Stage;
}

// --- accounts ---------------------------------------------------------------

export interface User {
  id: number;
  name: string;
  phone: string;
  is_admin: boolean;
  is_active: boolean;
  signup_code: string;
  created_at: number;
  last_seen_at: number | null;
}

// Seconds spent listening: in the last seven days, and ever.
export interface PracticeTotals {
  week_seconds: number;
  total_seconds: number;
}

export interface Me {
  user: User;
  practice: PracticeTotals;
}

// A song as a list shows it.
export interface JobSummary {
  id: string;
  filename: string;
  status: JobStatus;
  stage: Stage;
  created_at: number;
  omr_method: string | null;
  page_count: number;
  error: string | null;
  owner: string | null; // filled in for the admin portal only
}

// --- admin portal -----------------------------------------------------------

export interface AdminPerson extends PracticeTotals {
  user: User;
  songs: number;
}

export interface Activity {
  at: number;
  who: string;
  what: "joined" | "uploaded" | "practised";
  detail: string; // the signup code, or the song
  job_id?: string;
  status?: JobStatus;
  voice?: Voice;
  sound?: Sound;
  seconds?: number;
}

export interface AdminOverview {
  members: number;
  new_members_week: number;
  active_week: number;
  songs: number;
  songs_week: number;
  practice_week_seconds: number;
  practice_total_seconds: number;
  activity: Activity[];
}

export interface AdminPersonDetail {
  user: User;
  practice: PracticeTotals;
  songs: JobSummary[];
  practised: {
    job_id: string;
    song: string;
    voice: Voice;
    sound: Sound;
    seconds: number;
    last_day: string;
  }[];
}
