"""Builds the run-results workbook: Summary, Results, Steps, Failures."""
import io
import json
from openpyxl import Workbook
from openpyxl.cell.cell import ILLEGAL_CHARACTERS_RE
from openpyxl.styles import Alignment, Font, PatternFill
from openpyxl.utils import get_column_letter
from .data import FAILED, ResultRow, RunRow

FILLS = {s: PatternFill("solid", fgColor=c) for s, c in {
    "passed": "C6EFCE", "failed": "FFC7CE", "error": "FFC7CE", "cancelled": "FFEB9C",
    "skipped": "EDEDED", "running": "DDEBF7", "queued": "DDEBF7"}.items()}
HEADER_FILL = PatternFill("solid", fgColor="D9D9D9")
WRAP = Alignment(wrap_text=True, vertical="top")
TOP = Alignment(vertical="top")
DATE_FMT = "yyyy-mm-dd hh:mm:ss"
MAX_CELL = 32000  # Excel's limit is 32767 characters


def _clean(v):
    if isinstance(v, str):
        v = ILLEGAL_CHARACTERS_RE.sub("", v)
        return v if len(v) <= MAX_CELL else v[:MAX_CELL] + "…"
    return v


def _secs(ms: int | None) -> float | None:
    return round(ms / 1000, 1) if ms is not None else None


def _action(a) -> str:
    """{"input": {"index": 3, "text": "x"}} -> input(index=3, text="x")"""
    if not isinstance(a, dict):
        return str(a)
    parts = []
    for name, params in a.items():
        if not isinstance(params, dict):
            parts.append(name)
            continue
        args = [f"{k}={json.dumps(v, ensure_ascii=False)}" for k, v in params.items()
                if k not in ("new_tab", "clear", "files_to_display")]
        parts.append(f"{name}({', '.join(args)})")
    return ", ".join(parts)


def _text(items) -> str:
    return "\n".join(str(x) for x in items or [] if x)


def _sheet(wb: Workbook, title: str, cols: list[tuple[str, int, bool]], rows: list[list], status_cols=(),
           link_cols=(), first=False):
    """cols: (header, width, wrap). Status columns are coloured; link columns become hyperlinks."""
    ws = wb.active if first else wb.create_sheet()
    ws.title = title
    ws.append([c[0] for c in cols])
    for i, (_, width, _) in enumerate(cols, 1):
        cell = ws.cell(1, i)
        cell.font, cell.fill = Font(bold=True), HEADER_FILL
        ws.column_dimensions[get_column_letter(i)].width = width
    for row in rows:
        ws.append([_clean(v) for v in row])
        r = ws.max_row
        for i, (_, _, wrap) in enumerate(cols, 1):
            cell = ws.cell(r, i)
            cell.alignment = WRAP if wrap else TOP
            if hasattr(cell.value, "year"):
                cell.number_format = DATE_FMT
            if i - 1 in status_cols and cell.value in FILLS:
                cell.fill = FILLS[cell.value]
            if i - 1 in link_cols and cell.value:
                cell.hyperlink, cell.style = cell.value, "Hyperlink"
                cell.alignment = TOP
    ws.freeze_panes = "A2"
    if rows:
        ws.auto_filter.ref = ws.dimensions
    return ws


def _summary(wb, runs: list[RunRow], model: str | None):
    cols = [("Run", 7, False), ("Application", 22, True), ("Base URL", 34, True), ("Credential", 16, True),
            ("Status", 11, False), ("Created (UTC)", 20, False), ("Started (UTC)", 20, False),
            ("Finished (UTC)", 20, False), ("Duration (s)", 12, False), ("Total", 8, False),
            ("Passed", 8, False), ("Failed", 8, False), ("Error", 8, False), ("Skipped", 9, False),
            ("Model (current setting)", 22, True)]
    rows = []
    for r in runs:
        run, c = r.run, r.counts
        dur = (run.finished_at - run.started_at).total_seconds() if run.started_at and run.finished_at else None
        rows.append([run.id, r.app_name, r.base_url, r.credential_label or "(none)", run.status, run.created_at,
                     run.started_at, run.finished_at, round(dur, 1) if dur is not None else None,
                     sum(c.values()), c["passed"], c["failed"], c["error"], c["skipped"], model])
    _sheet(wb, "Summary", cols, rows, status_cols=(4,), first=True)


def _results(wb, results: list[ResultRow]):
    cols = [("Run", 7, False), ("Test ID", 8, False), ("Title", 40, True), ("Folder", 28, True),
            ("Priority", 9, False), ("Status", 10, False), ("Mode", 9, False), ("Duration (s)", 12, False),
            ("Steps", 7, False), ("Failure reason", 60, True)]
    rows = [[x.run_id, x.test_id, x.title, x.folder, x.priority, x.status, x.mode, _secs(x.duration_ms),
             len(x.steps), x.failure_reason] for x in results]
    _sheet(wb, "Results", cols, rows, status_cols=(5,))


def _shot(base: str, path: str | None) -> str | None:
    return f"{base}{path}" if path and path.startswith("/") else path


def _steps(wb, results: list[ResultRow], base: str):
    cols = [("Run", 7, False), ("Test ID", 8, False), ("Test", 30, True), ("Step", 6, False),
            ("Mode", 9, False), ("URL", 36, True), ("Goal", 40, True), ("Actions", 50, True),
            ("Results", 40, True), ("Error", 40, True), ("Screenshot", 40, False)]
    rows = [[x.run_id, x.test_id, x.title, s.get("n"), s.get("mode"), s.get("url"), s.get("goal"),
             "\n".join(_action(a) for a in s.get("actions") or []), _text(s.get("results")), s.get("error"),
             _shot(base, s.get("screenshot"))] for x in results for s in x.steps]
    _sheet(wb, "Steps", cols, rows, link_cols=(10,))


def _failures(wb, results: list[ResultRow]):
    cols = [("Run", 7, False), ("Test ID", 8, False), ("Title", 40, True), ("Folder", 24, True),
            ("Status", 10, False), ("Mode", 9, False), ("Failure reason", 60, True),
            ("Last error step", 10, False), ("Last error", 60, True)]
    rows = []
    for x in results:
        if x.status not in FAILED:
            continue
        err = next((s for s in reversed(x.steps) if s.get("error")), None)
        rows.append([x.run_id, x.test_id, x.title, x.folder, x.status, x.mode, x.failure_reason,
                     err.get("n") if err else None, err.get("error") if err else None])
    _sheet(wb, "Failures", cols, rows, status_cols=(4,))


def build(runs: list[RunRow], model: str | None = None, base_url: str = "") -> bytes:
    """base_url makes screenshot paths absolute so they open from Excel."""
    wb = Workbook()
    results = [x for r in runs for x in r.results]
    _summary(wb, runs, model)
    _results(wb, results)
    _steps(wb, results, base_url.rstrip("/"))
    _failures(wb, results)
    buf = io.BytesIO()
    wb.save(buf)
    return buf.getvalue()
