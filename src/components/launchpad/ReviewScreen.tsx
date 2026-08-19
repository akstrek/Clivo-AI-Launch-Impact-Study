import { useEffect, useRef, useState } from 'react';
import RobustnessVerdict from '@/components/cards/RobustnessVerdict';
import { Button } from '@/components/ui/button';
import { Checkbox } from '@/components/ui/checkbox';
import { RadioGroup, RadioGroupItem } from '@/components/ui/radio-group';
import { Label } from '@/components/ui/label';
import {
  Table,
  TableHeader,
  TableBody,
  TableRow,
  TableHead,
  TableCell,
} from '@/components/ui/table';
import { formatPValue } from '@/lib/formatters';
import {
  applyLaunchpadOverride,
  publishLaunchpadJob,
  rejectLaunchpadJob,
  unpublishLaunchpadJob,
} from '@/lib/launchpadApi';
import {
  CausalImpactResult,
  DidResult,
  LaunchpadJob,
  LaunchpadMethodKey,
  LaunchpadOverrides,
  SyntheticControlResult,
} from '@/types';

type VerdictState = 'healthy' | 'warning' | 'critical' | 'exploratory';

const fmt = (n: number | null | undefined, digits = 2): string =>
  n === null || n === undefined || Number.isNaN(n) ? 'N/A' : n.toFixed(digits);

function arraysEqualAsSets(a: string[], b: string[]): boolean {
  if (a.length !== b.length) return false;
  const sa = [...a].sort();
  const sb = [...b].sort();
  return sa.every((v, i) => v === sb[i]);
}

/** Per-method viability using RobustnessVerdict's 4-state vocabulary (see
 * that component's own doc comment): `available:true` with no flagged
 * caveat -> healthy; `available:false` -> critical (hard failure, `reason`
 * shown); `available:true` but the method's own selection carries a flagged
 * caveat (currently just DiD's `did_control` candidate failing its own
 * parallel-trends check) -> warning; `available:null` (stage hasn't run /
 * produced a verdict yet) -> exploratory, since the data isn't final. */
function verdictForMethod(key: LaunchpadMethodKey, job: LaunchpadJob): { state: VerdictState; message: string } {
  const m = job.per_method[key];
  if (m.available === false) {
    return { state: 'critical', message: m.reason ?? 'Not available for this event.' };
  }
  if (m.available === null) {
    return { state: 'exploratory', message: 'Not yet computed for this event.' };
  }
  if (key === 'did') {
    const control = job.selection.did_control.selected;
    const candidate = job.selection.did_control.candidates.find((c) => c.name === control);
    if (candidate && candidate.pass === false) {
      return {
        state: 'warning',
        message: `Available, but the parallel-trends check failed for control "${control}" (p = ${formatPValue(
          candidate.parallel_trends_p ?? NaN
        )}). Interpret with caution or pick a different control below.`,
      };
    }
  }
  return { state: 'healthy', message: 'Available and passed its own checks.' };
}

const METHOD_LABELS: Record<LaunchpadMethodKey, string> = {
  did: 'Difference-in-Differences',
  'causal-impact': 'CausalImpact',
  'synthetic-control': 'Synthetic Control',
};

/** Simple labeled key/value readout of a method's headline result -- this
 * deliberately doesn't try to reuse the DiD/CausalImpact/SyntheticControl
 * pages' own result panels (those are page-local, story-vs-stats components
 * built around a whole page layout), just the raw numbers an operator needs
 * to sanity-check before publishing. */
