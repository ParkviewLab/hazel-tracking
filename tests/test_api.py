# SPDX-FileCopyrightText: 2026 Gary Frattarola <garyf@parkviewlab.ai>
#
# SPDX-License-Identifier: MIT OR Apache-2.0

"""The endpoints under `/api/v1`, against docs/endpoints.md: the three states of a fact,
the tokens, the shape of both answers, the age, the sharing of the full gather, the
status codes, and the token in no answer."""

from __future__ import annotations

import asyncio
import json
import logging
from collections.abc import Callable
from zoneinfo import ZoneInfo

import pytest
from fastapi.testclient import TestClient
from nicegui import app

from hazel_tracking import api
from hazel_tracking.app import default_http_client, install
from hazel_tracking.config import API_MAX_AGE_SECONDS, Config
from hazel_tracking.model import (
    NOT_GATHERED,
    CheckState,
    DevRelease,
    Gathered,
    PullRequestsSnapshot,
    PullRequestStatus,
    Readiness,
    ReleaseCondition,
    Snapshot,
)
from tests import page_scenarios as scenarios
from tests.gh_fakes import PACKAGES, FakeAnswer, FakeGitHub

ZONE = ZoneInfo("America/Los_Angeles")

# ---- the three states ---------------------------------------------------------------


def test_a_gathered_fact_carries_its_value() -> None:
    assert api.fact(Gathered(3)) == {"state": "gathered", "value": 3}


def test_a_fact_gathered_and_found_empty_carries_null_or_an_empty_value() -> None:
    assert api.fact(Gathered(None)) == {"state": "gathered", "value": None}
    assert api.fact(Gathered(()), list) == {"state": "gathered", "value": []}


def test_a_fact_not_gathered_carries_no_value_and_is_never_zeroed() -> None:
    assert api.fact(NOT_GATHERED) == {"state": "not_gathered"}


def _repository(name: str = "hazel-tracking", snapshot: Snapshot | None = None) -> dict:
    snap = snapshot or scenarios.live_like()
    repo = next(r for r in snap.repositories if r.name == scenarios.full(name))
    return api.repository(repo, ZONE)


def test_a_fact_that_does_not_apply_is_null() -> None:
    website = _repository("parkviewlab.ai")
    assert website["readiness"] is None
    lone = api.repository(scenarios.repository("solo", lone_trunk=True), ZONE)
    assert lone["unreleased"] is None
    assert lone["back_merge_pending"] is None
    assert lone["readiness"] is None
    assert lone["trunks"]["release"] is None


def test_a_repository_carries_every_fact_of_the_detail_and_the_overview_s_roll_up() -> None:
    body = _repository()
    assert set(body) == {
        "name",
        "url",
        "trunks",
        "last_push",
        "open_issues",
        "newest_tag",
        "newest_release",
        "dev_release",
        "unreleased",
        "readiness",
        "back_merge_pending",
        "checks",
        "working_branches",
        "pull_requests",
        "overview",
    }
    assert body["name"] == scenarios.full("hazel-tracking")
    assert body["url"] == f"https://github.com/{scenarios.full('hazel-tracking')}"
    assert set(body["overview"]) == {"final_version", "failing_trunks", "pull_requests_waiting", "waiting"}
    for key in ("last_push", "open_issues", "newest_tag", "newest_release", "dev_release"):
        assert body[key]["state"] in {"gathered", "not_gathered"}
    assert set(body["unreleased"]) == {"pull_requests", "documentation"}


def test_facts_not_gathered_in_a_repository_are_marked_and_count_as_waiting() -> None:
    timed_out = scenarios.timed_out()
    body = api.repository(timed_out.repositories[0], ZONE)
    for key in ("open_issues", "dev_release", "pull_requests", "working_branches"):
        assert body[key] == {"state": "not_gathered"}
    assert body["overview"]["waiting"] is True
    assert body["overview"]["pull_requests_waiting"] == {"state": "not_gathered"}


# ---- the tokens -----------------------------------------------------------------------


def test_every_enumeration_value_has_a_token() -> None:
    assert set(api.CHECK_STATE_TOKENS) == set(CheckState)
    assert set(api.PULL_REQUEST_STATUS_TOKENS) == set(PullRequestStatus)
    assert set(api.RELEASE_CONDITION_TOKENS) == set(ReleaseCondition)


@pytest.mark.parametrize(
    ("status", "token"),
    [
        (PullRequestStatus.DRAFT, "draft"),
        (PullRequestStatus.CONFLICTS, "conflicts"),
        (PullRequestStatus.CHECKS_FAILING, "checks_failing"),
        (PullRequestStatus.CHECKS_RUNNING, "checks_running"),
        (PullRequestStatus.BEHIND, "behind_base"),
        (PullRequestStatus.READY, "ready_to_merge"),
    ],
)
def test_a_pull_request_s_status_is_its_token(status: PullRequestStatus, token: str) -> None:
    pr = scenarios.pull_request("hazel-tracking", 7, status)
    assert api.pull_request(pr)["status"] == {"state": "gathered", "value": token}


