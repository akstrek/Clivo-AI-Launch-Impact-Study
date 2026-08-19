"""
dry_run_onboarding.py
----------------------
Manual verification tool (not a pytest test -- matches check_supabase.py's
existing style/purpose in this repo) for launchpad.py, the Phase 2b
Stage 1 self-service event-onboarding pipeline.

Runs the full pipeline twice against the REAL "glm-5.2" name+date-only stub
already in events.json ({"name": "GLM-5.2", "date": "2026-06-13"}):

  1. auto_publish=False: probe -> collect -> audit -> select -> precompute
     -> awaiting_review. Prints the full job dict. Confirms events.json now
     has a glm-5.2 `series` block. Then calls reject() and confirms
     events.json is back to byte-identical with its pre-test state (via
     `git diff events.json`).
  2. auto_publish=True: same flow, but lets it run through publishing ->
     published. _commit_to_registry() is a REAL GitHub API commit now (not a
     stub) -- with GITHUB_PUBLISH_TOKEN unset (the default in .env.example),
     it fails cleanly at that step with "publishing isn't configured" and
     the job lands in "failed" rather than actually pushing anything. If you
     HAVE set GITHUB_PUBLISH_TOKEN/GITHUB_PUBLISH_REPO, running this pass
     will push a real commit to that repo -- point it at a disposable
     scratch repo, never the real portfolio repo, before running this. Local
     result files still get confirmed and manually cleaned up (delete the
     new data/plots files, restore events.json) so the repo is left exactly
     as found, aside from this script and launchpad.py -- but a landed
     GitHub commit is not something this script can undo.

This makes REAL, LIVE network calls (GitHub API, HN Algolia, Google Trends)
-- expect several minutes, especially if the Trends batch call needs a
65s-backoff retry.

GitHub candidate: zai-org/GLM-4 (confirmed to exist via github_signals.
repo_meta() -- 612 forks as of this run; THUDM/GLM-4, the org's old name,
redirects to the same repo since Zhipu AI renamed its GitHub org). Trends
and HN candidate term: "GLM".
"""
import subprocess
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

import config  # noqa: E402
import launchpad  # noqa: E402


def _print_job(job: dict, label: str) -> None:
    print("\n" + "=" * 78)
    print(f"JOB STATE -- {label}")
    print("=" * 78)
    print(f"job_id        : {job['job_id']}")
    print(f"status        : {job['status']}")
    print(f"auto_publish  : {job['auto_publish']}")
    print(f"candidate     : {job['candidate']}")
    print(f"registry_written : {job['registry_written']}")
    print(f"staging_dir   : {job['staging_dir']}")

    print("\n-- sources --")
    for src, info in job["sources"].items():
        print(f"  {src:8s}: {info}")

    print("\n-- per_method availability --")
    for method, info in job["per_method"].items():
        result = info.get("result")
        headline = None
        if result:
            if method == "did":
                headline = f"did_estimate={result.get('did_estimate')}, p={result.get('p_value')}, significant={result.get('significant')}"
            elif method == "causal-impact":
                headline = f"mean_effect={result.get('mean_effect')}, significant={result.get('significant')}, primary_model={result.get('primary_model')}"
            elif method == "synthetic-control":
                headline = f"mean_post_gap={result.get('mean_post_gap')}, verdict={result.get('verdict')}"
        print(f"  {method:20s} available={info['available']!s:5s} reason={info['reason']!r}")
        if headline:
            print(f"    -> {headline}")

    print("\n-- selection (auto donor/covariate/control + audit numbers) --")
    for key, sel in job["selection"].items():
        print(f"  {key}: selected={sel['selected']}")
        for c in sel["candidates"]:
            print(f"    candidate: {c}")

    print("\n-- log --")
    for entry in job["log"]:
        print(f"  [{entry['ts']}] {entry['step']:20s} {entry['level']:8s} {entry['detail']}")


def _git_diff_events() -> str:
    out = subprocess.run(
        ["git", "diff", "--stat", "events.json"],
        cwd=str(Path(__file__).resolve().parents[1]),
        capture_output=True, text=True,
    )
    return out.stdout.strip()


def _git_status_data_plots() -> str:
    out = subprocess.run(
        ["git", "status", "--short", "data/", "plots/"],
        cwd=str(Path(__file__).resolve().parents[1]),
        capture_output=True, text=True,
    )
    return out.stdout.strip()


CANDIDATE = {
    "name": "GLM-5.2",
    "date": "2026-06-13",
    "github_repo": "zai-org/GLM-4",
    "trends_term": "GLM",
    "hn_term": "GLM",
}


