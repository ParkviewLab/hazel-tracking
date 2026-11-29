<!--
SPDX-FileCopyrightText: 2026 Gary Frattarola <garyf@parkviewlab.ai>

SPDX-License-Identifier: MIT OR Apache-2.0
-->

# In-flight ideas

Scratchpad for ideas under consideration: questions, not commitments (see the handbook's [`documentation.md`](https://github.com/ParkviewLab/handbook/blob/main/docs/documentation.md)). Do not act on an entry silently. A decision, once made, is recorded in [`decisions.md`](decisions.md), and a closed entry is removed from here.

## Open

### Installer dev builds

Dev releases are read from GHCR alone ([`what-it-shows.md`](what-it-shows.md#dev), R9). An Electron app's dev build keeps its installers as the artefacts of a dev workflow's run, in the `installers` job that conception-space and pensa-grex carry; neither had run it by 3 October 2026. Whether to read such builds (the workflow's latest successful run, the version at that commit, and the artefacts, marked when they have expired) once one is cut.

### Dev releases published only to TestPyPI or npm

The page reads GitHub alone, so a dev release published only to TestPyPI or npm is not read ([`what-it-shows.md`](what-it-shows.md#dev), R9); none existed on 18 September 2026. Whether to read such releases once a repository publishes one.

### Repositories shown in the Atlas's groupings

The Atlas generator, a proposal in BookStack (the book "Atlas generator"), groups repositories into the projects they form, a repository belonging to more than one group where it does. The northstar's first intent rules that, once the groupings exist, the overview gives one screen per grouping, so that each fits the window however many repositories the organisation has; the detail keeps every repository in one table. Still open: how the groupings are shown (a tab each beside an overview of every repository, or another form), what a repository in two groupings shows, and how the Dashboard reads the groupings, which the Atlas generator's proposal does not yet provide for.

### Local work GitHub cannot see

Once a development machine is a source: unpushed commits, worktrees left after their branch merged, a trunk worktree with uncommitted changes, and a branch with no remote, each among what waits on the reader in the overview. These are the "local anomalies" of the Dashboard book in BookStack.

### The deployed version beside the released one

Once the lab's services are a source: for each service, the version its running stack carries beside the newest release, and a mark in the overview when the stack is behind, since a release of a deployed service ends with its deployment.

### Each source's age

Once there is more than one source, each gathered at its own moment, one age for the page is no longer true: each source's facts carry their own "as of" on the overview, and its own age in the chrome or in its detail tab. The endpoints under `/api/v1` bear on it: each answer carries one `gathered_at` and one `age_seconds`, and `v1` promises that no field changes its meaning ([`endpoints.md`](endpoints.md#the-form-of-an-answer)), so a source's own age needs new fields beside them, such as an age for each source with `gathered_at` the oldest, or a `v2` that moves the age into each source.

### A client that reads too often

The endpoints answer any program on the development network, with no login ([`endpoints.md`](endpoints.md)). `/api/v1/pull-requests` gathers on every request, at about 1 point, and `/api/v1/repositories` gathers afresh on every request while its gathers are not wholly successful, at tens of points; a program that read either many times a minute would spend the token's hourly budget, which the open page shares, and the page would then show what it could not gather. The fourth intent, "Safe to leave open", promises the page can be left open; whether that asks for a limit on how often the endpoints gather (a shortest interval between gathers, the pull requests shared for a few seconds, or a refusal with `429` beyond a rate) is open. No client read often enough to matter when it was raised, on 29 November 2026.

### The later phases

This version shows only what GitHub supplies for the organisation's repositories. The later phases, which would add BookStack's tangents and proposals, the lab's services, the development server's info service, the storage server and the development machines, and the phase in which `garycoding/Development-Lab` joins, are a proposal in BookStack, in the book "The Dashboard". Their order is not ruled.