def test_readiness_carries_ready_and_each_failing_condition_by_token() -> None:
    assert api.readiness(Readiness(failing=frozenset())) == {"ready": True, "failing": []}
    both = Readiness(
        failing=frozenset({ReleaseCondition.BACK_MERGE_PENDING, ReleaseCondition.NOTHING_TO_RELEASE})
    )
    assert api.readiness(both) == {"ready": False, "failing": ["nothing_to_release", "back_merge_pending"]}


def test_the_waiting_pull_requests_are_counted_by_token() -> None:
    counts = _repository()["overview"]["pull_requests_waiting"]
    assert counts["state"] == "gathered"
    assert set(counts["value"]) == {"ready_to_merge", "conflicts", "checks_failing", "behind_base"}


def test_a_dev_release_is_its_version() -> None:
    assert api.dev_release(DevRelease(version="0.1.1.dev301")) == {"version": "0.1.1.dev301"}


# ---- the two answers ----------------------------------------------------------------------


def test_the_repositories_answer_states_its_gather_and_its_age() -> None:
    snap = scenarios.live_like()
    body = api.repositories_answer(snap, 12.0, ZONE)
    assert set(body) == {
        "gathered_at",
        "age_seconds",
        "max_age_seconds",
        "duration_seconds",
        "completed",
        "sources",
        "archived",
        "rate_limit",
        "credential_expires_at",
        "problems",
        "repositories",
    }
    assert body["gathered_at"] == snap.began_at.astimezone(ZONE).isoformat()
    assert body["age_seconds"] == 12.0
    assert body["max_age_seconds"] == API_MAX_AGE_SECONDS
    assert body["archived"] == {"state": "gathered", "value": 2}
    assert body["rate_limit"]["remaining"] == 4832
    assert [r["name"] for r in body["repositories"]] == [r.name for r in snap.repositories]
    json.dumps(body)


def test_the_archived_count_is_not_gathered_where_the_list_did_not_arrive() -> None:
    body = api.repositories_answer(scenarios.no_repositories(), 0.0, ZONE)
    assert body["archived"] == {"state": "not_gathered"}
    assert body["repositories"] == []
    assert body["completed"] is False
    assert body["rate_limit"] is None
    assert body["problems"][0]["what"] == scenarios.OUTSTANDING.what


def test_problems_carry_what_why_and_each_call() -> None:
    body = api.repositories_answer(scenarios.failures(), 0.0, ZONE)
    first = body["problems"][0]
    assert set(first) == {"what", "why", "details"}
    assert all(set(d) == {"call", "status", "message"} for d in first["details"])


def test_the_pull_requests_answer_states_its_gather_and_each_pull_request() -> None:
    snap = scenarios.open_pull_requests()
    body = api.pull_requests_answer(snap, 0.7, ZONE)
    assert set(body) == {
        "gathered_at",
        "age_seconds",
        "duration_seconds",
        "completed",
        "rate_limit",
        "problems",
        "pull_requests",
    }
    listed = body["pull_requests"]["value"]
    assert len(listed) == len(scenarios.OPEN)
    assert set(listed[0]) == {"repository", "title", "number", "url", "status"}
    json.dumps(body)


def test_the_pull_requests_not_gathered_are_marked() -> None:
    body = api.pull_requests_answer(scenarios.pull_requests_not_gathered(), 7.0, ZONE)
    assert body["pull_requests"] == {"state": "not_gathered"}
    assert body["problems"]


# ---- the shared full gather -----------------------------------------------------------------


class Clock:
    def __init__(self) -> None:
        self.now = 1000.0

    def __call__(self) -> float:
        return self.now


def _counting(results: list[Snapshot]) -> tuple[Callable[[], object], list[int]]:
    calls = [0]

    async def gather() -> Snapshot:
        calls[0] += 1
        await asyncio.sleep(0)
        return results[min(calls[0], len(results)) - 1]

    return gather, calls


async def test_a_wholly_successful_gather_is_shared_until_it_is_too_old() -> None:
    clock = Clock()
    gather, calls = _counting([scenarios.live_like()])
    shared = api.SharedGather(gather, clock=clock)  # type: ignore[arg-type]
    _, age = await shared.get()
    assert (calls[0], age) == (1, 0.0)
    clock.now += API_MAX_AGE_SECONDS - 1
    _, age = await shared.get()
    assert (calls[0], age) == (1, API_MAX_AGE_SECONDS - 1)
    clock.now += 1
    _, age = await shared.get()
    assert (calls[0], age) == (2, 0.0)


