// MindTrace journal page. Live page: talks to the
// MindTrace API through the Vite proxy (/api -> 127.0.0.1:8010). Theme: butter, light mode.
import {useEffect, useState} from 'react';
import * as stylex from '@stylexjs/stylex';
import {colorVars, spacingVars} from '@astryxdesign/core/theme/tokens.stylex';
import {AppShell} from '@astryxdesign/core/AppShell';
import {Layout, LayoutContent, LayoutFooter} from '@astryxdesign/core/Layout';
import {Badge} from '@astryxdesign/core/Badge';
import {Button} from '@astryxdesign/core/Button';
import {Card} from '@astryxdesign/core/Card';
import {Citation} from '@astryxdesign/core/Citation';
import {Divider} from '@astryxdesign/core/Divider';
import {FileInput} from '@astryxdesign/core/FileInput';
import {Grid} from '@astryxdesign/core/Grid';
import {Heading} from '@astryxdesign/core/Heading';
import {Kbd} from '@astryxdesign/core/Kbd';
import {Skeleton} from '@astryxdesign/core/Skeleton';
import {Link} from '@astryxdesign/core/Link';
import {ProgressBar} from '@astryxdesign/core/ProgressBar';
import {StatusDot} from '@astryxdesign/core/StatusDot';
import {Text} from '@astryxdesign/core/Text';
import {TextArea} from '@astryxdesign/core/TextArea';
import {VStack, HStack} from '@astryxdesign/core/Stack';
import {
  CartesianGrid,
  Line,
  LineChart,
  ReferenceArea,
  ResponsiveContainer,
  Tooltip,
  XAxis,
  YAxis,
} from 'recharts';
import {
  citedPassages,
  DISCLAIMER,
  HISTORY,
  replyText,
  timelineSeries,
  type Analysis,
  type History,
  type HistoryEntry,
} from '../shared/mindtrace';
import {useExample, IS_STATIC} from '../shared/useExample';
import {
  checkIn,
  excerptFor,
  fetchHistory,
  greeting,
  readAsDataUrl,
  REASONS,
  PROMPTS,
  relativeDay,
  sinceLast,
  stats,
} from '../shared/journal';

const s = stylex.create({
  sticky: {position: 'sticky', top: spacingVars['--spacing-6']},
  crisis: {borderColor: colorVars['--color-border-error'], borderStyle: 'solid', borderWidth: '1px'},
  reply: {
    borderInlineStartColor: colorVars['--color-accent'],
    borderInlineStartStyle: 'solid',
    borderInlineStartWidth: '3px',
    paddingInlineStart: spacingVars['--spacing-4'],
  },
  italic: {fontStyle: 'italic'},
  strong: {
    backgroundColor: `color-mix(in srgb, ${colorVars['--color-accent']} 45%, transparent)`,
    borderRadius: '0.25em',
    paddingInline: '0.15em',
  },
  moderate: {
    backgroundColor: `color-mix(in srgb, ${colorVars['--color-accent']} 18%, transparent)`,
    borderRadius: '0.25em',
    paddingInline: '0.15em',
  },
  halo: {boxShadow: `0 0 0 4px color-mix(in srgb, ${colorVars['--color-error']} 25%, transparent)`, borderRadius: '50%'},
  spine: {flexGrow: 1, minHeight: spacingVars['--spacing-4']},
  dotCol: {alignSelf: 'stretch', paddingBlockStart: spacingVars['--spacing-1']},
  fill: {flexGrow: 1},
  nowrap: {whiteSpace: 'nowrap'},
  spark: {marginBlockStart: spacingVars['--spacing-2']},
});

const RED = 'var(--color-error)';
const RISK = 'var(--color-data-categorical-blue, currentColor)';
const AVG = 'var(--color-data-categorical-orange, currentColor)';

function Eyebrow({children}: {children: string}) {
  return (
    <Text type="label" color="secondary" weight="semibold">
      {children.toUpperCase()}
    </Text>
  );
}

