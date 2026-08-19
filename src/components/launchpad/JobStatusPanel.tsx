import { useCallback, useEffect, useRef, useState } from 'react';
import { getLaunchpadJob } from '@/lib/launchpadApi';
import { LaunchpadJob, LaunchpadSourceStatus } from '@/types';
import { FetchStatus } from '@/components/layout/FetchStatus';
import RobustnessVerdict from '@/components/cards/RobustnessVerdict';
import ReviewScreen from './ReviewScreen';

const POLL_MS = 4000;

// "published"/"rejected"/"unpublished"/"failed" are genuinely terminal --
// polling stops for good. "awaiting_review" is a semi-terminal pause point:
// still poll-worthy if the operator takes an action elsewhere, but we don't
// spin forever on it -- a manual refresh affordance covers that instead.
const TERMINAL = new Set(['published', 'rejected', 'unpublished', 'failed']);
const PAUSE = new Set(['awaiting_review']);

// Statuses at which the review UI (per-method viability, selection pools,
// publish/reject/unpublish actions) is meaningful -- i.e. auditing/selecting
// has actually run and produced a `selection` block.
const REVIEWABLE = new Set(['awaiting_review', 'published', 'rejected', 'unpublished']);

function sourceBadge(label: string, s: LaunchpadSourceStatus) {
  let text: string;
  let colorClass: string;
  if (s.supplied === null && s.probe_passed === null && !s.collected && !s.collect_reason) {
    text = 'NOT SUPPLIED';
    colorClass = 'text-muted-2 border-muted';
  } else if (s.collected) {
    text = 'COLLECTED';
    colorClass = 'text-healthy border-healthy';
  } else if (s.probe_passed === false) {
    text = 'PROBE FAILED';
    colorClass = 'text-critical border-critical';
  } else if (s.probe_passed === true) {
    text = 'COLLECT FAILED';
    colorClass = 'text-warning border-warning';
  } else {
    text = 'PENDING';
    colorClass = 'text-muted-foreground border-muted';
  }
  const title = [s.reason, s.collect_reason].filter(Boolean).join(' | ') || undefined;
  return (
    <span
      key={label}
      title={title}
      className={`inline-flex items-center gap-1 px-2 py-1 border text-[10.8px] font-mono uppercase tracking-wider ${colorClass}`}
    >
      {label}: {text}
    </span>
  );
}

interface Props {
  jobId: string;
  /** Fired every successful poll with the freshly-fetched job -- lets the
   * parent (Launchpad.tsx's Recent Jobs list) keep that row's status/label
   * in sync without a separate listLaunchpadJobs() re-fetch. */
  onJobChange?: (job: LaunchpadJob) => void;
}

export default function JobStatusPanel({ jobId, onJobChange }: Props) {
  const [job, setJob] = useState<LaunchpadJob | null>(null);
  const [error, setError] = useState<string>();
  const stoppedRef = useRef(false);
  const jobRef = useRef<LaunchpadJob | null>(null);
  const onJobChangeRef = useRef(onJobChange);
  onJobChangeRef.current = onJobChange;

  const poll = useCallback(async () => {
    if (stoppedRef.current) return;
    try {
      const j = await getLaunchpadJob(jobId);
      jobRef.current = j;
      setJob(j);
      setError(undefined);
      onJobChangeRef.current?.(j);
      if (TERMINAL.has(j.status) || PAUSE.has(j.status)) {
        stoppedRef.current = true;
      }
    } catch (e: any) {
      // Once we've already reached a terminal state, a later failed poll
      // (e.g. the container restarted) shouldn't retroactively look like an
      // error -- just stop polling silently, per the spec.
      if (jobRef.current && TERMINAL.has(jobRef.current.status)) {
        stoppedRef.current = true;
        return;
      }
      setError(String(e?.message ?? e));
    }
  }, [jobId]);

  const pollRef = useRef(poll);
  pollRef.current = poll;

  useEffect(() => {
    stoppedRef.current = false;
    jobRef.current = null;
    setJob(null);
    setError(undefined);
    pollRef.current();
    const interval = window.setInterval(() => pollRef.current(), POLL_MS);
    return () => window.clearInterval(interval);
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [jobId]);

  const handleManualRefresh = useCallback(() => {
    stoppedRef.current = false;
    poll();
  }, [poll]);

  if (!job) {
    return (
      <FetchStatus state={error ? 'error' : 'loading'} error={error} minHeight="min-h-[200px]">
        <></>
      </FetchStatus>
    );
  }

  const statusLabel = job.status.replace(/_/g, ' ').toUpperCase();
  const isPolling = !stoppedRef.current;

  return (
    <div className="flex flex-col gap-6">
      <div className="flex items-center justify-between flex-wrap gap-3">
        <div className="flex items-center gap-3">
          <span className="text-[11.9px] font-mono font-bold tracking-widest text-foreground uppercase border border-border px-2 py-1">
            {statusLabel}
          </span>
          <span className="text-[11.9px] font-mono text-muted-foreground">
            {job.candidate.name} ({job.candidate.slug})
          </span>
        </div>
        <div className="flex items-center gap-3">
          {isPolling && <span className="text-[10.8px] font-mono text-muted-2 tracking-wider">POLLING…</span>}
          {!isPolling && (
            <button
              type="button"
              onClick={handleManualRefresh}
              className="text-[10.8px] font-mono text-accent hover:underline uppercase tracking-wider"
            >
              Refresh
            </button>
          )}
        </div>
      </div>

      {error && (
        <div className="text-[11.9px] font-mono text-warning border border-warning/40 bg-warning/5 p-2">
          Last refresh failed: {error}
        </div>
      )}

      {job.status === 'published' && (
        <RobustnessVerdict
          state="healthy"
          message="Published. Pending redeploy for the public site to reflect it."
          size="lg"
        />
      )}

      {job.status === 'failed' && (
        <RobustnessVerdict
          state="critical"
          message={job.failure?.error ?? 'Job failed. See the log below for details.'}
          size="lg"
        />
      )}

      <div>
        <h3 className="text-[11.9px] font-medium uppercase tracking-[0.08em] font-sans mb-2">Sources</h3>
        <div className="flex flex-wrap gap-2">
          {sourceBadge('GitHub', job.sources.github)}
          {sourceBadge('Trends', job.sources.trends)}
          {sourceBadge('HN', job.sources.hn)}
        </div>
      </div>

      <div>
        <h3 className="text-[11.9px] font-medium uppercase tracking-[0.08em] font-sans mb-2">Job Log</h3>
        <div className="flex flex-col gap-1 max-h-[320px] overflow-y-auto border border-border p-3 bg-surface-2">
          {job.log.length === 0 && (
            <span className="text-[11.9px] font-mono text-muted-foreground">No log entries yet.</span>
          )}
          {job.log.map((entry, i) => {
            const color =
              entry.level === 'error' ? 'text-critical' : entry.level === 'warning' ? 'text-warning' : 'text-foreground';
            return (
              <div key={i} className={`text-[11.9px] font-mono ${color} flex gap-2 items-baseline`}>
                <span className="text-muted-2 shrink-0">{new Date(entry.ts).toLocaleTimeString()}</span>
                <span className="shrink-0 uppercase text-muted-foreground">[{entry.step}]</span>
                <span className="break-words">{entry.detail}</span>
              </div>
            );
          })}
        </div>
      </div>

      {REVIEWABLE.has(job.status) && (
        <ReviewScreen job={job} onActionComplete={handleManualRefresh} />
      )}
    </div>
  );
}