@pytest.mark.parametrize("partial", [scenarios.failures(), scenarios.timed_out()])
async def test_a_gather_not_wholly_successful_is_not_shared_and_not_replaced(partial: Snapshot) -> None:
    clock = Clock()
    good = scenarios.live_like()
    gather, calls = _counting([good, partial, partial])
    shared = api.SharedGather(gather, clock=clock)  # type: ignore[arg-type]
    await shared.get()
    clock.now += API_MAX_AGE_SECONDS
    answered, _ = await shared.get()
    assert answered is partial
    answered, _ = await shared.get()
    assert calls[0] == 3
    assert answered is partial


async def test_requests_during_a_gather_share_it() -> None:
    release = asyncio.Event()
    calls = [0]

    async def gather() -> Snapshot:
        calls[0] += 1
        await release.wait()
        return scenarios.live_like()

    shared = api.SharedGather(gather)
    waiting = [asyncio.ensure_future(shared.get()) for _ in range(5)]
    await asyncio.sleep(0)
    release.set()
    answers = await asyncio.gather(*waiting)
    assert calls[0] == 1
    assert len({id(snap) for snap, _ in answers}) == 1


async def test_a_gather_that_raises_reaches_every_caller_and_keeps_nothing() -> None:
    calls = [0]

    async def gather() -> Snapshot:
        calls[0] += 1
        if calls[0] == 1:
            raise RuntimeError("boom")
        return scenarios.live_like()

    shared = api.SharedGather(gather)
    with pytest.raises(RuntimeError):
        await shared.get()
    await shared.get()
    assert calls[0] == 2


# ---- over HTTP ---------------------------------------------------------------------------------


def _client(
    app_config: Config,
    *,
    snapshot: Callable[[], Snapshot] = scenarios.live_like,
    pull_requests: Callable[[], PullRequestsSnapshot] = scenarios.open_pull_requests,
) -> tuple[TestClient, list[int], list[int]]:
    full_calls, pr_calls = [0], [0]

    async def gather() -> Snapshot:
        full_calls[0] += 1
        return snapshot()

    async def gather_pull_requests() -> PullRequestsSnapshot:
        pr_calls[0] += 1
        return pull_requests()

    install(app_config, gather=gather, gather_pull_requests=gather_pull_requests)
    return TestClient(app, base_url="http://localhost"), full_calls, pr_calls


def test_the_repositories_endpoint_answers_and_shares_its_gather(app_config: Config) -> None:
    client, full_calls, _ = _client(app_config)
    first = client.get(api.REPOSITORIES_PATH)
    second = client.get(api.REPOSITORIES_PATH)
    assert first.status_code == second.status_code == 200
    assert first.headers["content-type"].startswith("application/json")
    assert full_calls[0] == 1
    assert second.json()["gathered_at"] == first.json()["gathered_at"]
    assert second.json()["age_seconds"] >= first.json()["age_seconds"]


def test_the_pull_requests_endpoint_gathers_on_every_request(app_config: Config) -> None:
    client, _, pr_calls = _client(app_config)
    for _ in range(3):
        assert client.get(api.PULL_REQUESTS_PATH).status_code == 200
    assert pr_calls[0] == 3


def test_a_partial_gather_is_answered_with_200(app_config: Config) -> None:
    client, _, _ = _client(
        app_config, snapshot=scenarios.timed_out, pull_requests=scenarios.pull_requests_not_gathered
    )
    assert client.get(api.REPOSITORIES_PATH).status_code == 200
    assert client.get(api.PULL_REQUESTS_PATH).json()["pull_requests"] == {"state": "not_gathered"}


def test_a_gather_that_raises_is_answered_with_503_naming_only_its_kind(
    app_config: Config, sentinel_token: str
) -> None:
    def boom() -> Snapshot:
        raise ValueError(f"leaked {sentinel_token}")

    client, _, _ = _client(app_config, snapshot=boom, pull_requests=boom)  # type: ignore[arg-type]
    for path in (api.REPOSITORIES_PATH, api.PULL_REQUESTS_PATH):
        resp = client.get(path)
        assert resp.status_code == 503
        assert resp.json() == {"error": "the gather failed", "kind": "ValueError"}
        assert sentinel_token not in resp.text


def test_the_endpoints_answer_get_alone(app_config: Config) -> None:
    client, _, _ = _client(app_config)
    for path in (api.REPOSITORIES_PATH, api.PULL_REQUESTS_PATH):
        assert client.post(path).status_code == 405
        assert "access-control-allow-origin" not in client.get(path).headers


