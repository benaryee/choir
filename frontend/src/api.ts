import type {
  AdminOverview,
  AdminPerson,
  AdminPersonDetail,
  Job,
  JobSummary,
  Me,
  Sound,
  UploadResponse,
  User,
  Voice,
} from "./types";

const BASE = import.meta.env.VITE_API_BASE ?? "";

/** A request the server turned down; `message` is fit to show the person. */
export class ApiError extends Error {
  constructor(public status: number, message: string) {
    super(message);
  }
}

// Called when the server says nobody is signed in (the session ran out, or
// was ended from another device), so the app can show the sign-in screen.
let onSignedOut: () => void = () => {};
export function whenSignedOut(handler: () => void) {
  onSignedOut = handler;
}

function messageFrom(body: string, status: number): string {
  try {
    const detail = JSON.parse(body).detail;
    if (typeof detail === "string") return detail;
  } catch {
    /* not JSON */
  }
  return `Something went wrong (${status}). Please try again.`;
}

async function request<T>(path: string, body?: unknown, keepalive = false): Promise<T> {
  const res = await fetch(`${BASE}${path}`, {
    method: body === undefined ? "GET" : "POST",
    headers: body === undefined ? undefined : { "Content-Type": "application/json" },
    body: body === undefined ? undefined : JSON.stringify(body),
    keepalive,
  });
  if (!res.ok) {
    if (res.status === 401 && !path.startsWith("/api/auth/")) onSignedOut();
    throw new ApiError(res.status, messageFrom(await res.text(), res.status));
  }
  return (await res.json()) as T;
}

// --- accounts ---------------------------------------------------------------

export const fetchMe = () => request<Me>("/api/auth/me");

export const signUp = (details: { name: string; phone: string; password: string; code: string }) =>
  request<User>("/api/auth/signup", details);

export const signIn = (phone: string, password: string) =>
  request<User>("/api/auth/login", { phone, password });

export const signOut = () => request<unknown>("/api/auth/logout", {});

export const changePassword = (current: string, next: string) =>
  request<unknown>("/api/auth/password", { current, new: next });

// --- songs ------------------------------------------------------------------

export async function uploadScore(
  file: File,
  onProgress?: (fraction: number) => void
): Promise<UploadResponse> {
  return new Promise((resolve, reject) => {
    const form = new FormData();
    form.append("file", file);

    const xhr = new XMLHttpRequest();
    xhr.open("POST", `${BASE}/api/upload`);
    xhr.upload.onprogress = (e) => {
      if (e.lengthComputable && onProgress) onProgress(e.loaded / e.total);
    };
    xhr.onload = () => {
      if (xhr.status >= 200 && xhr.status < 300) {
        resolve(JSON.parse(xhr.responseText) as UploadResponse);
      } else {
        if (xhr.status === 401) onSignedOut();
        reject(new ApiError(xhr.status, messageFrom(xhr.responseText, xhr.status)));
      }
    };
    xhr.onerror = () => reject(new Error("Network error during upload"));
    xhr.send(form);
  });
}

export const fetchMySongs = () => request<JobSummary[]>("/api/jobs");

export const fetchJob = (jobId: string) => request<Job>(`/api/jobs/${jobId}`);

export async function fetchText(url: string): Promise<string> {
  const res = await fetch(url);
  if (!res.ok) throw new Error(`Failed to fetch file (${res.status})`);
  return await res.text();
}

export const submitCorrections = (
  jobId: string,
  corrections: { part_id: string; voice: Voice }[]
) => request<Job>(`/api/jobs/${jobId}/corrections`, { corrections });

/** Add time just spent listening; sent so that it survives the page closing. */
export function reportPractice(jobId: string, voice: Voice, sound: Sound, seconds: number) {
  request(`/api/jobs/${jobId}/practice`, { voice, sound, seconds }, true).catch(() => {
    /* practice time is not worth interrupting anyone for */
  });
}

// --- admin portal -----------------------------------------------------------

export const fetchOverview = () => request<AdminOverview>("/api/admin/overview");

export const fetchPeople = () => request<AdminPerson[]>("/api/admin/users");

export const fetchPerson = (userId: number) =>
  request<AdminPersonDetail>(`/api/admin/users/${userId}`);

export const fetchAllSongs = () => request<JobSummary[]>("/api/admin/songs");

export const resetPassword = (userId: number) =>
  request<{ password: string }>(`/api/admin/users/${userId}/reset-password`, {});

export const setActive = (userId: number, active: boolean) =>
  request<User>(`/api/admin/users/${userId}/active`, { active });