function ResultSummary({ method, result }: { method: LaunchpadMethodKey; result: DidResult | CausalImpactResult | SyntheticControlResult }) {
  let rows: { label: string; value: string }[];
  if (method === 'did') {
    const r = result as DidResult;
    rows = [
      { label: 'Effect estimate', value: `${fmt(r.did_estimate)} / wk` },
      { label: '95% CI', value: `[${fmt(r.ci_95?.[0])}, ${fmt(r.ci_95?.[1])}]` },
      { label: 'P-value', value: formatPValue(r.p_value) },
      { label: 'Significant', value: r.significant ? 'Yes' : 'No' },
      { label: 'Parallel trends p', value: formatPValue(r.parallel_trends?.p_value ?? NaN) },
    ];
  } else if (method === 'causal-impact') {
    const r = result as CausalImpactResult;
    rows = [
      { label: 'Mean effect', value: fmt(r.mean_effect) },
      { label: '95% CI', value: `[${fmt(r.ci_95?.[0])}, ${fmt(r.ci_95?.[1])}]` },
      { label: 'Significant', value: r.significant ? 'Yes' : 'No' },
      { label: 'Month-3 effect', value: fmt(r.month3_effect) },
      { label: 'Durable', value: r.durable ? 'Yes' : 'No' },
      { label: 'Placebo pass', value: r.placebo_pass ? 'Yes' : 'No' },
    ];
  } else {
    const r = result as SyntheticControlResult;
    rows = [
      { label: 'Mean post gap', value: fmt(r.mean_post_gap) },
      { label: 'Week-12 gap', value: fmt(r.week12_gap) },
      { label: 'Permutation p', value: formatPValue(r.permutation_p) },
      { label: 'Verdict', value: r.verdict },
      { label: 'Durable', value: r.durable ? 'Yes' : 'No' },
    ];
  }
  return (
    <dl className="grid grid-cols-2 gap-x-4 gap-y-1 text-[11.9px] font-mono">
      {rows.map((row) => (
        <div key={row.label} className="contents">
          <dt className="text-muted-foreground">{row.label}</dt>
          <dd className="text-foreground text-right">{row.value}</dd>
        </div>
      ))}
    </dl>
  );
}

/** Hand-rolled two-step inline confirm (no `Dialog` component exists in this
 * repo yet, and this doesn't warrant adding one): first click arms a
 * "CONFIRM?" state that auto-resets after a few seconds; a second click
 * within that window actually fires `action`. */
function useConfirmAction(action: () => Promise<void>) {
  const [confirming, setConfirming] = useState(false);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<string>();
  const timerRef = useRef<number>();

  useEffect(() => () => window.clearTimeout(timerRef.current), []);

  const handleClick = async () => {
    if (!confirming) {
      setConfirming(true);
      setError(undefined);
      timerRef.current = window.setTimeout(() => setConfirming(false), 4000);
      return;
    }
    window.clearTimeout(timerRef.current);
    setConfirming(false);
    setBusy(true);
    setError(undefined);
    try {
      await action();
    } catch (e: any) {
      setError(String(e?.message ?? e));
    } finally {
      setBusy(false);
    }
  };

  return { confirming, busy, error, handleClick };
}

interface Props {
  job: LaunchpadJob;
  /** Called after any successful mutation (override/publish/reject/unpublish)
   * so the parent (JobStatusPanel) can re-fetch and pass down the updated
   * job -- this component stays presentational and never fetches itself. */
  onActionComplete?: () => void;
}

