"""
api/launchpad_routes.py
------------------------
Thin HTTP wrapper around launchpad.py's Launchpad pipeline (job creation,
status/detail lookup, override application, publish/reject/unpublish). Every
route is gated by api/launchpad_auth.py's `require_launchpad_key` dependency
(the `X-Launchpad-Key` shared-secret header).

No pipeline logic lives here -- this module only translates HTTP requests
into calls against the `launchpad` module and HTTP responses/errors back out
of whatever `launchpad` returns or raises.
"""
from __future__ import annotations

from fastapi import APIRouter, BackgroundTasks, Depends, HTTPException
from pydantic import BaseModel

import launchpad
from api.launchpad_auth import require_launchpad_key

launchpad_router = APIRouter(
    prefix="/api/launchpad",
    tags=["launchpad"],
    dependencies=[Depends(require_launchpad_key)],
)


# ---------------------------------------------------------------------------
# Request models
# ---------------------------------------------------------------------------


class CreateEventRequest(BaseModel):
    name: str
    date: str
    github_repo: str | None = None
    trends_term: str | None = None
    hn_term: str | None = None
    auto_publish: bool = True


class OverrideRequest(BaseModel):
    overrides: dict


# ---------------------------------------------------------------------------
# Routes
# ---------------------------------------------------------------------------


@launchpad_router.post("/events")
async def create_event(req: CreateEventRequest, background_tasks: BackgroundTasks):
    """Kick off a new Launchpad onboarding job. Runs launchpad.run_pipeline()
    as a background task (it makes real, slow external API calls -- never
    awaited directly in this handler)."""
    candidate = {
        "name": req.name,
        "date": req.date,
        "github_repo": req.github_repo,
        "trends_term": req.trends_term,
        "hn_term": req.hn_term,
    }
    job_id = launchpad.JobStore.create_job(candidate, auto_publish=req.auto_publish)
    background_tasks.add_task(launchpad.run_pipeline, job_id)
    return {"job_id": job_id, "status": "queued"}


@launchpad_router.get("/events")
async def list_events():
    """Every job's full detail (admin-only endpoint, no need to trim)."""
    return {"jobs": launchpad.JobStore.list_jobs()}


@launchpad_router.get("/events/{job_id}")
async def get_event(job_id: str):
    job = launchpad.JobStore.get_job(job_id)
    if job is None:
        raise HTTPException(status_code=404, detail=f"unknown job_id {job_id!r}")
    return job


@launchpad_router.post("/events/{job_id}/override")
async def override_event(job_id: str, req: OverrideRequest):
    if launchpad.JobStore.get_job(job_id) is None:
        raise HTTPException(status_code=404, detail=f"unknown job_id {job_id!r}")
    try:
        launchpad.apply_override(job_id, req.overrides)
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc
    return launchpad.JobStore.get_job(job_id)


@launchpad_router.post("/events/{job_id}/publish")
async def publish_event(job_id: str):
    if launchpad.JobStore.get_job(job_id) is None:
        raise HTTPException(status_code=404, detail=f"unknown job_id {job_id!r}")
    return launchpad.publish(job_id)


@launchpad_router.post("/events/{job_id}/reject")
async def reject_event(job_id: str):
    if launchpad.JobStore.get_job(job_id) is None:
        raise HTTPException(status_code=404, detail=f"unknown job_id {job_id!r}")
    launchpad.reject(job_id)
    return launchpad.JobStore.get_job(job_id)


@launchpad_router.post("/events/{job_id}/unpublish")
async def unpublish_event(job_id: str):
    if launchpad.JobStore.get_job(job_id) is None:
        raise HTTPException(status_code=404, detail=f"unknown job_id {job_id!r}")
    try:
        launchpad.unpublish(job_id)
    except ValueError as exc:
        raise HTTPException(status_code=409, detail=str(exc)) from exc
    return launchpad.JobStore.get_job(job_id)
