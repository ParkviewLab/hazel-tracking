<!--
SPDX-FileCopyrightText: 2026 Gary Frattarola <garyf@parkviewlab.ai>

SPDX-License-Identifier: MIT OR Apache-2.0
-->

# hazel-tracking: the endpoints for other programs

This is the specification of the two endpoints through which hazel-tracking gives what its views show to the lab's other programs, and the repository's authority for them, as [`what-it-shows.md`](what-it-shows.md) is for the page: an unintended disagreement between it and the code is a defect in the code, and a change to an answer amends this document in the same pull request. The intent they serve is the northstar's fifth, "One figure everywhere" ([`northstar.md`](northstar.md)); the rulings behind them, of 29 November 2026, are in [`decisions.md`](decisions.md). Every fact is the page's own, gathered and derived by the rules `what-it-shows.md` gives, and this document names those rules rather than restating them.

## The endpoints

| Endpoint | What it gives | How it gathers |
|---|---|---|
| `GET /api/v1/repositories` | every repository of the organisation with every fact of the detail tab and the overview's roll-up | from the last full gather while that gather is wholly successful and younger than 5 minutes; otherwise a full gather afresh |
| `GET /api/v1/pull-requests` | every open pull request of the pull-requests tab | a gather of the open pull requests on every request |

Both are served on port 35850 beside the page, on the development network alone, with plain HTTP and no login, as the page is. They answer `GET` alone; they write to no source, keep nothing on disk and send no CORS header, since their clients are programs and not pages of another origin. They carry exactly what the page shows, the token's expiry included, and nothing the page does not show, so no answer holds a token or any other secret. `/health` and `/admin/version` are outside `/api/v1` and are described in the [README](../README.md#endpoints).

