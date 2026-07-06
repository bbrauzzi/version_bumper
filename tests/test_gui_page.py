"""In-process render test for the NiceGUI page (executes ``_build_page``).

Uses NiceGUI's ``user`` fixture (no browser/selenium). The curl boot smoke test
only proves the server starts; this proves the page actually builds and the key
chrome renders without raising.
"""

from pathlib import Path

import pytest

pytest.importorskip("nicegui")

from nicegui import ui  # noqa: E402
from nicegui.testing import User  # noqa: E402

from version_bumper import gui  # noqa: E402

EXAMPLE = Path(__file__).resolve().parent.parent / "examples" / "platform"


def _register_page() -> None:
    @ui.page("/")
    def _page() -> None:
        gui._build_page(ui, EXAMPLE)


async def test_page_builds_and_shows_chrome(user: User) -> None:
    _register_page()
    await user.open("/")
    # Header + both panes + diff section render.
    await user.should_see("version-bumper")
    await user.should_see("Charts")
    await user.should_see("Configure")
    await user.should_see("Planned changes")


async def test_initial_scan_loads_example_charts(user: User) -> None:
    _register_page()
    await user.open("/")
    # The example umbrella has 6 charts; the status line reports the count.
    await user.should_see("Loaded 6 chart(s). Select to begin.")