export default function ReviewScreen({ job, onActionComplete }: Props) {
  const [scDonors, setScDonors] = useState<string[]>(job.selection.sc_donors.selected);
  const [ciCovariates, setCiCovariates] = useState<string[]>(job.selection.ci_covariates.selected);
  const [didControl, setDidControl] = useState<string | null>(job.selection.did_control.selected);
  const [saving, setSaving] = useState(false);
  const [saveError, setSaveError] = useState<string>();

  // Re-sync local edit state whenever the underlying job's auto-/override-
  // selection actually changes (new job selected, or a save round-tripped
  // through a fresh precompute) -- but this only runs on those transitions,
  // not on every keystroke, since it's keyed off the job prop, not local state.
  useEffect(() => {
    setScDonors(job.selection.sc_donors.selected);
    setCiCovariates(job.selection.ci_covariates.selected);
    setDidControl(job.selection.did_control.selected);
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [job.job_id, JSON.stringify(job.selection)]);

  const scChanged = !arraysEqualAsSets(scDonors, job.selection.sc_donors.selected);
  const ciChanged = !arraysEqualAsSets(ciCovariates, job.selection.ci_covariates.selected);
  const didChanged = didControl !== job.selection.did_control.selected;
  const hasChanges = scChanged || ciChanged || didChanged;

  const handleSaveOverride = async () => {
    const overrides: LaunchpadOverrides = {};
    if (scChanged) overrides.synthetic_control = { donors: scDonors };
    if (ciChanged) overrides.causal_impact = { covariates: ciCovariates };
    if (didChanged && didControl) overrides.did = { control: didControl };
    if (Object.keys(overrides).length === 0) return;

    setSaving(true);
    setSaveError(undefined);
    try {
      await applyLaunchpadOverride(job.job_id, overrides);
      onActionComplete?.();
    } catch (e: any) {
      setSaveError(String(e?.message ?? e));
    } finally {
      setSaving(false);
    }
  };

  const publishAction = useConfirmAction(async () => {
    await publishLaunchpadJob(job.job_id);
    onActionComplete?.();
  });
  const rejectAction = useConfirmAction(async () => {
    await rejectLaunchpadJob(job.job_id);
    onActionComplete?.();
  });
  const unpublishAction = useConfirmAction(async () => {
    await unpublishLaunchpadJob(job.job_id);
    onActionComplete?.();
  });

  const methods: LaunchpadMethodKey[] = ['did', 'causal-impact', 'synthetic-control'];

  return (
    <div className="flex flex-col gap-8 border-t border-border pt-6">
      <div>
        <h3 className="text-[11.9px] font-medium uppercase tracking-[0.08em] font-sans mb-3">Per-Method Viability</h3>
        <div className="flex flex-col gap-2">
          {methods.map((key) => {
            const verdict = verdictForMethod(key, job);
            return (
              <RobustnessVerdict key={key} state={verdict.state}>
                <span className="font-bold mr-2">{METHOD_LABELS[key]}:</span>
                {verdict.message}
              </RobustnessVerdict>
            );
          })}
        </div>
      </div>

      {/* SC donors */}
      {job.selection.sc_donors.candidates.length > 0 && (
        <div>
          <h3 className="text-[11.9px] font-medium uppercase tracking-[0.08em] font-sans mb-2">Synthetic Control: Donor Pool</h3>
          <div className="border border-border overflow-x-auto">
            <Table>
              <TableHeader>
                <TableRow>
                  <TableHead>Include</TableHead>
                  <TableHead>Name</TableHead>
                  <TableHead>Z-score</TableHead>
                  <TableHead>Pre-mean</TableHead>
                  <TableHead>Post-mean</TableHead>
                  <TableHead>Audit reason</TableHead>
                </TableRow>
              </TableHeader>
              <TableBody>
                {job.selection.sc_donors.candidates.map((c) => {
                  const checked = scDonors.includes(c.name);
                  return (
                    <TableRow key={c.name}>
                      <TableCell>
                        <Checkbox
                          checked={checked}
                          onCheckedChange={(v) =>
                            setScDonors((prev) => (v ? [...prev, c.name] : prev.filter((n) => n !== c.name)))
                          }
                        />
                      </TableCell>
                      <TableCell className="font-mono text-[13px]">{c.name}</TableCell>
                      <TableCell className="font-mono text-[13px]">{fmt(c.z_score)}</TableCell>
                      <TableCell className="font-mono text-[13px]">{fmt(c.pre_mean)}</TableCell>
                      <TableCell className="font-mono text-[13px]">{fmt(c.post_mean)}</TableCell>
                      <TableCell className="text-[11.9px] text-muted-foreground whitespace-normal max-w-[240px]">
                        {c.reason ?? 'N/A'}
                      </TableCell>
                    </TableRow>
                  );
                })}
              </TableBody>
            </Table>
          </div>
        </div>
      )}

      {/* CI covariates */}
      {job.selection.ci_covariates.candidates.length > 0 && (
        <div>
          <h3 className="text-[11.9px] font-medium uppercase tracking-[0.08em] font-sans mb-2">CausalImpact: Covariate Pool</h3>
          <div className="border border-border overflow-x-auto">
            <Table>
              <TableHeader>
                <TableRow>
                  <TableHead>Include</TableHead>
                  <TableHead>Name</TableHead>
                  <TableHead>Z-score</TableHead>
                  <TableHead>Audit note</TableHead>
                </TableRow>
              </TableHeader>
              <TableBody>
                {job.selection.ci_covariates.candidates.map((c) => {
                  const checked = ciCovariates.includes(c.name);
                  return (
                    <TableRow key={c.name}>
                      <TableCell>
                        <Checkbox
                          checked={checked}
                          onCheckedChange={(v) =>
                            setCiCovariates((prev) => (v ? [...prev, c.name] : prev.filter((n) => n !== c.name)))
                          }
                        />
                      </TableCell>
                      <TableCell className="font-mono text-[13px]">{c.name}</TableCell>
                      <TableCell className="font-mono text-[13px]">{fmt(c.z_score)}</TableCell>
                      <TableCell className="text-[11.9px] text-muted-foreground whitespace-normal max-w-[320px]">
                        {c.reason ?? 'N/A'}
                      </TableCell>
                    </TableRow>
                  );
                })}
              </TableBody>
            </Table>
          </div>
        </div>
      )}

      {/* DiD control */}
      {job.selection.did_control.candidates.length > 0 && (
        <div>
          <h3 className="text-[11.9px] font-medium uppercase tracking-[0.08em] font-sans mb-2">DiD: Control Pool</h3>
          <div className="border border-border overflow-x-auto">
            <RadioGroup value={didControl ?? undefined} onValueChange={(v) => setDidControl(v)}>
              <Table>
                <TableHeader>
                  <TableRow>
                    <TableHead>Select</TableHead>
                    <TableHead>Name</TableHead>
                    <TableHead>Parallel trends p</TableHead>
                    <TableHead>Pass</TableHead>
                  </TableRow>
                </TableHeader>
                <TableBody>
                  {job.selection.did_control.candidates.map((c) => (
                    <TableRow key={c.name}>
                      <TableCell>
                        <div className="flex items-center">
                          <RadioGroupItem value={c.name} id={`did-control-${c.name}`} />
                        </div>
                      </TableCell>
                      <TableCell className="font-mono text-[13px]">
                        <Label htmlFor={`did-control-${c.name}`} className="cursor-pointer font-mono text-[13px]">
                          {c.name}
                        </Label>
                      </TableCell>
                      <TableCell className="font-mono text-[13px]">{formatPValue(c.parallel_trends_p ?? NaN)}</TableCell>
                      <TableCell className={`font-mono text-[13px] ${c.pass === false ? 'text-critical' : 'text-healthy'}`}>
                        {c.pass === null || c.pass === undefined ? 'N/A' : c.pass ? 'Pass' : 'Fail'}
                      </TableCell>
                    </TableRow>
                  ))}
                </TableBody>
              </Table>
            </RadioGroup>
          </div>
        </div>
      )}

      {(job.selection.sc_donors.candidates.length > 0 ||
        job.selection.ci_covariates.candidates.length > 0 ||
        job.selection.did_control.candidates.length > 0) && (
        <div className="flex items-center gap-3">
          <Button
            onClick={handleSaveOverride}
            disabled={!hasChanges || saving}
            className="bg-accent hover:bg-accent/90 text-background font-bold text-[13px] uppercase tracking-wider rounded-none h-9"
          >
            {saving ? 'Saving…' : 'Save Override'}
          </Button>
          {!hasChanges && <span className="text-[11.9px] font-mono text-muted-2">No changes from the auto-selected baseline.</span>}
          {saveError && <span className="text-[11.9px] font-mono text-critical">{saveError}</span>}
        </div>
      )}

      {/* Headline results */}
      <div>
        <h3 className="text-[11.9px] font-medium uppercase tracking-[0.08em] font-sans mb-2">Precomputed Results</h3>
        <div className="grid grid-cols-1 md:grid-cols-3 gap-4">
          {methods.map((key) => {
            const m = job.per_method[key];
            return (
              <div key={key} className="border border-border p-3 flex flex-col gap-2">
                <span className="text-[11.9px] font-mono font-bold uppercase tracking-wider text-foreground">
                  {METHOD_LABELS[key]}
                </span>
                {m.result ? (
                  <ResultSummary method={key} result={m.result} />
                ) : (
                  <span className="text-[11.9px] font-mono text-muted-foreground">No result{m.reason ? ` (${m.reason})` : '.'}</span>
                )}
              </div>
            );
          })}
        </div>
      </div>

      {/* Actions */}
      <div className="flex items-center gap-3 flex-wrap">
        {job.status === 'awaiting_review' && (
          <>
            <Button
              onClick={publishAction.handleClick}
              disabled={publishAction.busy}
              className="bg-healthy hover:bg-healthy/90 text-background font-bold text-[13px] uppercase tracking-wider rounded-none h-9"
            >
              {publishAction.busy ? 'Publishing…' : publishAction.confirming ? 'Confirm Publish?' : 'Publish'}
            </Button>
            <Button
              onClick={rejectAction.handleClick}
              disabled={rejectAction.busy}
              variant="destructive"
              className="font-bold text-[13px] uppercase tracking-wider rounded-none h-9"
            >
              {rejectAction.busy ? 'Rejecting…' : rejectAction.confirming ? 'Confirm Reject?' : 'Reject'}
            </Button>
          </>
        )}
        {job.status === 'published' && (
          <Button
            onClick={unpublishAction.handleClick}
            disabled={unpublishAction.busy}
            variant="destructive"
            className="font-bold text-[13px] uppercase tracking-wider rounded-none h-9"
          >
            {unpublishAction.busy ? 'Unpublishing…' : unpublishAction.confirming ? 'Confirm Unpublish?' : 'Unpublish'}
          </Button>
        )}
        {(publishAction.error || rejectAction.error || unpublishAction.error) && (
          <span className="text-[11.9px] font-mono text-critical">
            {publishAction.error || rejectAction.error || unpublishAction.error}
          </span>
        )}
      </div>
    </div>
  );
}