A program that shows the page itself, rather than reading an answer, can point it at one repository with the fragment `#repo=<owner>/<name>` (for example `http://trixie.local:35850/#repo=ParkviewLab/luxprax`): the page switches to the detail, scrolls that row into view and marks it, without a reload. The fragment is the page's, not an endpoint's, and is specified in [`what-it-shows.md`](what-it-shows.md#a-row-chosen-by-the-address).

## When the endpoints gather

`/api/v1/pull-requests` runs the gather the pull-requests tab's own Refresh runs, one search, on every request; it touches neither the page's gathers nor the other endpoint's.

`/api/v1/repositories` runs the full gather the page runs, but shares its result. It answers with the last full gather it ran while that gather was wholly successful (complete within the wait, and no problem reported, as "When the page gathers" defines it) and began less than 300 seconds ago. Otherwise it starts a full gather, and every request that arrives while that gather runs waits for it and is answered with it, so that no two gathers of the endpoint run at once. A gather that is not wholly successful is answered to the requests that waited for it and kept for no other: the next request gathers afresh. No earlier result is ever answered in place of a later one, as R11 rules for the page: an answer is always the newest gather the endpoint has run, or a fresh one.

The result is held in memory alone, for at most 300 seconds' use. The page's own gathers are separate: an open page gathers as it always has, and neither shares its result with the endpoint. The 300 seconds are a ruled constant, `API_MAX_AGE_SECONDS` in `config.py`, not a setting.

## The form of an answer

Every answer is a JSON object with snake_case keys, nested as the page's contract (`model.py`) is.

- Times are ISO 8601 with their offset, in the lab's time zone (`TZ`), such as `2026-11-29T02:30:27-08:00`.
- Ages and durations are seconds, as numbers.
- Every list is in the page's order: the repositories by name, the pull requests by repository and number, a repository's checks the release trunk first.
- Each enumeration is a fixed token, listed under "The tokens" below beside the page's words, so that a change of wording on the page changes no answer.

The version is in the path. Within `v1` a field may be added, and none is removed or changes its meaning; a change that would do either is `v2`, served beside `v1` until `v1`'s clients have moved.

### A fact, in three states

Every fact is carried in one of three states, and no state is ever written as another:

| State | In the answer | A client shows |
|---|---|---|
| Gathered | `{"state": "gathered", "value": …}` | the value |
| Not gathered | `{"state": "not_gathered"}` | that the fact is not current |
| Not applicable | `null` in place of the fact | nothing: the fact does not exist for this repository |

A gathered value may itself be empty: `{"state": "gathered", "value": null}` (no Release, no dev release newer than the final release) or an empty list (no working branch) means gathered and found none, which the page shows as "none" in ordinary type. A fact not gathered carries no value and is never zeroed: where the page shows a greyed 0, the endpoint carries `not_gathered`, so that no client can take a fact it lacks for a true count. A fact that does not apply, given the repository's trunks (R1), is `null`: `unreleased` and `back_merge_pending` where the default branch is the only trunk, and `readiness` except where the trunks are `main` and `develop`. The answer's `problems` say why each fact not gathered is missing, in the words of the status bar's dialog.

### The age of an answer

| Field | Meaning |
|---|---|
| `gathered_at` | when the gather began, as the chrome's clock counts it |
| `age_seconds` | how old the gather is at the moment of the answer, by the service's own clock, so that a client need not trust its own clock to agree with the service's |
| `max_age_seconds` | `/api/v1/repositories` alone: 300, the limit it works to |

### Status codes

Every answer to a gather that returned is `200`, a partial gather's and a gather cut short by the wait included: what could not be gathered is stated in the answer, never by the code. `503` is answered only where the gather raised before it returned anything, with `{"error": "the gather failed", "kind": "<the kind of the error>"}` and never the error's message, which has not passed the redaction a problem's detail passes. A method other than `GET` is `405`.

## `GET /api/v1/repositories`

| Field | Meaning |
|---|---|
| `gathered_at`, `age_seconds`, `max_age_seconds` | the age, above |
| `duration_seconds` | how long the gather took |
| `completed` | whether it completed within the wait (D7) |
| `sources` | the sources asked, in the page's words: `["GitHub"]` |
| `archived` | a fact: how many archived repositories were left out; `not_gathered` where the list of repositories did not arrive |
| `rate_limit` | `{remaining, resets_at}`, GraphQL's budget as the gather's last answer reported it (R17), or `null` where no answer reported it |
| `credential_expires_at` | when the GitHub token expires, as GitHub's answers report it, or `null` where none did |
| `problems` | every problem, each `{what, why, details}`, `details` a list of `{call, status, message}`, as the status bar's dialog lists them |
| `repositories` | every repository whose name arrived, by name, each as below; empty where the list did not arrive (R11) |

Each repository:

| Field | Kind | Meaning, with the rule that gives it |
|---|---|---|
| `name` | text | `owner/name` |
| `url` | text | its address on GitHub |
| `trunks` | `{integration, release}` | the trunks (R1); `release` is `null` where the default branch is the only trunk, and `integration` is empty where the default branch could not be read (R18) |
| `last_push` | fact: time or `null` | the last push to any branch |
| `open_issues` | fact: count | the open issues, issues alone |
| `newest_tag` | fact: text or `null` | the newest version tag by version (R3) |
| `newest_release` | fact: text or `null` | the tag of the newest Release (R3) |
| `dev_release` | fact: `{version}` or `null` | the newest dev release, only where newer than the final release (R3, R9, R16) |
| `unreleased` | `{pull_requests, documentation}` or `null` | `pull_requests`, a fact: the count of unreleased merged pull requests, back-merges left out; `documentation`, a fact: whether any of them changes `docs/` or `site/` (R5) |
| `readiness` | fact: `{ready, failing}`, or `null` | ready to cut a release; `failing` lists the token of each condition that fails (R6, R14) |
| `back_merge_pending` | fact: yes or no, or `null` | the release trunk holds commits the integration trunk lacks |
| `checks` | list of `{trunk, state}` | each trunk's checks, `state` a fact holding a check token (R2, R15) |
| `working_branches` | fact: list of `{name, behind, pull_request}` | each working branch; `behind`, a fact: the commits on the default branch it lacks; `pull_request`, a fact: `{number, url}` of the pull request open from it, or `null` |
| `pull_requests` | fact: list of `{number, url, status}` | every open pull request of the repository, `status` a fact holding a status token (R4) |
| `overview` | as below | the overview's roll-up |

The overview's roll-up, derived as the overview derives it, with no gather of its own:

| Field | Meaning |
|---|---|
| `final_version` | a fact: the higher by version of the newest tag and the newest Release (R3) |
| `failing_trunks` | a fact: the names of the trunks whose checks fail |
| `pull_requests_waiting` | a fact: the open pull requests counted by each status that calls for the reader, `{ready_to_merge, conflicts, checks_failing, behind_base}`, zeros included; `not_gathered` where the repository's list of open pull requests, or any one's status, was not gathered |
| `waiting` | `true` where anything waits on the reader, as [the overview](what-it-shows.md#the-overview) rules it: a release ready to cut, a pending back-merge, a trunk whose checks fail, a pull request in a status that calls for the reader, or an open issue; or where any of the facts that decide those was not gathered (`final_version`, `dev_release`, `failing_trunks`, `pull_requests_waiting`, `open_issues`, `readiness`, `back_merge_pending`) |

A repository's `pull_requests` are every open pull request of the repository, as the detail tab lists them. The open pull requests of the pull-requests tab, into the integration trunk alone and without the back-merges, are those of `/api/v1/pull-requests`.

## `GET /api/v1/pull-requests`

| Field | Meaning |
|---|---|
| `gathered_at`, `age_seconds` | the age, above; the gather runs for the request, so the age is about its duration |
| `duration_seconds`, `completed`, `rate_limit`, `problems` | as for repositories |
| `pull_requests` | a fact: the list of the pull-requests tab, each `{repository, title, number, url, status}`, `status` a fact holding a status token; `not_gathered` where the search did not answer |

The list is every open pull request into a repository's integration trunk across the organisation, Dependabot's included, except those from `back-merge-` branches, by repository and number, as "The pull requests" in [`what-it-shows.md`](what-it-shows.md#the-pull-requests) rules it.

## The tokens

| Kind | Token | The page's words |
|---|---|---|
| a trunk's checks | `passing`, `failing`, `running`, `none` | passing, failing, running, none |
| a pull request's status | `draft` | draft |
| | `conflicts` | conflicts |
| | `checks_failing` | checks failing |
| | `checks_running` | checks running |
| | `behind_base` | behind its base |
| | `ready_to_merge` | ready to merge |
| a condition of readiness that fails | `nothing_to_release` | nothing to release |
| | `checks_failing_on_develop` | checks failing on develop |
| | `back_merge_pending` | back-merge pending |

## An example

A repository's answer, shortened to one repository, from the test scenarios, with `TZ` set to `America/Los_Angeles`:

```json
{
  "gathered_at": "2026-10-03T06:03:12-07:00",
  "age_seconds": 42.0,
  "max_age_seconds": 300.0,
  "duration_seconds": 3.1,
  "completed": true,
  "sources": ["GitHub"],
  "archived": {"state": "gathered", "value": 2},
  "rate_limit": {"remaining": 4832, "resets_at": "2026-10-03T06:47:12-07:00"},
  "credential_expires_at": "2027-09-18T06:03:12-07:00",
  "problems": [],
  "repositories": [
    {
      "name": "ParkviewLab/conception-space",
      "url": "https://github.com/ParkviewLab/conception-space",
      "trunks": {"integration": "develop", "release": "main"},
      "last_push": {"state": "gathered", "value": "2026-10-03T05:21:12-07:00"},
      "open_issues": {"state": "gathered", "value": 2},
      "newest_tag": {"state": "gathered", "value": "v0.8.9"},
      "newest_release": {"state": "gathered", "value": "v0.8.9"},
      "dev_release": {"state": "gathered", "value": null},
      "unreleased": {
        "pull_requests": {"state": "gathered", "value": 3},
        "documentation": {"state": "gathered", "value": true}
      },
      "readiness": {"state": "gathered", "value": {"ready": true, "failing": []}},
      "back_merge_pending": {"state": "gathered", "value": false},
      "checks": [
        {"trunk": "main", "state": {"state": "gathered", "value": "passing"}},
        {"trunk": "develop", "state": {"state": "gathered", "value": "passing"}}
      ],
      "working_branches": {"state": "gathered", "value": [
        {"name": "feature-atlas", "behind": {"state": "gathered", "value": 2},
         "pull_request": {"state": "gathered", "value": {"number": 61, "url": "https://github.com/ParkviewLab/conception-space/pull/61"}}}
      ]},
      "pull_requests": {"state": "gathered", "value": [
        {"number": 61, "url": "https://github.com/ParkviewLab/conception-space/pull/61",
         "status": {"state": "gathered", "value": "ready_to_merge"}}
      ]},
      "overview": {
        "final_version": {"state": "gathered", "value": "v0.8.9"},
        "failing_trunks": {"state": "gathered", "value": []},
        "pull_requests_waiting": {"state": "gathered", "value":
          {"ready_to_merge": 1, "conflicts": 0, "checks_failing": 0, "behind_base": 0}},
        "waiting": true
      }
    }
  ]
}
```

The same repository after a gather cut short by the wait carries `"open_issues": {"state": "not_gathered"}`, and `"completed": false` with a problem naming each call still outstanding.

---
<sub>© 2026 Gary Frattarola · Licensed under [MIT](../LICENSE-MIT) OR [Apache-2.0](../LICENSE-APACHE) · part of [ParkviewLab](https://github.com/ParkviewLab)</sub>
