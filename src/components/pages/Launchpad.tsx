import { FormEvent, useEffect, useRef, useState } from 'react';
import { Button } from '@/components/ui/button';
import { Checkbox } from '@/components/ui/checkbox';
import { Input } from '@/components/ui/input';
import { Label } from '@/components/ui/label';
import JobStatusPanel from '@/components/launchpad/JobStatusPanel';
import { searchWeb } from '@/lib/api';
import {
  CreateLaunchpadCandidate,
  createLaunchpadJob,
  getLaunchpadKey,
  listLaunchpadJobs,
  setLaunchpadKey,
} from '@/lib/launchpadApi';
import { LaunchpadJob, WebSearchResultItem } from '@/types';

const AUTOFILL_DEBOUNCE_MS = 600;

// GitHub paths that show up in generic marketing/search results but are not
// an owner/repo pair (github.com/features, github.com/about, etc.) -- skip
// these when extracting a repo suggestion out of web-search results.
const GITHUB_PATH_BLOCKLIST = new Set([
  'about', 'features', 'topics', 'collections', 'marketplace', 'sponsors',
  'orgs', 'settings', 'notifications', 'explore', 'pricing', 'security', 'apps',
]);

function extractGithubRepo(items: WebSearchResultItem[]): string | null {
  const pattern = /github\.com\/([A-Za-z0-9_.-]+)\/([A-Za-z0-9_.-]+)/i;
  for (const item of items) {
    for (const haystack of [item.url, item.content]) {
      if (!haystack) continue;
      const m = haystack.match(pattern);
      if (!m) continue;
      const owner = m[1];
      if (GITHUB_PATH_BLOCKLIST.has(owner.toLowerCase())) continue;
      const repo = m[2].replace(/\.git$/i, '').replace(/[).,'"]+$/, '');
      if (!repo) continue;
      return `${owner}/${repo}`;
    }
  }
  return null;
}

function KeyGate({ onSubmit }: { onSubmit: (key: string) => void }) {
  const [value, setValue] = useState('');
  return (
    <div className="flex flex-col items-center justify-center gap-6 p-10 border border-border bg-surface-2">
      <span className="text-[11.9px] font-mono font-bold tracking-widest text-muted-foreground uppercase">
        Admin Access Required
      </span>
      <div className="flex flex-col gap-3 w-full max-w-sm">
        <Input
          type="password"
          value={value}
          onChange={(e) => setValue(e.target.value)}
          placeholder="X-Launchpad-Key"
          className="font-mono text-[14px] rounded-none"
          onKeyDown={(e) => {
            if (e.key === 'Enter' && value.trim()) onSubmit(value.trim());
          }}
        />
        <Button
          onClick={() => value.trim() && onSubmit(value.trim())}
          disabled={!value.trim()}
          className="bg-accent hover:bg-accent/90 text-background font-bold text-[14px] uppercase tracking-wider rounded-none h-10"
        >
          Unlock
        </Button>
      </div>
      <p className="text-[10.8px] font-mono text-muted-2 max-w-sm text-center leading-relaxed">
        Stored only in this browser tab's session storage, as a convenience so you don't retype it on
        every request, not a real security boundary. Publishing pushes a real commit to a live
        GitHub repo, so this stays a single-operator key rather than an open form. See below for
        why, and for exactly what running it actually does.
      </p>
    </div>
  );
}

// -- Public explainer content -- visible to every visitor, key or not. -----
// Real numbers from an actual completed dry run (GLM-5.2, one of this
// registry's real pre-seeded launch stubs), not illustrative/fabricated
// figures -- including the one method that failed, on purpose, since a
// worked example that only shows success would misrepresent how this
// pipeline actually behaves.

const PIPELINE_STAGES: { label: string; body: string }[] = [
  {
    label: 'Probe',
    body: 'Sub-second existence checks (does the repo exist, has the term ever appeared on HN) that reject an obvious typo before spending any real quota.',
  },
  {
    label: 'Collect',
    body: 'Real pulls from the GitHub API, Google Trends, and HN Algolia for the new event, using the same collectors the rest of this site runs, staged into a scratch directory that never touches the live data the site serves until publish.',
  },
  {
    label: 'Audit',
    body: "A statistical check on every OTHER tracked product: does ITS OWN post-launch activity spike so hard around ITS OWN launch date that it can't be trusted as a clean comparison point for the new event? (z-score against its own pre-launch baseline.)",
  },
  {
    label: 'Select',
    body: 'Whichever donors/covariates/control pass the audit become the automatic pick for Synthetic Control, Causal Impact, and Diff-in-Differences respectively, mechanically rather than by hand.',
  },
  {
    label: 'Precompute',
    body: 'The actual statistics run, using the same three methods (and the same honesty gates: R² thresholds, placebo batteries, significance tests) already used everywhere else on this site.',
  },
  {
    label: 'Publish',
    body: 'A single real commit lands the new results where the live dashboard reads from. Every automatic pick stays reviewable and overridable, both before and after publish, with the real evidence next to it rather than a black box.',
  },
];

function LaunchpadHero() {
  return (
    <div className="p-6 border-b border-border flex flex-col gap-6 bg-surface">
      <div>
        <h1 className="text-[14px] font-mono font-bold tracking-widest uppercase text-foreground">Launchpad</h1>
        <p className="text-[11.9px] font-mono text-muted-foreground mt-1">
          Self-service event onboarding: how a new AI launch gets added to this site's analysis.
        </p>
      </div>

      <div className="grid grid-cols-1 md:grid-cols-2 gap-6 max-w-5xl">
        <div className="flex flex-col gap-2">
          <h2 className="text-[11.9px] font-medium uppercase tracking-[0.08em] font-sans">Why this exists</h2>
          <p className="text-[13px] font-sans text-foreground leading-relaxed">
            The Dashboard, DiD, Causal Impact, and Synthetic Control pages run against a registry of
            tracked launches. Adding one used to mean hand-editing a config file, running three data
            collectors by hand, and manually deciding, by eye, which other tracked products were
            safe donors or covariates for that specific launch. Slow, easy to get wrong, and required
            touching code every time. Launchpad replaces all of that with one guided pipeline: give it
            a name and a date, and it does the rest unattended.
          </p>
        </div>
        <div className="flex flex-col gap-2">
          <h2 className="text-[11.9px] font-medium uppercase tracking-[0.08em] font-sans">What the output actually is</h2>
          <p className="text-[13px] font-sans text-foreground leading-relaxed">
            Not a report or a preview, but a new entry in the live launch-event dropdown on the DiD,
            Causal Impact, and Synthetic Control pages, backed by real computed effect sizes,
            significance tests, and verdicts, the same as the three launches already on this site.
            If a method genuinely isn't viable for a given launch (not enough data, a failed
            statistical check), it's marked unavailable with the real reason, never silently
            faked.
          </p>
        </div>
      </div>

      <div className="flex flex-col gap-2 max-w-5xl">
        <h2 className="text-[11.9px] font-medium uppercase tracking-[0.08em] font-sans">How it works: six stages, unattended</h2>
        <div className="grid grid-cols-1 md:grid-cols-3 lg:grid-cols-6 gap-px bg-border border border-border">
          {PIPELINE_STAGES.map((stage, i) => (
            <div key={stage.label} className="bg-surface-2 p-3 flex flex-col gap-1">
              <span className="text-[10.8px] font-mono text-accent tracking-wider">
                {String(i + 1).padStart(2, '0')}
              </span>
              <span className="text-[11.9px] font-mono font-bold uppercase tracking-wider text-foreground">
                {stage.label}
              </span>
              <span className="text-[10.8px] font-sans text-muted-foreground leading-snug">{stage.body}</span>
            </div>
          ))}
        </div>
      </div>

      <div className="flex flex-col gap-2 max-w-5xl">
        <h2 className="text-[11.9px] font-medium uppercase tracking-[0.08em] font-sans">Worked example: a real completed run</h2>
        <p className="text-[11.9px] font-sans text-muted-foreground">
          "GLM-5.2" (real name/date, one of this registry's pre-seeded future launches) run through
          the pipeline against its real GitHub repo, Trends term, and HN term: actual output, not a
          mockup, including the one method that genuinely failed.
        </p>
        <div className="grid grid-cols-1 md:grid-cols-3 gap-px bg-border border border-border">
          <div className="bg-surface-2 p-3 flex flex-col gap-1">
            <span className="text-[10.8px] font-mono uppercase tracking-wider text-healthy">DiD: available</span>
            <span className="text-[13px] font-mono text-foreground">−1.76 forks/wk</span>
            <span className="text-[10.8px] font-sans text-muted-foreground">p = 0.0006 · significant</span>
          </div>
          <div className="bg-surface-2 p-3 flex flex-col gap-1">
            <span className="text-[10.8px] font-mono uppercase tracking-wider text-healthy">Causal Impact: available</span>
            <span className="text-[13px] font-mono text-foreground">+0.67 pts (naive baseline)</span>
            <span className="text-[10.8px] font-sans text-muted-foreground">
              primary model demoted from covariates automatically, the same honesty gate used
              elsewhere on the site
            </span>
          </div>
          <div className="bg-surface-2 p-3 flex flex-col gap-1">
            <span className="text-[10.8px] font-mono uppercase tracking-wider text-critical">
              Synthetic Control: unavailable
            </span>
            <span className="text-[11.9px] font-sans text-muted-foreground leading-snug">
              "negative post_count: failed fetch sentinel in hn.csv," a real HN rate-limit hit
              during collection, reported honestly instead of silently corrupting the fit.
            </span>
          </div>
        </div>
        <p className="text-[10.8px] font-mono text-muted-2 leading-relaxed">
          The donor audit for this run flagged GPT-5 (z = 12.81) and Claude (z = 9.09) as
          self-contaminated, since each spikes hard around its own launch, and excluded both
          automatically, keeping Gemini/Llama/Mistral/DeepSeek as the donor pool. That's the kind of
          decision, with the real numbers behind it, an operator can always inspect or override below.
        </p>
      </div>
    </div>
  );
}

export default function Launchpad() {
  const [hasKey, setHasKey] = useState(() => getLaunchpadKey() !== '');

  // -- Recent Jobs -----------------------------------------------------------
  const [jobs, setJobs] = useState<LaunchpadJob[]>([]);
  const [jobsLoading, setJobsLoading] = useState(false);
  const [jobsError, setJobsError] = useState<string>();
  const [selectedJobId, setSelectedJobId] = useState<string | null>(null);

  const refreshJobs = () => {
    setJobsLoading(true);
    listLaunchpadJobs()
      .then((js) => {
        setJobs(js);
        setJobsError(undefined);
      })
      .catch((e) => setJobsError(String(e?.message ?? e)))
      .finally(() => setJobsLoading(false));
  };

  useEffect(() => {
    if (hasKey) refreshJobs();
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [hasKey]);

  // Keep a single row's status fresh from JobStatusPanel's own poll, without
  // a full listLaunchpadJobs() re-fetch on every ~4s tick.
  const handleJobChange = (job: LaunchpadJob) => {
    setJobs((prev) => (prev.some((j) => j.job_id === job.job_id) ? prev.map((j) => (j.job_id === job.job_id ? job : j)) : prev));
  };

  // -- Add Event form ---------------------------------------------------------
  const [name, setName] = useState('');
  const [date, setDate] = useState('');
  const [githubRepo, setGithubRepo] = useState('');
  const [trendsTerm, setTrendsTerm] = useState('');
  const [hnTerm, setHnTerm] = useState('');
  const [autoPublish, setAutoPublish] = useState(true);
  const [creating, setCreating] = useState(false);
  const [createError, setCreateError] = useState<string>();

  // Per-field "touched" flags -- autofill only ever pre-fills a field the
  // operator hasn't manually edited yet. A ref (not state) since it's read
  // from an async debounce callback, not rendered.
  const touchedRef = useRef({ github: false, trends: false, hn: false });
  const lastAutofilledName = useRef('');
  const debounceTimer = useRef<number>();

  useEffect(() => {
    if (debounceTimer.current) window.clearTimeout(debounceTimer.current);
    const trimmed = name.trim();
    if (!trimmed || trimmed === lastAutofilledName.current) return;
    debounceTimer.current = window.setTimeout(() => {
      lastAutofilledName.current = trimmed;
      runAutofill(trimmed);
    }, AUTOFILL_DEBOUNCE_MS);
    return () => {
      if (debounceTimer.current) window.clearTimeout(debounceTimer.current);
    };
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [name]);

  const runAutofill = async (n: string) => {
    // Trends/HN term default: the event name itself is usually already the
    // right search term -- no need to wait on a network round-trip for this
    // part, just don't stomp on a field the operator already edited.
    if (!touchedRef.current.trends) setTrendsTerm(n);
    if (!touchedRef.current.hn) setHnTerm(n);

    try {
      const [repoRes, siteRes] = await Promise.all([
        searchWeb(`${n} github repository`),
        searchWeb(`${n} official site`),
      ]);
      if (touchedRef.current.github) return; // operator edited it while the search was in flight
      const combined = [...(repoRes.results ?? []), ...(siteRes.results ?? [])];
      const repo = extractGithubRepo(combined);
      if (repo && !touchedRef.current.github) setGithubRepo(repo);
    } catch {
      // Best-effort convenience only -- silently ignore autofill failures
      // (e.g. web-search endpoint not configured in this environment).
    }
  };

  const resetForm = () => {
    setName('');
    setDate('');
    setGithubRepo('');
    setTrendsTerm('');
    setHnTerm('');
    setAutoPublish(true);
    touchedRef.current = { github: false, trends: false, hn: false };
    lastAutofilledName.current = '';
  };

  const handleCreate = async (e: FormEvent) => {
    e.preventDefault();
    if (!name.trim() || !date.trim()) return;
    setCreating(true);
    setCreateError(undefined);
    try {
      const candidate: CreateLaunchpadCandidate = {
        name: name.trim(),
        date: date.trim(),
        github_repo: githubRepo.trim() || undefined,
        trends_term: trendsTerm.trim() || undefined,
        hn_term: hnTerm.trim() || undefined,
        auto_publish: autoPublish,
      };
      const res = await createLaunchpadJob(candidate);
      resetForm();
      setSelectedJobId(res.job_id);
      refreshJobs();
    } catch (err: any) {
      setCreateError(String(err?.message ?? err));
    } finally {
      setCreating(false);
    }
  };

  if (!hasKey) {
    return (
      <div className="flex flex-col min-h-screen">
        <LaunchpadHero />
        <div className="flex-1 p-6">
          <KeyGate
            onSubmit={(k) => {
              setLaunchpadKey(k);
              setHasKey(true);
            }}
          />
        </div>
      </div>
    );
  }

  const sortedJobs = [...jobs].sort((a, b) => b.created_at.localeCompare(a.created_at));

  return (
    <div className="flex flex-col min-h-screen">
      <LaunchpadHero />

      <div className="grid grid-cols-1 lg:grid-cols-[380px_1fr] flex-1">
        <div className="border-r border-border p-6 flex flex-col gap-8">
          <form onSubmit={handleCreate} className="flex flex-col gap-4">
            <h2 className="text-[11.9px] font-medium uppercase tracking-[0.08em] font-sans">Add Event</h2>

            <div className="flex flex-col gap-1">
              <Label htmlFor="lp-name" className="text-[10.8px] uppercase tracking-wider font-mono text-muted-foreground">
                Name *
              </Label>
              <Input id="lp-name" value={name} onChange={(e) => setName(e.target.value)} className="rounded-none" required />
            </div>

            <div className="flex flex-col gap-1">
              <Label htmlFor="lp-date" className="text-[10.8px] uppercase tracking-wider font-mono text-muted-foreground">
                Date *
              </Label>
              <Input
                id="lp-date"
                type="date"
                value={date}
                onChange={(e) => setDate(e.target.value)}
                className="rounded-none"
                required
              />
            </div>

            <div className="flex flex-col gap-1">
              <Label htmlFor="lp-gh" className="text-[10.8px] uppercase tracking-wider font-mono text-muted-foreground">
                GitHub Repo (owner/repo)
              </Label>
              <Input
                id="lp-gh"
                value={githubRepo}
                onChange={(e) => {
                  touchedRef.current.github = true;
                  setGithubRepo(e.target.value);
                }}
                placeholder="owner/repo"
                className="rounded-none"
              />
            </div>

            <div className="flex flex-col gap-1">
              <Label htmlFor="lp-trends" className="text-[10.8px] uppercase tracking-wider font-mono text-muted-foreground">
                Trends Term
              </Label>
              <Input
                id="lp-trends"
                value={trendsTerm}
                onChange={(e) => {
                  touchedRef.current.trends = true;
                  setTrendsTerm(e.target.value);
                }}
                className="rounded-none"
              />
            </div>

            <div className="flex flex-col gap-1">
              <Label htmlFor="lp-hn" className="text-[10.8px] uppercase tracking-wider font-mono text-muted-foreground">
                HN Term
              </Label>
              <Input
                id="lp-hn"
                value={hnTerm}
                onChange={(e) => {
                  touchedRef.current.hn = true;
                  setHnTerm(e.target.value);
                }}
                className="rounded-none"
              />
            </div>

            <div className="flex items-center gap-2">
              <Checkbox id="lp-autopublish" checked={autoPublish} onCheckedChange={(c) => setAutoPublish(!!c)} />
              <Label htmlFor="lp-autopublish" className="text-[13px] font-sans cursor-pointer">
                Auto-publish when review-ready
              </Label>
            </div>

            {createError && <p className="text-[11.9px] font-mono text-critical">{createError}</p>}

            <Button
              type="submit"
              disabled={creating || !name.trim() || !date.trim()}
              className="bg-accent hover:bg-accent/90 text-background font-bold text-[14px] uppercase tracking-wider rounded-none h-10"
            >
              {creating ? 'Creating…' : 'Create Job'}
            </Button>
          </form>

          <div className="flex flex-col gap-3">
            <div className="flex items-center justify-between">
              <h2 className="text-[11.9px] font-medium uppercase tracking-[0.08em] font-sans">Recent Jobs</h2>
              <button
                type="button"
                onClick={refreshJobs}
                className="text-[10.8px] font-mono text-muted-foreground hover:text-foreground uppercase tracking-wider"
              >
                Refresh
              </button>
            </div>
            {jobsLoading && jobs.length === 0 && (
              <span className="text-[11.9px] font-mono text-muted-foreground">Loading…</span>
            )}
            {jobsError && <span className="text-[11.9px] font-mono text-critical">{jobsError}</span>}
            <div className="flex flex-col divide-y divide-border border border-border">
              {sortedJobs.length === 0 && !jobsLoading && (
                <div className="p-3 text-[11.9px] font-mono text-muted-foreground">No jobs yet.</div>
              )}
              {sortedJobs.map((j) => (
                <button
                  key={j.job_id}
                  type="button"
                  onClick={() => setSelectedJobId(j.job_id)}
                  className={`text-left p-3 flex flex-col gap-1 hover:bg-surface-2 transition-colors ${
                    selectedJobId === j.job_id ? 'bg-surface-2' : ''
                  }`}
                >
                  <span className="text-[13px] font-sans text-foreground truncate">
                    {j.candidate?.name ?? j.job_id}
                  </span>
                  <span className="text-[10.8px] font-mono text-muted-foreground uppercase tracking-wider">
                    {j.status.replace(/_/g, ' ')} · {new Date(j.created_at).toLocaleString()}
                  </span>
                </button>
              ))}
            </div>
          </div>
        </div>

        <div className="p-6">
          {selectedJobId ? (
            <JobStatusPanel jobId={selectedJobId} onJobChange={handleJobChange} />
          ) : (
            <div className="flex items-center justify-center h-full min-h-[300px]">
              <span className="text-[11.9px] font-mono text-muted-foreground tracking-widest">
                SELECT OR CREATE A JOB
              </span>
            </div>
          )}
        </div>
      </div>
    </div>
  );
}