// ------------------------------------------------------------------ header + stats

function StatCard({label, value, note, isAlert, children}: {label: string; value: string; note: string; isAlert?: boolean; children?: React.ReactNode}) {
  return (
    <Card padding={5}>
      <VStack gap={1}>
        <Text type="label" color="secondary">
          {label}
        </Text>
        <Text size="3xl" weight="bold" xstyle={isAlert ? stylexError.text : undefined}>
          {value}
        </Text>
        <Text type="supporting" color="secondary">
          {note}
        </Text>
        {children}
      </VStack>
    </Card>
  );
}
const stylexError = stylex.create({text: {color: colorVars['--color-text-error']}});

function Stats({h}: {h: History}) {
  const st = stats(h);
  const last = sinceLast(h);
  const spark = h.entries.slice(-10).map((e, i) => ({i, risk: e.risk_score}));
  return (
    <Grid columns={{minWidth: 220, max: 3, repeat: 'fit'}} gap={4}>
      <StatCard
        label="Check-ins this week"
        value={String(st.thisWeek)}
        note={last ? `${h.entries.length} in total · last one ${last}` : 'No check-ins yet'}
      />
      <StatCard
        label="Trend"
        value={h.entries.length < 2 ? 'Not yet' : st.trend}
        isAlert={h.entries.length >= 2 && st.trend === 'Rising'}
        note={h.entries.length < 2 ? 'Needs two check-ins' : `Moving average ${st.before.toFixed(2)} → ${st.now.toFixed(2)}`}>
        {spark.length > 1 ? (
          <VStack xstyle={s.spark}>
            <ResponsiveContainer width="100%" height={36}>
              <LineChart data={spark} margin={{top: 4, right: 4, left: 4, bottom: 4}}>
                <YAxis hide domain={[0, 1]} />
                <Line type="monotone" dataKey="risk" stroke={st.trend === 'Rising' ? RED : RISK} strokeWidth={2} dot={false} isAnimationActive={false} />
              </LineChart>
            </ResponsiveContainer>
          </VStack>
        ) : null}
      </StatCard>
      <StatCard label="Most common reading" value={st.common} note={st.recentCount ? `over the last ${st.recentCount} ${st.recentCount === 1 ? 'entry' : 'entries'}` : 'Appears after your first check-in'} />
    </Grid>
  );
}

// ------------------------------------------------------------------ left column

