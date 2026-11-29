# SPDX-FileCopyrightText: 2026 Gary Frattarola <garyf@parkviewlab.ai>
#
# SPDX-License-Identifier: MIT OR Apache-2.0

"""The endpoints that give the Dashboard's data to other programs, under `/api/v1`.

docs/endpoints.md specifies them and is their authority. Each endpoint carries
what its tabs show and nothing the page does not show:

- `GET /api/v1/repositories`, the full gather, with the overview's roll-up for
  each repository. It answers from the last full gather while that gather was
  wholly successful and is younger than `API_MAX_AGE_SECONDS`; otherwise it
  gathers afresh, and every request that arrives during that gather awaits it.
- `GET /api/v1/pull-requests`, the open pull requests alone, gathered afresh on
  every request.

Every fact is carried in one of three states, never collapsed: gathered,
`{"state": "gathered", "value": ...}`, the value possibly empty; not gathered,
`{"state": "not_gathered"}`, with no value and never zeroed; and not applicable,
`null` in place of the fact. Enumerations are carried as the tokens of the
tables below, not as the page's words, so that a change of wording on the page
changes no answer.

Every answer is 200, a partial gather's included; 503 only where the gather
raised before it returned, and then the body names the kind of the error alone,
never its message, which has not passed the redaction a problem's detail passes.
"""

from __future__ import annotations

import asyncio
import logging
import time
from collections.abc import Callable
from dataclasses import dataclass
from datetime import datetime
from typing import Any
from zoneinfo import ZoneInfo

from fastapi.responses import JSONResponse
from nicegui import app

from hazel_tracking.config import API_MAX_AGE_SECONDS
from hazel_tracking.model import (
    CheckState,
    DevRelease,
    Fact,
    Gather,
    GatherPullRequests,
    NotGathered,
    OpenPullRequest,
    Problem,
    PullRequest,
    PullRequestRef,
    PullRequestsSnapshot,
    PullRequestStatus,
    RateLimit,
    Readiness,
    ReleaseCondition,
    Repository,
    Snapshot,
    TrunkChecks,
    WorkingBranch,
)
from hazel_tracking.overview import OverviewRow, overview_row

PREFIX = "/api/v1"
REPOSITORIES_PATH = f"{PREFIX}/repositories"
PULL_REQUESTS_PATH = f"{PREFIX}/pull-requests"
GITHUB_URL = "https://github.com"

type Json = Any

_log = logging.getLogger(__name__)

# The tokens, each beside the enumeration value whose page words it stands for.
CHECK_STATE_TOKENS: dict[CheckState, str] = {
    CheckState.PASSING: "passing",
    CheckState.FAILING: "failing",
    CheckState.RUNNING: "running",
    CheckState.NONE: "none",
}
PULL_REQUEST_STATUS_TOKENS: dict[PullRequestStatus, str] = {
    PullRequestStatus.DRAFT: "draft",
    PullRequestStatus.CONFLICTS: "conflicts",
    PullRequestStatus.CHECKS_FAILING: "checks_failing",
    PullRequestStatus.CHECKS_RUNNING: "checks_running",
    PullRequestStatus.BEHIND: "behind_base",
    PullRequestStatus.READY: "ready_to_merge",
}
RELEASE_CONDITION_TOKENS: dict[ReleaseCondition, str] = {
    ReleaseCondition.NOTHING_TO_RELEASE: "nothing_to_release",
    ReleaseCondition.CHECKS_FAILING: "checks_failing_on_develop",
    ReleaseCondition.BACK_MERGE_PENDING: "back_merge_pending",
}


# ---- the three states ---------------------------------------------------------------


def fact[T](value: Fact[T], encode: Callable[[T], Json] = lambda v: v) -> Json:
    """A fact as JSON: gathered with its value, which `encode` writes, or not gathered."""
    if isinstance(value, NotGathered):
        return {"state": "not_gathered"}
    return {"state": "gathered", "value": encode(value.value)}


def optional[T](value: T | None, encode: Callable[[T], Json]) -> Json:
    """A value that may be absent (`None`), written as `null` where it is."""
    return None if value is None else encode(value)


def time_of(moment: datetime, zone: ZoneInfo) -> str:
    """A time in the lab's zone, as the page shows it, with its offset."""
    return moment.astimezone(zone).isoformat()


