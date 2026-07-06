"""GUI mode — a NiceGUI front-end over the same core the CLI uses.

The UI is a thin presentation layer; all version logic lives in
``discovery``/``editor``/``versioning``. The non-UI glue (:func:`plan_selection`)
is kept import-clean (no NiceGUI) so it can be unit-tested without a browser.
"""

from __future__ import annotations

from pathlib import Path
from typing import Optional

import typer

from version_bumper import discovery, editor
from version_bumper.editor import (
    FIELD_APP_VERSION,
    FIELD_DEPENDENCY,
    FIELD_VERSION,
    FieldChange,
)
from version_bumper.models import Chart
from version_bumper.versioning import VersionError, validate


# --------------------------------------------------------------------------- #
# Pure, testable glue (no NiceGUI import required to call this).
# --------------------------------------------------------------------------- #
def plan_selection(
    charts: list[Chart],
    *,
    selected_ids: list[str],
    fields: list[str],
    dep_names_by_chart: dict[str, list[str]] | None = None,
    new_version: str | None = None,
    bump_part: str | None = None,
) -> list[FieldChange]:
    """Map a GUI selection onto :func:`editor.plan_changes`, per chart.

    Charts are identified by their unique ``display_name``. An explicit
    ``new_version`` applied across several selected charts is exactly the CLI's
    "same version on all" behaviour. Raises ``VersionError`` on bad input
    (invalid SemVer, third-party dependency, unknown dep), surfaced by the UI.
    """
    dep_names_by_chart = dep_names_by_chart or {}
    by_id = {c.display_name: c for c in charts}

    changes: list[FieldChange] = []
    for cid in selected_ids:
        chart = by_id.get(cid)
        if chart is None:
            continue
        changes.extend(
            editor.plan_changes(
                chart,
                fields=fields,
                dep_names=dep_names_by_chart.get(cid, []),
                new_version=new_version,
                bump_part=bump_part,
            )
        )
    return changes


def _tree_nodes(charts: list[Chart]) -> list[dict]:
    """Build NiceGUI ``ui.tree`` nodes (id/label/children) from chart roots."""
    nodes = []
    for chart in charts:
        nodes.append(
            {
                "id": chart.display_name,
                "label": f"{chart.name}  ·  v{chart.version or '?'}",
                "children": _tree_nodes(chart.subcharts),
            }
        )
    return nodes


def _live_valid(value: str) -> bool:
    """Validation predicate for the version field (empty == not-yet-invalid)."""
    if not value:
        return True
    try:
        validate(value)
        return True
    except VersionError:
        return False