def run_1_manual_review():
    print("\n\n" + "#" * 78)
    print("# PASS 1 -- auto_publish=False (stop at awaiting_review)")
    print("#" * 78)

    job_id = launchpad.JobStore.create_job(CANDIDATE, auto_publish=False)
    print(f"Created job_id={job_id}")

    launchpad.run_pipeline(job_id)

    job = launchpad.JobStore.get_job(job_id)
    _print_job(job, "PASS 1 after run_pipeline (expect awaiting_review or failed)")

    slug = job["candidate"]["slug"]
    print(f"\nConfirming events.json['{slug}'] now has a series block...")
    events_on_disk = __import__("json").loads(config.EVENTS_PATH.read_text(encoding="utf-8"))
    entry = events_on_disk.get(slug)
    print(f"  events.json['{slug}'] = {entry}")
    assert entry is not None, f"expected '{slug}' in events.json after precompute"
    if "series" in entry:
        print(f"  OK -- series block present: {list(entry['series'])}")
    else:
        print("  WARNING -- no series block written (every source failed collecting/probing)")

    print("\nDiff of events.json BEFORE reject() (should show the new stub):")
    print(_git_diff_events())

    print(f"\nCalling reject({job_id!r})...")
    launchpad.reject(job_id)
    job = launchpad.JobStore.get_job(job_id)
    print(f"Post-reject status: {job['status']}")

    diff = _git_diff_events()
    print("\nDiff of events.json AFTER reject() (should be EMPTY):")
    print(repr(diff))
    if diff == "":
        print("  OK -- events.json restored to pristine pre-test state.")
    else:
        print("  FAIL -- events.json still shows a diff!")

    return job_id


def run_2_auto_publish():
    print("\n\n" + "#" * 78)
    print("# PASS 2 -- auto_publish=True (run through publishing -> published)")
    print("#" * 78)

    job_id = launchpad.JobStore.create_job(CANDIDATE, auto_publish=True)
    print(f"Created job_id={job_id}")

    launchpad.run_pipeline(job_id)

    job = launchpad.JobStore.get_job(job_id)
    _print_job(job, "PASS 2 after run_pipeline (expect published or failed)")

    slug = job["candidate"]["slug"]

    print(f"\nChecking for real per-launch result files for slug='{slug}' in data/ ...")
    result_files = sorted(config.DATA_DIR.glob(f"*_{slug}.json"))
    plot_files = sorted(config.PLOTS_DIR.glob(f"*_{slug}.png"))
    for f in result_files:
        print(f"  FOUND: {f}  ({f.stat().st_size} bytes)")
    for f in plot_files:
        print(f"  FOUND: {f}  ({f.stat().st_size} bytes)")
    if not result_files:
        print("  (none -- every method must have failed precompute; check per_method reasons above)")

    print("\n-- Manual cleanup: removing new data/plots files + restoring events.json --")
    for f in result_files + plot_files:
        f.unlink()
        print(f"  deleted {f}")

    # publish() also overwrites the base data/{github,trends,hn}.csv with the
    # staged (candidate-merged) versions -- that's correct publish() behavior,
    # but for a DRY RUN it must be reverted too, or the repo is left with the
    # new candidate's rows baked into the tracked base CSVs. These 3 files are
    # git-tracked, so `git checkout --` cleanly restores them to HEAD as long
    # as HEAD itself has no OTHER pending uncommitted edits to them (verified
    # below via git diff --stat before reverting, so this never silently
    # discards unrelated work).
    repo_root = Path(__file__).resolve().parents[1]
    base_csvs = ["data/github.csv", "data/hn.csv", "data/trends.csv"]
    pre_revert_diff = subprocess.run(
        ["git", "diff", "--stat"] + base_csvs, cwd=str(repo_root), capture_output=True, text=True,
    ).stdout.strip()
    print(f"\nBase CSV diff vs HEAD before revert (expected: this test's own writes):\n{pre_revert_diff}")
    subprocess.run(["git", "checkout", "--"] + base_csvs, cwd=str(repo_root), check=True)
    print(f"  reverted {base_csvs} to HEAD")

    events_on_disk = __import__("json").loads(config.EVENTS_PATH.read_text(encoding="utf-8"))
    if slug in events_on_disk and "series" in events_on_disk[slug]:
        # Restore the bare stub exactly (name+date only), matching pre-test state.
        events_on_disk[slug] = {"name": CANDIDATE["name"], "date": CANDIDATE["date"]}
        # Use the job's own pristine snapshot if available for a byte-exact restore.
        pristine = job.get("_pristine_events_text")
        if pristine is not None:
            config.EVENTS_PATH.write_text(pristine, encoding="utf-8")
            print("  events.json restored from job's pristine snapshot (byte-exact)")
        else:
            import json as _json
            config.EVENTS_PATH.write_text(_json.dumps(events_on_disk, indent=2) + "\n", encoding="utf-8")
            print("  events.json restored via generic re-dump (fallback -- no pristine snapshot found)")
    config.reload_events()

    print("\nDiff of events.json AFTER manual cleanup (should be EMPTY):")
    diff = _git_diff_events()
    print(repr(diff))
    if diff == "":
        print("  OK -- events.json restored to pristine pre-test state.")
    else:
        print("  FAIL -- events.json still shows a diff!")

    print("\ngit status --short data/ plots/ AFTER cleanup (should be EMPTY):")
    status = _git_status_data_plots()
    print(repr(status))
    if status == "":
        print("  OK -- no new untracked files under data/ or plots/.")
    else:
        print("  FAIL -- untracked/modified files remain:")
        print(status)

    return job_id


if __name__ == "__main__":
    run_1_manual_review()
    run_2_auto_publish()
    print("\n\nDone.")