function EntryCard({onResult, isLoading, setLoading}: {onResult: (a: Analysis) => Promise<void>; isLoading: boolean; setLoading: (v: boolean) => void}) {
  const [text, setText] = useState('');
  const [file, setFile] = useState<File | File[] | null>(null);
  const [error, setError] = useState<string | null>(null);
  const image = Array.isArray(file) ? file[0] : file;
  const canSend = !IS_STATIC && !isLoading && (text.trim().length > 0 || !!image);
  const words = text.trim() ? text.trim().split(/\s+/).length : 0;
  const submit = async () => {
    if (!canSend) return;
    setError(null);
    setLoading(true);
    try {
      const dataUrl = image ? await readAsDataUrl(image) : null;
      await onResult(await checkIn(text, dataUrl));
      setText('');
      setFile(null);
    } catch (e) {
      setError(e instanceof Error ? e.message : 'Check-in failed');
    } finally {
      setLoading(false);
    }
  };
  return (
    <Card padding={6}>
      <VStack gap={4}>
        <VStack gap={1}>
          <Heading level={2}>Today's entry</Heading>
          <Text color="secondary">There is no right way to write this. A few honest lines are enough.</Text>
        </VStack>
        <HStack gap={2} wrap="wrap">
          {PROMPTS.map(pr => (
            <Button
              key={pr.label}
              size="sm"
              variant="secondary"
              label={pr.label}
              isDisabled={isLoading}
              onClick={() => setText(t => (t.trim() ? `${t.trimEnd()}\n${pr.text}` : pr.text))}
            />
          ))}
        </HStack>
        <TextArea
          label="What's on your mind?"
          isLabelHidden
          placeholder="Write a few lines about your day..."
          value={text}
          onChange={v => setText(v)}
          onKeyDown={(e: React.KeyboardEvent) => {
            if (e.key === 'Enter' && (e.ctrlKey || e.metaKey)) {
              e.preventDefault();
              void submit();
            }
          }}
          rows={5}
          isDisabled={isLoading}
          status={error ? {type: 'error', message: error} : undefined}
        />
        <FileInput
          label="Or add a screenshot of a message or post (read on your computer, never uploaded)"
          mode="dropzone"
          accept="image/png,image/jpeg"
          value={file}
          onChange={setFile}
          isOptional
        />
        <HStack gap={3} vAlign="center" hAlign="between" wrap="wrap">
          <HStack gap={3} vAlign="center">
            <Button
              label={isLoading ? 'Reading your entry' : 'Check in'}
              variant="primary"
              isLoading={isLoading}
              isDisabled={!isLoading && !canSend}
              tooltip={IS_STATIC ? 'This published copy shows saved results. Check-ins run in the local app.' : undefined}
              onClick={() => void submit()}
            />
            <HStack gap={1} vAlign="center">
              <Kbd keys="ctrl+enter" />
              <Text type="supporting" color="secondary">
                to check in
              </Text>
            </HStack>
          </HStack>
          <Text type="supporting" color="secondary">
            {image
              ? 'The screenshot is read with OCR on this computer, together with what you wrote.'
              : words
                ? `${words} ${words === 1 ? 'word' : 'words'}`
                : 'Only you see this entry.'}
          </Text>
        </HStack>
      </VStack>
    </Card>
  );
}

function SafetyCard({a}: {a: Analysis}) {
  if (!a.escalate) return null;
  const reasons = (a.safety.escalation_reasons ?? []).map(r => REASONS[r] ?? r);
  return (
    <Card padding={6} variant="red" xstyle={s.crisis}>
      <VStack gap={3}>
        <Eyebrow>Safety check · escalated</Eyebrow>
        <Heading level={2}>You don't have to carry this alone</Heading>
        <Text type="large" textWrap="pretty">
          {a.safety.crisis_message}
        </Text>
        <Divider />
        <Text type="supporting">
          Why you're seeing this: {reasons.length ? reasons.join('; ') : 'the safety rules flagged this entry'}. This check runs on every
          entry, separately from the classifier.
        </Text>
      </VStack>
    </Card>
  );
}