# --------------------------------------------------------------------------- #
# NiceGUI page (imported lazily so the core CLI never requires NiceGUI).
# --------------------------------------------------------------------------- #
def _build_page(ui, initial_path: Path) -> None:
    state = {
        "root": str(initial_path),
        "charts": [],          # list[Chart]
        "selected": set(),     # set[str] display_name
        "fields": {FIELD_VERSION: True, FIELD_APP_VERSION: False, FIELD_DEPENDENCY: False},
        "deps": {},            # display_name -> set[str] dep names
        "mode": "explicit",    # 'explicit' | 'bump'
        "version": "",
        "bump": "patch",
    }

    # Helm-navy brand accent + system-following dark mode.
    ui.colors(primary="#0F1689")
    dark = ui.dark_mode()  # value=None -> follow the OS preference

    def toggle_dark() -> None:
        # auto/light -> dark -> light, keeping the toggle icon in sync.
        if dark.value:
            dark.disable()
            dark_btn.props("icon=dark_mode")
        else:
            dark.enable()
            dark_btn.props("icon=light_mode")

    # --- header -------------------------------------------------------------
    with ui.header(elevated=True).classes("items-center gap-3 px-4 py-2"):
        ui.icon("anchor", size="28px")
        ui.label("version-bumper").classes("text-xl font-bold")
        ui.space()
        path_input = (
            ui.input(placeholder="Project folder", value=state["root"])
            .props("dark dense outlined clearable")
            .classes("w-96")
        )
        ui.button(icon="search", on_click=lambda: scan()).props(
            "color=white text-color=primary unelevated"
        ).tooltip("Scan folder")
        dark_btn = (
            ui.button(icon="dark_mode", on_click=toggle_dark)
            .props("flat color=white round")
            .tooltip("Toggle light / dark")
        )

    # --- main: two panes ----------------------------------------------------
    with ui.row().classes("w-full items-stretch gap-4 p-4 no-wrap"):
        # Left: charts tree
        with ui.card().classes("grow min-w-0"):
            with ui.row().classes("items-center gap-2"):
                ui.icon("account_tree").classes("text-primary")
                ui.label("Charts").classes("text-lg font-medium")
                count_badge = ui.badge("0").props("color=primary")
            ui.separator()
            charts_scroll = ui.scroll_area().classes("w-full").style("height: 62vh")

        # Right: configuration
        with ui.card().classes("w-96 shrink-0"):
            with ui.row().classes("items-center gap-2"):
                ui.icon("tune").classes("text-primary")
                ui.label("Configure").classes("text-lg font-medium")
            ui.separator()

            ui.label("Fields to update").classes("text-sm text-grey-7 mt-1")
            ui.checkbox(
                "Chart version", value=True,
                on_change=lambda e: set_field(FIELD_VERSION, e.value),
            )
            ui.checkbox(
                "appVersion",
                on_change=lambda e: set_field(FIELD_APP_VERSION, e.value),
            )
            ui.checkbox(
                "Local dependency versions",
                on_change=lambda e: set_field(FIELD_DEPENDENCY, e.value),
            )

            deps_box = ui.column().classes("w-full gap-0 pl-6")

            ui.separator().classes("my-2")
            ui.label("New version").classes("text-sm text-grey-7")
            ui.radio(
                {"explicit": "Set explicit version", "bump": "Bump"},
                value="explicit",
                on_change=lambda e: set_mode(e.value),
            ).props("inline dense")
            version_input = (
                ui.input(
                    "Version", placeholder="e.g. 2.0.0",
                    validation={"Invalid SemVer": _live_valid},
                    on_change=lambda e: state.update(version=e.value),
                )
                .props("outlined dense")
                .classes("w-full")
            )
            version_input.tooltip("Applied to every selected chart")
            bump_radio = ui.radio(
                {"major": "major", "minor": "minor", "patch": "patch"}, value="patch",
                on_change=lambda e: state.update(bump=e.value),
            ).props("inline dense")

            def sync_mode_widgets() -> None:
                version_input.set_visibility(state["mode"] == "explicit")
                bump_radio.set_visibility(state["mode"] == "bump")

            sync_mode_widgets()

    # --- diff (full width) --------------------------------------------------
    with ui.card().classes("w-full mx-4 mb-24"):
        with ui.row().classes("items-center gap-2"):
            ui.icon("difference").classes("text-primary")
            ui.label("Planned changes").classes("text-lg font-medium")
        ui.separator()
        diff_box = ui.column().classes("w-full gap-1")

    # --- sticky footer ------------------------------------------------------
    with ui.footer(elevated=True).classes("items-center gap-3 px-4 py-2"):
        status = ui.label("Select charts to begin.").classes("text-sm")
        ui.space()
        ui.button("Preview", icon="visibility", on_click=lambda: preview()).props(
            "outline color=white"
        )
        ui.button("Apply", icon="save", on_click=lambda: apply()).props(
            "color=white text-color=primary unelevated"
        )

    # --- behaviour ----------------------------------------------------------
    def set_status(message: str, *, error: bool = False) -> None:
        status.text = message
        status.classes(replace="text-sm " + ("text-red-3" if error else ""))

    def scan() -> None:
        state["root"] = path_input.value or "."
        try:
            state["charts"] = discovery.discover_charts(Path(state["root"]))
        except (FileNotFoundError, NotADirectoryError):
            state["charts"] = []
        state["selected"].clear()
        state["deps"].clear()
        if not state["charts"]:
            ui.notify(f"No Helm charts found under {state['root']}", type="warning")
            set_status("No charts found.", error=True)
        else:
            set_status(f"Loaded {len(state['charts'])} chart(s). Select to begin.")
        count_badge.text = str(len(state["charts"]))
        render_tree()
        render_deps()
        diff_box.clear()

    def set_field(field: str, value: bool) -> None:
        state["fields"][field] = bool(value)
        render_deps()

    def set_mode(value: str) -> None:
        state["mode"] = value
        sync_mode_widgets()

    def on_tick(ticked_ids: list[str]) -> None:
        state["selected"] = set(ticked_ids)
        # drop dep choices for charts no longer selected
        for cid in list(state["deps"]):
            if cid not in state["selected"]:
                state["deps"].pop(cid, None)
        render_deps()
        n = len(state["selected"])
        set_status(f"{n} chart(s) selected." if n else "Select charts to begin.")

    def toggle_dep(cid: str, dep: str, value: bool) -> None:
        bucket = state["deps"].setdefault(cid, set())
        bucket.add(dep) if value else bucket.discard(dep)

    def render_tree() -> None:
        charts_scroll.clear()
        with charts_scroll:
            if not state["charts"]:
                with ui.column().classes("w-full items-center q-pa-lg text-grey-6"):
                    ui.icon("folder_off", size="40px")
                    ui.label("No charts to show. Scan a folder above.")
                return
            tree = ui.tree(
                _tree_nodes(discovery.roots(state["charts"])),
                label_key="label",
                node_key="id",
                tick_strategy="strict",
                on_tick=lambda e: on_tick(e.value),
            )
            tree.expand()

    def render_deps() -> None:
        deps_box.clear()
        if not state["fields"][FIELD_DEPENDENCY]:
            return
        by_id = {c.display_name: c for c in state["charts"]}
        selected = [by_id[c] for c in state["selected"] if c in by_id]
        targets = [(c, c.local_dependencies) for c in selected if c.local_dependencies]
        with deps_box:
            if not targets:
                ui.label("No local dependencies in the selected charts.").classes(
                    "text-xs text-grey-6"
                )
                return
            ui.label("Local dependencies").classes("text-xs text-grey-7")
            for chart, deps in targets:
                ui.label(chart.display_name).classes("text-xs text-grey-6 mt-1")
                for dep in deps:
                    ui.checkbox(
                        f"{dep.name}  ({dep.version or '?'})",
                        value=dep.name in state["deps"].get(chart.display_name, set()),
                        on_change=lambda e, c=chart.display_name, d=dep.name: toggle_dep(
                            c, d, e.value
                        ),
                    ).props("dense").classes("text-sm")

    def _collect() -> list[FieldChange]:
        fields = [f for f, on in state["fields"].items() if on]
        if not state["selected"]:
            raise VersionError("select at least one chart")
        if not fields:
            raise VersionError("select at least one field to update")
        explicit = state["mode"] == "explicit"
        if explicit:
            validate(state["version"])  # raises VersionError with a clear message
        return plan_selection(
            state["charts"],
            selected_ids=list(state["selected"]),
            fields=fields,
            dep_names_by_chart={k: list(v) for k, v in state["deps"].items()},
            new_version=state["version"] if explicit else None,
            bump_part=None if explicit else state["bump"],
        )

    def render_diff(changes: list[FieldChange]) -> None:
        diff_box.clear()
        effective = [c for c in changes if c.changed]
        with diff_box:
            if not effective:
                with ui.row().classes("items-center gap-2 text-grey-6 q-pa-sm"):
                    ui.icon("check_circle")
                    ui.label("No changes.")
                return
            for c in effective:
                with ui.row().classes(
                    "items-center w-full gap-3 q-py-xs"
                ).style("border-bottom: 1px solid rgba(128,128,128,0.15)"):
                    ui.label(c.chart.display_name).classes("font-mono text-sm grow")
                    ui.badge(c.label).props("color=primary outline")
                    ui.label(c.old or "∅").classes("text-grey-6 line-through text-sm")
                    ui.icon("arrow_forward", size="16px").classes("text-grey-6")
                    ui.label(c.new).classes("text-green-7 font-semibold text-sm")

    def preview() -> None:
        try:
            changes = _collect()
        except VersionError as exc:
            set_status(str(exc), error=True)
            ui.notify(str(exc), type="negative")
            return
        render_diff(changes)
        n = len([c for c in changes if c.changed])
        set_status(f"{n} change(s) planned." if n else "No changes.")

    def apply() -> None:
        try:
            changes = _collect()
        except VersionError as exc:
            set_status(str(exc), error=True)
            ui.notify(str(exc), type="negative")
            return
        effective = [c for c in changes if c.changed]
        if not effective:
            ui.notify("Nothing to apply.", type="info")
            return

        def do_write() -> None:
            editor.write_changes(effective)
            ui.notify(f"Applied {len(effective)} change(s).", type="positive")
            set_status(f"Applied {len(effective)} change(s).")
            dialog.close()
            scan()  # refresh shown versions from disk

        with ui.dialog() as dialog, ui.card().classes("items-center gap-2"):
            ui.icon("warning", size="36px").classes("text-amber-7")
            ui.label(f"Apply {len(effective)} change(s) to disk?").classes(
                "text-lg font-medium"
            )
            ui.label("Chart.yaml files will be edited in place.").classes(
                "text-sm text-grey-6"
            )
            with ui.row().classes("gap-2 mt-2"):
                ui.button("Cancel", on_click=dialog.close).props("flat")
                ui.button("Apply", icon="save", on_click=do_write).props(
                    "color=positive unelevated"
                )
        dialog.open()

    scan()  # initial load


# --------------------------------------------------------------------------- #
# Entrypoint
# --------------------------------------------------------------------------- #
app = typer.Typer(add_completion=False, help="Launch the version-bumper GUI.")


@app.command()
def main_cmd(
    path: Path = typer.Argument(
        Path("."), exists=True, file_okay=False, help="Project folder to scan."
    ),
    host: str = typer.Option("127.0.0.1", "--host", help="Bind host."),
    port: int = typer.Option(8080, "--port", help="Bind port."),
    show: bool = typer.Option(
        True, "--show/--no-show", help="Open a browser window on start."
    ),
) -> None:
    """Start the NiceGUI server."""
    try:
        from nicegui import ui
    except ImportError:  # pragma: no cover - exercised manually
        typer.secho(
            "NiceGUI is not installed. Install the GUI extra with:\n"
            "  pip install 'version-bumper[gui]'",
            fg=typer.colors.RED,
            err=True,
        )
        raise typer.Exit(code=1)

    @ui.page("/")
    def index() -> None:
        _build_page(ui, path)

    ui.run(host=host, port=port, show=show, reload=False, title="version-bumper")


def main() -> None:
    app()


if __name__ == "__main__":
    main()
