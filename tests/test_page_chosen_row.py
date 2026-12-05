# SPDX-FileCopyrightText: 2026 Gary Frattarola <garyf@parkviewlab.ai>
#
# SPDX-License-Identifier: MIT OR Apache-2.0

"""A row chosen by the address's fragment, `#repo=<owner>/<name>`.

The choosing is done by a script in the browser, which these tests do not run; they check what
the script relies on: every row of both tables carries its repository's `owner/name`, the detail's
tab and table carry the classes the script looks for, the page's head holds the script, and the
stylesheet marks a chosen row. The script itself was checked in a browser against
`tests/page_preview.py`: first load, a later change of the fragment, a Refresh, and a fragment
that names no row.
"""

from __future__ import annotations

import re

from nicegui import ui
from nicegui.testing import User

from hazel_tracking.ui import chosen_row, theme
from tests import page_scenarios as scenarios
from tests.page_fixtures import Plan, content_of, open_page

ROW_KEY = re.compile(r'<tr data-repo="([^"]+)"')


async def test_every_row_of_both_tables_carries_its_owner_and_name(user: User, page_plan: Plan) -> None:
    await open_page(user, page_plan)
    expected = sorted(f"ParkviewLab/{name}" for name in scenarios.LIVE_LIKE_NAMES)
    assert ROW_KEY.findall(content_of(user, "detail")) == expected
    assert ROW_KEY.findall(content_of(user, "overview")) == expected


async def test_the_detail_carries_the_classes_the_script_looks_for(user: User, page_plan: Plan) -> None:
    await open_page(user, page_plan)
    (detail,) = user.find(marker="detail").elements
    assert chosen_row.DETAIL_VIEW_CLASS in detail.classes
    tabs = [element for element in user.client.layout.descendants() if isinstance(element, ui.tab)]
    chosen = [tab for tab in tabs if chosen_row.DETAIL_TAB_CLASS in tab.classes]
    assert [tab.props["name"] for tab in chosen] == ["Detail"]


async def test_the_head_holds_the_script(user: User, page_plan: Plan) -> None:
    await open_page(user, page_plan)
    head = user.client.head_html
    assert chosen_row.head_html() in head
    assert 'addEventListener("hashchange"' in chosen_row.SCRIPT
    assert f'startsWith("{chosen_row.PREFIX}")' in chosen_row.SCRIPT


def test_a_chosen_row_is_marked_outside_the_three_colours() -> None:
    css = theme.stylesheet()
    assert "tr.chosen > td { background:var(--teal-deep); }" in css
    assert "tr.chosen > td:first-child { box-shadow:inset 3px 0 0 var(--teal); }" in css