def test_the_endpoints_read_the_fake_github_and_carry_no_token(
    gh_config: Config, gh_github: FakeGitHub, sentinel_token: str, caplog: pytest.LogCaptureFixture
) -> None:
    """Through the gathering, GitHub echoing the token in its own messages."""
    gh_github.failures[PACKAGES] = FakeAnswer(
        status=403, payload={"message": f"the token {sentinel_token} is not allowed"}
    )
    install(
        gh_config, http_client_factory=lambda: default_http_client(gh_config, transport=gh_github.transport())
    )
    client = TestClient(app, base_url="http://localhost")
    with caplog.at_level(logging.DEBUG):
        repos = client.get(api.REPOSITORIES_PATH)
        prs = client.get(api.PULL_REQUESTS_PATH)
    assert repos.status_code == prs.status_code == 200
    body = repos.json()
    assert body["repositories"]
    assert body["problems"]
    assert all(r["open_issues"]["state"] == "gathered" for r in body["repositories"])
    assert all(r["dev_release"] == {"state": "not_gathered"} for r in body["repositories"])
    assert prs.json()["pull_requests"]["state"] == "gathered"
    assert sentinel_token not in repos.text + prs.text
    assert all(sentinel_token not in record.getMessage() for record in caplog.records)


# ---- times, in the lab's zone ----------------------------------------------------------------------


def test_every_time_is_given_in_the_lab_s_zone() -> None:
    body = api.repositories_answer(scenarios.live_like(), 0.0, ZONE)
    times = [
        body["gathered_at"],
        body["rate_limit"]["resets_at"],
        body["credential_expires_at"],
        *[r["last_push"]["value"] for r in body["repositories"] if r["last_push"]["value"]],
    ]
    assert times
    assert all(t.endswith(("-07:00", "-08:00")) for t in times)
    prs = api.pull_requests_answer(scenarios.open_pull_requests(), 0.0, ZONE)
    assert prs["gathered_at"].endswith(("-07:00", "-08:00"))


def test_a_repository_whose_default_branch_could_not_be_read_has_an_empty_integration_trunk() -> None:
    body = api.repository(scenarios.repository("unread", no_default_branch=True), ZONE)
    assert body["trunks"] == {"integration": "", "release": None}


# ---- the shared gather, its callers and its failures ----------------------------------------------


async def test_a_failure_reaches_every_waiting_caller_from_one_gather() -> None:
    release = asyncio.Event()
    calls = [0]

    async def gather() -> Snapshot:
        calls[0] += 1
        await release.wait()
        raise RuntimeError("from a source")

    shared = api.SharedGather(gather)
    waiting = [asyncio.ensure_future(shared.get()) for _ in range(3)]
    await asyncio.sleep(0)
    release.set()
    results = await asyncio.gather(*waiting, return_exceptions=True)
    assert calls[0] == 1
    assert all(isinstance(r, RuntimeError) for r in results)


async def test_a_caller_that_goes_away_leaves_the_gather_to_the_others() -> None:
    release = asyncio.Event()

    async def gather() -> Snapshot:
        await release.wait()
        return scenarios.live_like()

    shared = api.SharedGather(gather)
    leaving = asyncio.ensure_future(shared.get())
    staying = asyncio.ensure_future(shared.get())
    await asyncio.sleep(0)
    leaving.cancel()
    release.set()
    snapshot, _ = await staying
    assert snapshot.repositories


async def test_a_failure_nobody_awaits_is_logged_by_its_kind_alone(caplog: pytest.LogCaptureFixture) -> None:
    release = asyncio.Event()

    async def gather() -> Snapshot:
        await release.wait()
        raise RuntimeError("message-from-a-source")

    shared = api.SharedGather(gather)
    leaving = asyncio.ensure_future(shared.get())
    await asyncio.sleep(0)
    leaving.cancel()
    with caplog.at_level(logging.DEBUG):
        release.set()
        for _ in range(5):
            await asyncio.sleep(0)
    assert all("message-from-a-source" not in record.getMessage() for record in caplog.records)
    assert any("RuntimeError" in record.getMessage() for record in caplog.records)


async def test_a_stale_result_is_not_answered_while_its_replacement_runs() -> None:
    clock = Clock()
    release = asyncio.Event()
    old, new = scenarios.live_like(), scenarios.expiring_soon()
    results = iter([old, new])

    async def gather() -> Snapshot:
        result = next(results)
        if result is new:
            await release.wait()
        return result

    shared = api.SharedGather(gather, clock=clock)
    await shared.get()
    clock.now += API_MAX_AGE_SECONDS
    pending = asyncio.ensure_future(shared.get())
    await asyncio.sleep(0)
    assert not pending.done()
    release.set()
    answered, _ = await pending
    assert answered is new