# ---- the parts ------------------------------------------------------------------------


def problem(p: Problem) -> Json:
    return {
        "what": p.what,
        "why": p.why,
        "details": [{"call": d.call, "status": d.status, "message": d.message} for d in p.details],
    }


def rate_limit(r: RateLimit, zone: ZoneInfo) -> Json:
    return {"remaining": r.remaining, "resets_at": time_of(r.resets_at, zone)}


def pull_request_ref(ref: PullRequestRef) -> Json:
    return {"number": ref.number, "url": ref.url}


def pull_request(pr: PullRequest) -> Json:
    return {
        "number": pr.number,
        "url": pr.url,
        "status": fact(pr.status, PULL_REQUEST_STATUS_TOKENS.__getitem__),
    }


def working_branch(b: WorkingBranch) -> Json:
    return {
        "name": b.name,
        "behind": fact(b.behind),
        "pull_request": fact(b.pull_request, lambda ref: optional(ref, pull_request_ref)),
    }


def trunk_checks(c: TrunkChecks) -> Json:
    return {"trunk": c.trunk, "state": fact(c.state, CHECK_STATE_TOKENS.__getitem__)}


def dev_release(d: DevRelease) -> Json:
    return {"version": d.version}


def readiness(r: Readiness) -> Json:
    failing = [RELEASE_CONDITION_TOKENS[c] for c in ReleaseCondition if c in r.failing]
    return {"ready": not failing, "failing": failing}


def overview(row: OverviewRow) -> Json:
    """The overview's roll-up: what the overview derives and the detail does not show as such."""
    return {
        "final_version": fact(row.final_version),
        "failing_trunks": fact(row.failing_trunks, list),
        "pull_requests_waiting": fact(
            row.pull_requests_waiting,
            lambda counts: {PULL_REQUEST_STATUS_TOKENS[s]: n for s, n in counts},
        ),
        "waiting": row.waiting,
    }


def repository(repo: Repository, zone: ZoneInfo) -> Json:
    unreleased = optional(
        repo.unreleased,
        lambda u: {"pull_requests": fact(u.pull_requests), "documentation": fact(u.documentation)},
    )
    return {
        "name": repo.name,
        "url": f"{GITHUB_URL}/{repo.name}",
        "trunks": {"integration": repo.trunks.integration, "release": repo.trunks.release},
        "last_push": fact(repo.last_push, lambda t: optional(t, lambda m: time_of(m, zone))),
        "open_issues": fact(repo.open_issues),
        "newest_tag": fact(repo.newest_tag),
        "newest_release": fact(repo.newest_release),
        "dev_release": fact(repo.dev_release, lambda d: optional(d, dev_release)),
        "unreleased": unreleased,
        "readiness": optional(repo.readiness, lambda r: fact(r, readiness)),
        "back_merge_pending": optional(repo.back_merge_pending, fact),
        "checks": [trunk_checks(c) for c in repo.checks],
        "working_branches": fact(repo.working_branches, lambda bs: [working_branch(b) for b in bs]),
        "pull_requests": fact(repo.pull_requests, lambda ps: [pull_request(p) for p in ps]),
        "overview": overview(overview_row(repo)),
    }


def open_pull_request(o: OpenPullRequest) -> Json:
    return {"repository": o.repository, "title": o.title, **pull_request(o.pull_request)}


# ---- the two answers ------------------------------------------------------------------


def repositories_answer(snapshot: Snapshot, age_seconds: float, zone: ZoneInfo) -> Json:
    return {
        "gathered_at": time_of(snapshot.began_at, zone),
        "age_seconds": round(age_seconds, 3),
        "max_age_seconds": API_MAX_AGE_SECONDS,
        "duration_seconds": round(snapshot.duration_seconds, 3),
        "completed": snapshot.completed,
        "sources": list(snapshot.sources),
        "archived": {"state": "not_gathered"}
        if snapshot.archived is None
        else {"state": "gathered", "value": snapshot.archived},
        "rate_limit": optional(snapshot.rate_limit, lambda r: rate_limit(r, zone)),
        "credential_expires_at": optional(snapshot.credential_expires_at, lambda m: time_of(m, zone)),
        "problems": [problem(p) for p in snapshot.problems],
        "repositories": [repository(r, zone) for r in snapshot.repositories],
    }


