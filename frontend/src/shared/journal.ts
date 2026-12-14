// Data helpers for the journal page (B v2): live history, stats, and local entry excerpts.
import {HISTORY, type Analysis, type History, type HistoryEntry} from './mindtrace';

export const USER_ID = 'design-demo';

export async function fetchHistory(userId = USER_ID): Promise<History> {
  try {
    const res = await fetch(`/api/history/${encodeURIComponent(userId)}`);
    if (!res.ok) throw new Error(String(res.status));
    return (await res.json()) as History;
  } catch {
    return HISTORY; // saved copy when the API is unreachable (static builds)
  }
}

export async function checkIn(text: string, imageDataUrl: string | null, userId = USER_ID): Promise<Analysis> {
  const res = await fetch('/api/analyze', {
    method: 'POST',
    headers: {'Content-Type': 'application/json'},
    body: JSON.stringify({text, user_id: userId, image_base64: imageDataUrl ?? undefined}),
  });
  if (!res.ok) {
    const detail = await res.json().catch(() => null);
    throw new Error(detail?.detail ? String(detail.detail) : `Check-in failed (${res.status})`);
  }
  return res.json();
}

export function readAsDataUrl(file: File): Promise<string> {
  return new Promise((resolve, reject) => {
    const r = new FileReader();
    r.onload = () => resolve(String(r.result));
    r.onerror = () => reject(r.error);
    r.readAsDataURL(file);
  });
}

// Excerpts come from the server history (first 200 characters of each entry). Entries made
// before that column existed may still have a copy saved by an earlier version of this page in
// localStorage; it is read as a fallback only and nothing new is written there.
const LEGACY_EXCERPT_KEY = 'mindtrace.excerpts.v1';
function legacyExcerpts(): Record<string, string> {
  try {
    return JSON.parse(localStorage.getItem(LEGACY_EXCERPT_KEY) ?? '{}');
  } catch {
    return {};
  }
}
export function excerptFor(e: HistoryEntry, max = 90): string | undefined {
  const raw = (e.excerpt ?? legacyExcerpts()[e.timestamp] ?? '').replace(/\s+/g, ' ').trim();
  if (!raw) return undefined;
  return raw.length > max ? `${raw.slice(0, max).replace(/\s+\S*$/, '')}…` : raw;
}

export function relativeDay(iso: string, now = new Date()): string {
  const d = new Date(iso);
  const day = (x: Date) => new Date(x.getFullYear(), x.getMonth(), x.getDate()).getTime();
  const diff = Math.round((day(now) - day(d)) / 86400000);
  const time = d.toLocaleTimeString([], {hour: 'numeric', minute: '2-digit'});
  if (diff === 0) return `Today, ${time}`;
  if (diff === 1) return `Yesterday, ${time}`;
  if (diff < 7) return `${d.toLocaleDateString([], {weekday: 'long'})}, ${time}`;
  return `${d.toLocaleDateString([], {day: 'numeric', month: 'short'})}, ${time}`;
}

export function sinceLast(h: History, now = Date.now()): string | null {
  const last = h.entries[h.entries.length - 1];
  if (!last) return null;
  const min = Math.max(0, Math.round((now - new Date(last.timestamp).getTime()) / 60000));
  if (min < 1) return 'just now';
  if (min < 60) return `${min} min ago`;
  const hr = Math.round(min / 60);
  if (hr < 24) return `${hr} h ago`;
  return `${Math.round(hr / 24)} days ago`;
}

export const PROMPTS = [
  {label: 'Something that went well', text: 'Something that went well today: '},
  {label: 'What is weighing on me', text: 'What is weighing on me right now: '},
  {label: 'How I slept', text: 'Last night I slept '},
];

function movingAverage(scores: number[], end: number, window = 3) {
  const s = scores.slice(Math.max(0, end - window), end);
  return s.length ? s.reduce((a, b) => a + b, 0) / s.length : 0;
}

export function stats(h: History) {
  const weekAgo = Date.now() - 7 * 24 * 3600 * 1000;
  const thisWeek = h.entries.filter(e => new Date(e.timestamp).getTime() >= weekAgo).length;
  const scores = h.entries.map(e => e.risk_score);
  const now = movingAverage(scores, scores.length);
  const before = movingAverage(scores, scores.length - 1);
  const trend: 'Rising' | 'Steady' | 'Falling' = h.trend?.deteriorating
    ? 'Rising'
    : (h.trend?.slope ?? 0) < -0.05
      ? 'Falling'
      : 'Steady';
  const recent = h.entries.slice(-3).map(e => e.label);
  const counts = recent.reduce<Record<string, number>>((m, l) => ({...m, [l]: (m[l] ?? 0) + 1}), {});
  const common = Object.entries(counts).sort((a, b) => b[1] - a[1])[0]?.[0] ?? 'None yet';
  return {thisWeek, trend, before, now, common, recentCount: recent.length};
}

export const REASONS: Record<string, string> = {
  crisis_phrase: 'your entry contains a phrase the safety rules treat as a crisis signal',
  label_suicidal: 'the closest match for this entry was Suicidal',
  p_suicidal: 'the Suicidal score for this entry passed 25%',
};

export function greeting(d = new Date()): string {
  const h = d.getHours();
  return h < 12 ? 'Good morning.' : h < 18 ? 'Good afternoon.' : 'Good evening.';
}
