# SPDX-FileCopyrightText: 2026 Gary Frattarola <garyf@parkviewlab.ai>
#
# SPDX-License-Identifier: MIT OR Apache-2.0

"""One repository chosen by the address's fragment, for another program that keeps the page open.

A fragment of the form `#repo=<owner>/<name>` opens the detail, scrolls that repository's row into
view and marks it; a later change of the fragment does the same for another row without a reload,
since a change of fragment alone reloads nothing. The mark stays until another is chosen: the rows
are drawn afresh after every gather, so the script marks them again whenever the tables change.
The name is matched without regard to case, as GitHub matches it, and a fragment that names no row
marks none. All of this happens in the browser; the service is not told which row is chosen.

Every row of both tables carries its repository's `owner/name` in `data-repo`, which is what the
script matches; the detail's tab carries `DETAIL_TAB_CLASS`, which is what the script clicks. It
clicks only once the page's socket is connected, so that the service learns which tab is shown, as
it does when a person clicks; the tables are filled after that, and their filling runs the script.
"""

from __future__ import annotations

DETAIL_TAB_CLASS = "tab-detail"
DETAIL_VIEW_CLASS = "detail-view"
CHOSEN_CLASS = "chosen"
PREFIX = "#repo="

SCRIPT = f"""
(() => {{
  let chosen = null;
  let toOpen = false;
  let toScroll = false;
  const read = () => {{
    const fragment = window.location.hash;
    if (!fragment.startsWith("{PREFIX}")) return null;
    try {{ return decodeURIComponent(fragment.slice({len(PREFIX)})).toLowerCase(); }}
    catch {{ return null; }}
  }};
  const apply = () => {{
    for (const row of document.querySelectorAll("tr[data-repo]")) {{
      row.classList.toggle("{CHOSEN_CLASS}", row.dataset.repo.toLowerCase() === chosen);
    }}
    if (toOpen) {{
      const tab = document.querySelector(".{DETAIL_TAB_CLASS}");
      if (tab && window.socket && window.socket.connected) {{ toOpen = false; tab.click(); }}
    }}
    if (toScroll) {{
      const row = document.querySelector(".{DETAIL_VIEW_CLASS} tr.{CHOSEN_CLASS}");
      if (row && row.offsetParent !== null) {{
        toScroll = false;
        row.scrollIntoView({{ block: "center" }});
      }}
    }}
  }};
  const choose = () => {{
    chosen = read();
    toOpen = toScroll = chosen !== null;
    apply();
  }};
  window.addEventListener("hashchange", choose);
  document.addEventListener("DOMContentLoaded", () => {{
    new MutationObserver(apply).observe(document.body, {{ childList: true, subtree: true }});
    choose();
  }});
}})();
"""


def head_html() -> str:
    """The script, for the page head."""
    return f"<script>{SCRIPT}</script>"
