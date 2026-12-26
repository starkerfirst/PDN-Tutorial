"""
Sync updated Markdown & code cell sources from scripts/build_ch01.py..build_ch06.py
into ch01_*..ch06_* notebooks WITHOUT re-running slow Spectre/Xcelium EDA cells.

Preserves 100% of previously captured execution_count and outputs (stdout + PNGs)
by validating an exact 1-to-1 code-cell count match per chapter.
"""

from __future__ import annotations

import json
import re
import runpy
import sys
from pathlib import Path

SCRIPTS_DIR = Path(__file__).resolve().parent
sys.path.insert(0, str(SCRIPTS_DIR))

import eda_runner as eda
import nb_builder


def sync_chapter(ch: int) -> None:
    nb_path = eda.ch_nb_path(ch)
    script_path = SCRIPTS_DIR / f"build_ch{ch:02d}.py"

    old_nb = json.loads(nb_path.read_text(encoding="utf-8"))
    old_code_cells = [c for c in old_nb["cells"] if c["cell_type"] == "code"]

    captured = {}

    orig_write = nb_builder.write_notebook
    orig_exec = nb_builder.execute_notebook

    def _capture_write(cells, path):
        captured["cells"] = cells
        captured["path"] = Path(path)
        return Path(path)

    def _noop_exec(path):
        return Path(path)

    nb_builder.write_notebook = _capture_write
    nb_builder.execute_notebook = _noop_exec
    try:
        runpy.run_path(str(script_path), run_name="__main__")
    finally:
        nb_builder.write_notebook = orig_write
        nb_builder.execute_notebook = orig_exec

    assert "cells" in captured, f"build_ch{ch:02d}.py did not call write_notebook!"
    new_cells = captured["cells"]
    new_code_cells = [c for c in new_cells if c["cell_type"] == "code"]

    if len(new_code_cells) != len(old_code_cells):
        raise RuntimeError(
            f"Ch{ch:02d} code-cell count mismatch: old={len(old_code_cells)}, new={len(new_code_cells)}"
        )

    # Copy execution_count and outputs 1-to-1
    for old_c, new_c in zip(old_code_cells, new_code_cells):
        new_c["execution_count"] = old_c.get("execution_count")
        new_c["outputs"] = old_c.get("outputs", [])

    # Verify all Markdown image links exist relative to nb_path.parent
    missing_imgs = []
    for cell in new_cells:
        if cell["cell_type"] == "markdown":
            txt = "".join(cell["source"])
            for m in re.finditer(r"!\[[^\]]*\]\(([^)]+)\)", txt):
                rel = m.group(1).strip()
                if not rel.startswith("http"):
                    target = (nb_path.parent / rel).resolve()
                    if not target.exists():
                        missing_imgs.append(rel)
    if missing_imgs:
        raise FileNotFoundError(f"Ch{ch:02d} missing markdown images: {missing_imgs}")

    orig_write(new_cells, nb_path)
    png_cnt = sum(
        sum(1 for o in c.get("outputs", []) if o.get("output_type") == "display_data" and "image/png" in o.get("data", {}))
        for c in new_code_cells
    )
    print(
        f"[Sync OK] Ch{ch:02d} ({nb_path.relative_to(eda.PROJECT_ROOT)}): "
        f"{len(new_cells)} cells ({len(new_code_cells)} code, {png_cnt} preserved PNGs, 0 missing imgs)"
    )


if __name__ == "__main__":
    for ch in range(1, 7):
        sync_chapter(ch)
