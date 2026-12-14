// Types and helpers for the MindTrace /analyze and /history responses.
import crisisJson from '../data/crisis.json';
import stressJson from '../data/stress.json';
import historyJson from '../data/history.json';

export type Passage = {
  rank: number;
  doc_id: string;
  title: string;
  publisher: string;
  url: string;
  section?: string;
  text?: string;
  citation: string;
};
export type Highlight = {start: number; end: number; word: string; score: number; weight: number};
export type Explanation = {
  label: string;
  method: string;
  top_words: {word: string; score: number}[];
  highlights: Highlight[];
  rationale: string;
};
export type Trend = {n_entries: number; moving_average: number; slope: number; deteriorating: boolean};
export type HistoryEntry = {timestamp: string; label: string; risk_score: number; excerpt?: string | null};
export type Analysis = {
  text: string;
  label: string;
  probs: Record<string, number>;
  risk_score: number;
  passages: Passage[];
  explanation: Explanation;
  draft_response: string;
  response_mode: 'mistral' | 'claude' | 'template';
  response_mode_reason: string;
  response_check?: {sentences: number; kept: number; supported: number};
  ocr?: {text: string} | null;
  safety: {escalate: boolean; crisis_message: string; escalation_reasons?: string[]};
  escalate: boolean;
};
export type History = {user_id: string; entries: HistoryEntry[]; trend: Trend | null};

export const EXAMPLES: Record<'crisis' | 'stress', Analysis> = {
  crisis: crisisJson as unknown as Analysis,
  stress: stressJson as unknown as Analysis,
};
export const HISTORY = historyJson as History;

export const LABEL_ORDER = ['Normal', 'Stress', 'Anxiety', 'Depression', 'Suicidal'];

export const DISCLAIMER =
  'MindTrace is an academic screening and support aid. It does not tell you what condition you have and does not replace a health professional. If you are in danger, contact your local emergency services now.';

/** The cited reply, without the "Sources:" block the API appends. */
export function replyText(a: Analysis): string {
  // Drop the Sources block and the markdown emphasis markers some LLM replies add.
  return a.draft_response.split(/\n\s*Sources:/)[0].replace(/\*+/g, "").trim();
}

/** Passages the reply actually cites, in rank order. */
export function citedPassages(a: Analysis): Passage[] {
  const reply = replyText(a);
  return a.passages.filter(p => reply.includes(`[${p.rank}]`));
}

export type ReplyPiece = {kind: 'text'; value: string} | {kind: 'cite'; n: number};
/** Split a reply paragraph into text and [n] citation markers. */
export function splitCitations(paragraph: string): ReplyPiece[] {
  return paragraph
    .split(/(\[\d+\])/)
    .filter(Boolean)
    .map(part => {
      const m = part.match(/^\[(\d+)\]$/);
      return m ? {kind: 'cite', n: Number(m[1])} : {kind: 'text', value: part};
    });
}

/** Rolling mean over the last `window` check-ins, for the timeline. */
export function timelineSeries(h: History, window = 3) {
  return h.entries.map((e, i) => {
    const slice = h.entries.slice(Math.max(0, i - window + 1), i + 1);
    const avg = slice.reduce((s, x) => s + x.risk_score, 0) / slice.length;
    const d = new Date(e.timestamp);
    return {
      i: i + 1,
      label: `Check-in ${i + 1}`,
      tick: `#${i + 1}`,
      time: d.toLocaleTimeString([], {hour: '2-digit', minute: '2-digit'}),
      category: e.label,
      risk: Number(e.risk_score.toFixed(3)),
      average: Number(avg.toFixed(3)),
    };
  });
}

export function modeLabel(a: Analysis): string {
  if (a.response_mode === 'mistral') return 'Written by Mistral, checked against sources';
  if (a.response_mode === 'claude') return 'Written by Claude, checked against sources';
  return 'Template reply from sources';
}

export async function analyze(text: string, userId: string): Promise<Analysis> {
  const res = await fetch('/api/analyze', {
    method: 'POST',
    headers: {'Content-Type': 'application/json'},
    body: JSON.stringify({text, user_id: userId}),
  });
  if (!res.ok) throw new Error(`Analysis failed (${res.status})`);
  return res.json();
}