function sentences(reply: string): string[] {
  return reply
    .replace(/\s+/g, ' ')
    .split(/(?<=[.!?])\s+(?=[A-Z"'“])|(?<=\])\s+(?=[A-Z])/)
    .map(x => x.trim())
    .filter(Boolean);
}

function ReplySentence({text, a, isLead}: {text: string; a: Analysis; isLead: boolean}) {
  const byRank = new Map(a.passages.map(p => [p.rank, p]));
  // "help [3]." -> "help.[3]" so the marker sits after the punctuation, then keep the last
  // word and its marker together so a citation never wraps onto a line of its own.
  const tidy = text.replace(/\s*(\[\d+\])\s*([.!?,;:])/g, '$2$1').replace(/\s+(\[\d+\])/g, '$1');
  const parts = tidy.split(/(\S+?\[\d+\])/).filter(Boolean);
  return (
    <Text as="p" type={isLead ? 'large' : 'body'} weight={isLead ? 'semibold' : undefined} textWrap="pretty">
      {parts.map((part, i) => {
        const m = part.match(/^(\S*?)\[(\d+)\]$/);
        if (!m) return part;
        const p = byRank.get(Number(m[2]));
        return (
          <Text key={i} type="inherit" xstyle={s.nowrap}>
            {m[1]}
            {p ? <Citation number={p.rank} variant="number" source={{title: `${p.publisher}: ${p.title}`, url: p.url}} /> : null}
          </Text>
        );
      })}
    </Text>
  );
}

function ReplyCard({a}: {a: Analysis}) {
  const [showSources, setShowSources] = useState(false);
  const lines = sentences(replyText(a));
  const check = a.response_check;
  const by =
    a.response_mode === 'mistral' ? 'Written by Mistral' : a.response_mode === 'claude' ? 'Written by Claude' : 'Template reply';
  return (
    <Card padding={6}>
      <VStack gap={4}>
        <HStack hAlign="between" vAlign="center">
          <Eyebrow>A note back to you</Eyebrow>
          <Badge variant={a.response_mode === 'template' ? 'neutral' : 'info'} label={by} />
        </HStack>
        <VStack gap={3} xstyle={s.reply}>
          {lines.map((line, i) => (
            <ReplySentence key={i} text={line} a={a} isLead={i === 0} />
          ))}
        </VStack>
        <HStack hAlign="between" vAlign="center">
          <Text type="supporting" color="secondary">
            {check
              ? `Every tip is checked against the passage it cites. ${check.kept} of ${check.sentences} sentences kept.`
              : 'Every tip comes from a cited passage.'}
          </Text>
          <Button variant="ghost" size="sm" label={showSources ? 'Hide sources' : 'Show sources'} onClick={() => setShowSources(v => !v)} />
        </HStack>
        {showSources ? (
          <Grid columns={{minWidth: 220, max: 2, repeat: 'fit'}} gap={3}>
            {citedPassages(a).map(p => (
              <Card key={p.rank} variant="muted" padding={4}>
                <VStack gap={2}>
                  <Text weight="semibold">
                    [{p.rank}] {p.title}
                  </Text>
                  <Text type="supporting" color="secondary">
                    {p.publisher}
                  </Text>
                  <Text type="supporting" maxLines={4} xstyle={s.italic}>
                    “{(p.text ?? '').replace(/\s+/g, ' ').slice(0, 260).trim()}…”
                  </Text>
                  <Link href={p.url}>Read the full page</Link>
                </VStack>
              </Card>
            ))}
          </Grid>
        ) : null}
      </VStack>
    </Card>
  );
}

function HighlightedEntry({a}: {a: Analysis}) {
  const marks = [...a.explanation.highlights].sort((x, y) => x.start - y.start);
  const out: React.ReactNode[] = [];
  let at = 0;
  marks.forEach((m, i) => {
    if (m.start > at) out.push(a.text.slice(at, m.start));
    out.push(
      <Text key={i} type="inherit" xstyle={m.weight >= 0.5 ? s.strong : s.moderate}>
        {a.text.slice(m.start, m.end)}
      </Text>,
    );
    at = m.end;
  });
  if (at < a.text.length) out.push(a.text.slice(at));
  return (
    <Text as="p" type="large" textWrap="pretty">
      {out}
    </Text>
  );
}

function InsideCard({a}: {a: Analysis}) {
  const sorted = Object.entries(a.probs).sort((x, y) => y[1] - x[1]);
  const top = sorted[0];
  return (
    <Card padding={6}>
      <VStack gap={4}>
        <Heading level={2}>Inside today's entry</Heading>
        <HighlightedEntry a={a} />
        <HStack gap={4} vAlign="center">
          <HStack gap={2} vAlign="center">
            <Text type="inherit" xstyle={s.strong}>
              word
            </Text>
            <Text type="supporting" color="secondary">
              strong influence
            </Text>
          </HStack>
          <HStack gap={2} vAlign="center">
            <Text type="inherit" xstyle={s.moderate}>
              word
            </Text>
            <Text type="supporting" color="secondary">
              moderate influence
            </Text>
          </HStack>
        </HStack>
        <Text color="secondary">{a.explanation.rationale}</Text>
        <Divider />
        <Grid columns={{minWidth: 180, max: 2, repeat: 'fit'}} gap={6} align="center">
          <VStack gap={1}>
            <Text type="label" color="secondary">
              Closest match
            </Text>
            <Text size="4xl" weight="bold">
              {`${Math.round(top[1] * 100)}%`}
            </Text>
            <Text type="large" weight="semibold">
              {top[0]}
            </Text>
          </VStack>
          <VStack gap={2}>
            {sorted.map(([name, p], i) => (
              <ProgressBar
                key={name}
                label={name}
                value={Math.round(p * 1000) / 10}
                hasValueLabel
                formatValueLabel={v => `${v.toFixed(1)}%`}
                variant={name === 'Suicidal' ? 'error' : i === 0 ? 'accent' : 'neutral'}
              />
            ))}
          </VStack>
        </Grid>
        <Text type="supporting" color="secondary">
          Scores come from a fine-tuned MentalBERT model. They describe the words in this entry, not you.
        </Text>
      </VStack>
    </Card>
  );
}

// ------------------------------------------------------------------ right column

function RiskDot(props: {cx?: number; cy?: number; payload?: {risk: number}}) {
  const {cx, cy, payload} = props;
  if (cx == null || cy == null || !payload) return <g />;
  const high = payload.risk >= 0.5;
  return <circle cx={cx} cy={cy} r={high ? 5 : 4} fill={high ? RED : RISK} stroke="var(--color-background-card)" strokeWidth={2} />;
}

function WeekCard({h}: {h: History}) {
  const data = timelineSeries(h);
  const {trend} = stats(h);
  if (h.entries.length < 2) {
    return (
      <Card padding={5}>
        <VStack gap={2}>
          <Heading level={3}>Your week</Heading>
          <Text color="secondary" textWrap="pretty">
            Your chart starts after two check-ins. Each entry adds a point, so you can see how your writing reads over time.
          </Text>
        </VStack>
      </Card>
    );
  }
  return (
    <Card padding={5}>
      <VStack gap={3}>
        <HStack hAlign="between" vAlign="center">
          <Heading level={3}>Your week</Heading>
          <Badge variant={trend === 'Rising' ? 'warning' : 'success'} label={trend} />
        </HStack>
        <Text color="secondary" textWrap="pretty">
          {trend === 'Rising'
            ? 'Your recent entries have read heavier than earlier ones. It may help to talk to someone you trust.'
            : trend === 'Falling'
              ? 'Your recent entries have read lighter than earlier ones.'
              : 'Your recent entries have stayed at a similar level.'}
        </Text>
        <ResponsiveContainer width="100%" height={200}>
          <LineChart data={data} margin={{top: 8, right: 8, left: 0, bottom: 0}}>
            <ReferenceArea y1={0.5} y2={1} fill={RED} fillOpacity={0.08} ifOverflow="extendDomain" />
            <CartesianGrid vertical={false} stroke="var(--color-border)" />
            <XAxis dataKey="tick" tick={{fontSize: 12, fill: 'var(--color-text-secondary)'}} axisLine={false} tickLine={false} />
            <YAxis domain={[0, 1]} ticks={[0, 0.5, 1]} tick={{fontSize: 12, fill: 'var(--color-text-secondary)'}} axisLine={false} tickLine={false} width={28} />
            <Tooltip formatter={(v, name) => [Number(v).toFixed(2), String(name)]} />
            <Line type="monotone" dataKey="risk" name="Risk" stroke={RISK} strokeWidth={2} dot={<RiskDot />} isAnimationActive={false} />
            <Line type="monotone" dataKey="average" name="Moving average (3)" stroke={AVG} strokeWidth={2} strokeDasharray="6 4" dot={false} isAnimationActive={false} />
          </LineChart>
        </ResponsiveContainer>
        <Text type="supporting" color="secondary">
          Solid: risk per entry. Dashed: average of the last three. Shaded: high-risk band (0.5 and above).
        </Text>
      </VStack>
    </Card>
  );
}

function dot(risk: number): 'success' | 'warning' | 'error' {
  return risk >= 0.5 ? 'error' : risk >= 0.25 ? 'warning' : 'success';
}

function JournalRow({e, isToday, isLast}: {e: HistoryEntry; isToday: boolean; isLast: boolean}) {
  const excerpt = excerptFor(e);
  return (
    <HStack gap={3} vAlign="stretch">
      <VStack gap={1} hAlign="center" xstyle={s.dotCol}>
        <StatusDot variant={dot(e.risk_score)} label={`Risk ${e.risk_score.toFixed(2)}`} xstyle={isToday ? s.halo : undefined} />
        {isLast ? null : <Divider orientation="vertical" xstyle={s.spine} />}
      </VStack>
      <VStack gap={1} xstyle={s.fill}>
        <HStack gap={2} vAlign="center" wrap="wrap">
          <Text weight="semibold">{relativeDay(e.timestamp)}</Text>
          <Badge label={e.label} variant={e.risk_score >= 0.5 ? 'error' : e.risk_score >= 0.25 ? 'warning' : 'success'} />
          <Text type="supporting" color="secondary">
            risk {e.risk_score.toFixed(2)}
          </Text>
        </HStack>
        {excerpt ? (
          <Text color="secondary" xstyle={s.italic}>
            “{excerpt}”
          </Text>
        ) : null}
      </VStack>
    </HStack>
  );
}

function JournalCard({h}: {h: History}) {
  const [showAll, setShowAll] = useState(false);
  const all = [...h.entries].reverse();
  const entries = showAll ? all : all.slice(0, 5);
  if (!all.length) {
    return (
      <Card padding={5}>
        <VStack gap={2}>
          <Heading level={3}>Journal</Heading>
          <Text color="secondary">No entries yet. Your first check-in will appear here.</Text>
        </VStack>
      </Card>
    );
  }
  return (
    <Card padding={5}>
      <VStack gap={3}>
        <HStack hAlign="between" vAlign="center">
          <Heading level={3}>Journal</Heading>
          <Text type="supporting" color="secondary">
            {`${all.length} ${all.length === 1 ? 'entry' : 'entries'}`}
          </Text>
        </HStack>
        <VStack gap={2}>
          {entries.map((e, i) => (
            <JournalRow key={e.timestamp + i} e={e} isToday={i === 0} isLast={i === entries.length - 1} />
          ))}
        </VStack>
        {all.length > 5 ? (
          <Button variant="ghost" size="sm" label={showAll ? 'Show fewer' : `Show all ${all.length}`} onClick={() => setShowAll(v => !v)} />
        ) : null}
      </VStack>
    </Card>
  );
}

function ReadingStep({state, title, detail}: {state: 'success' | 'warning' | 'error' | 'neutral'; title: string; detail: string}) {
  return (
    <HStack gap={3} vAlign="start">
      <VStack xstyle={s.dotCol}>
        <StatusDot variant={state} label={title} />
      </VStack>
      <VStack gap={0}>
        <Text weight="semibold">{title}</Text>
        <Text type="supporting" color="secondary" textWrap="pretty">
          {detail}
        </Text>
      </VStack>
    </HStack>
  );
}

function ReadingCard({a}: {a: Analysis}) {
  const top = Object.entries(a.probs).sort((x, y) => y[1] - x[1])[0];
  const words = a.explanation.highlights
    .slice()
    .sort((x, y) => y.weight - x.weight)
    .slice(0, 3)
    .map(w => `“${a.text.slice(w.start, w.end)}”`);
  const check = a.response_check;
  const sources = citedPassages(a).length;
  return (
    <Card padding={5}>
      <VStack gap={3}>
        <Heading level={3}>How this entry was read</Heading>
        <VStack gap={3}>
          {a.ocr?.text ? <ReadingStep state="neutral" title="Screenshot read" detail="Text found by OCR on this computer was added to the entry." /> : null}
          <ReadingStep
            state={a.escalate ? 'error' : 'success'}
            title={a.escalate ? 'Safety check: escalated' : 'Safety check: clear'}
            detail={a.escalate ? 'Crisis guidance is shown above the reply.' : 'No crisis signals were found.'}
          />
          <ReadingStep state="neutral" title={`Closest match: ${top[0]} (${Math.round(top[1] * 100)}%)`} detail="MentalBERT classifier, fine-tuned on five classes." />
          <ReadingStep state="neutral" title="Words that mattered most" detail={words.length ? words.join(', ') : 'No single word stood out.'} />
          <ReadingStep
            state={a.response_mode === 'template' ? 'warning' : 'success'}
            title={a.response_mode === 'template' ? 'Note: template reply' : 'Note: checked against sources'}
            detail={
              check
                ? `${check.kept} of ${check.sentences} sentences kept, citing ${sources} ${sources === 1 ? 'source' : 'sources'}.`
                : `Cites ${sources} ${sources === 1 ? 'source' : 'sources'}.`
            }
          />
        </VStack>
      </VStack>
    </Card>
  );
}

function WaitingCard() {
  return (
    <Card padding={6} variant="muted">
      <VStack gap={2}>
        <Heading level={3}>Your reading will appear here</Heading>
        <Text color="secondary" textWrap="pretty">
          After you check in, MindTrace shows a short note back to you with its sources, the words that stood out in
          your entry, and how it fits with your week. A safety check runs on every entry.
        </Text>
      </VStack>
    </Card>
  );
}

function LoadingCards() {
  return (
    <VStack gap={6}>
      {[0, 1].map(i => (
        <Card key={i} padding={6}>
          <VStack gap={3}>
            <Skeleton width="40%" height={20} index={i * 3} />
            <Skeleton height={16} index={i * 3 + 1} />
            <Skeleton width="85%" height={16} index={i * 3 + 2} />
          </VStack>
        </Card>
      ))}
    </VStack>
  );
}

// ------------------------------------------------------------------ page

export default function JournalPage() {
  const [a, setA] = useExample();
  const [h, setH] = useState<History>(HISTORY);
  const [isLoading, setLoading] = useState(false);
  useEffect(() => {
    if (!IS_STATIC) fetchHistory().then(setH);
  }, []);
  const now = new Date();
  const onResult = async (r: Analysis) => {
    setA(r);
    setH(await fetchHistory());
  };
  return (
    <AppShell height="auto">
      <Layout
        height="auto"
        contentWidth={1240}
        content={
          <LayoutContent role="main" padding={8}>
            <VStack gap={6}>
              <VStack gap={2}>
                <Eyebrow>{`MindTrace · ${now.toLocaleDateString([], {weekday: 'long', day: 'numeric', month: 'long'})}`}</Eyebrow>
                <Heading level={1}>{greeting(now)}</Heading>
                <Text type="large" color="secondary">
                  Write a few lines about your day. MindTrace reads them with you.
                </Text>
              </VStack>
              <Stats h={h} />
              <Grid columns={{minWidth: 460, max: 2, repeat: 'fit'}} gap={6} align="start">
                <VStack gap={6}>
                  <EntryCard onResult={onResult} isLoading={isLoading} setLoading={setLoading} />
                  {isLoading ? (
                    <LoadingCards />
                  ) : a ? (
                    <>
                      <SafetyCard a={a} />
                      <ReplyCard a={a} />
                      <InsideCard a={a} />
                    </>
                  ) : (
                    <WaitingCard />
                  )}
                </VStack>
                <VStack gap={6} xstyle={s.sticky}>
                  <WeekCard h={h} />
                  {a ? <ReadingCard a={a} /> : null}
                  <JournalCard h={h} />
                </VStack>
              </Grid>
            </VStack>
          </LayoutContent>
        }
        footer={
          <LayoutFooter>
            <Text type="supporting" color="secondary">
              {DISCLAIMER}
            </Text>
          </LayoutFooter>
        }
      />
    </AppShell>
  );
}