def pull_requests_answer(snapshot: PullRequestsSnapshot, age_seconds: float, zone: ZoneInfo) -> Json:
    return {
        "gathered_at": time_of(snapshot.began_at, zone),
        "age_seconds": round(age_seconds, 3),
        "duration_seconds": round(snapshot.duration_seconds, 3),
        "completed": snapshot.completed,
        "rate_limit": optional(snapshot.rate_limit, lambda r: rate_limit(r, zone)),
        "problems": [problem(p) for p in snapshot.problems],
        "pull_requests": fact(snapshot.pull_requests, lambda ps: [open_pull_request(o) for o in ps]),
    }


def wholly_successful(snapshot: Snapshot) -> bool:
    return snapshot.completed and not snapshot.problems


# ---- the shared full gather -------------------------------------------------------------


@dataclass
class _Kept:
    snapshot: Snapshot
    started: float  # by `clock`, when the gather began


class SharedGather:
    """The full gather as the endpoint for repositories reads it.

    It answers with the last full gather while that gather was wholly successful
    and began less than `max_age` seconds ago; otherwise it starts one gather, and
    every caller that arrives while it runs awaits the same one. A gather that is
    not wholly successful is answered to those who awaited it and kept for no one
    else, and no earlier result is answered in its place (R11). The result is held
    in memory alone, for at most `max_age` seconds' use.
    """

    def __init__(
        self,
        gather: Gather,
        *,
        max_age: float = API_MAX_AGE_SECONDS,
        clock: Callable[[], float] = time.monotonic,
    ) -> None:
        self._gather = gather
        self._max_age = max_age
        self._clock = clock
        self._kept: _Kept | None = None
        self._running: asyncio.Task[_Kept] | None = None

    async def get(self) -> tuple[Snapshot, float]:
        """The snapshot to answer with, and its age in seconds now."""
        kept = self._kept
        if kept is not None and self._clock() - kept.started < self._max_age:
            return kept.snapshot, self._clock() - kept.started
        if self._running is None:
            self._running = asyncio.ensure_future(self._run())
            # Retrieve the outcome even where every caller has gone away, so that a failure is
            # never logged by asyncio with its message, which has not passed the redaction.
            self._running.add_done_callback(_retrieve)
        # Shielded, so that a caller who goes away does not cancel the others' gather.
        done = await asyncio.shield(self._running)
        return done.snapshot, self._clock() - done.started

    async def _run(self) -> _Kept:
        started = self._clock()
        try:
            snapshot = await self._gather()
        except BaseException:
            self._kept = None
            raise
        finally:
            self._running = None
        done = _Kept(snapshot, started)
        self._kept = done if wholly_successful(snapshot) else None
        return done


def _retrieve(task: asyncio.Task[_Kept]) -> None:
    if not task.cancelled() and task.exception() is not None:
        _log.warning("a gather for the endpoint for repositories failed: %s", type(task.exception()).__name__)


def _failed(error: BaseException) -> JSONResponse:
    # The kind alone, here and in the log: the message has not passed the redaction a problem's detail passes.
    _log.warning("an endpoint's gather failed: %s", type(error).__name__)
    return JSONResponse(status_code=503, content={"error": "the gather failed", "kind": type(error).__name__})


def register(gather: Gather, gather_pull_requests: GatherPullRequests, zone: ZoneInfo) -> SharedGather:
    """Register the two endpoints on NiceGUI's app; idempotent, as the ops endpoints are."""
    for path in (REPOSITORIES_PATH, PULL_REQUESTS_PATH):
        app.remove_route(path)
    shared = SharedGather(gather)

    @app.get(REPOSITORIES_PATH, tags=["api"], response_model=None)
    async def repositories() -> Json:
        try:
            snapshot, age = await shared.get()
        except Exception as error:
            return _failed(error)
        return repositories_answer(snapshot, age, zone)

    @app.get(PULL_REQUESTS_PATH, tags=["api"], response_model=None)
    async def pull_requests() -> Json:
        started = time.monotonic()
        try:
            snapshot = await gather_pull_requests()
        except Exception as error:
            return _failed(error)
        return pull_requests_answer(snapshot, time.monotonic() - started, zone)

    return shared
