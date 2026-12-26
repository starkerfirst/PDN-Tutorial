"""
Notebook authoring & native Python 3.11 execution helper for VLSI_Shan VR Tutorial.

Executes every code cell sequentially in a fresh Python 3.11 namespace,
capturing stdout/stderr streams AND every matplotlib figure (base64 PNG)
into standard nbformat v4.5 outputs so VSCode/Jupyter render all outputs
immediately without slow NFS kernel startup.
"""

from __future__ import annotations

import base64
import io
import json
import os
import traceback
from contextlib import redirect_stdout, redirect_stderr
from pathlib import Path
from typing import List, Dict, Any

import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt


def md_cell(text: str) -> Dict[str, Any]:
    lines = text.strip("\n").splitlines(keepends=True)
    return {
        "cell_type": "markdown",
        "metadata": {},
        "source": lines,
    }


def code_cell(code: str) -> Dict[str, Any]:
    lines = code.strip("\n").splitlines(keepends=True)
    return {
        "cell_type": "code",
        "execution_count": None,
        "metadata": {},
        "outputs": [],
        "source": lines,
    }


def write_notebook(cells: List[Dict[str, Any]], path: Path | str) -> Path:
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    nb = {
        "cells": cells,
        "metadata": {
            "kernelspec": {
                "display_name": "Python 3.11",
                "language": "python",
                "name": "python3",
            },
            "language_info": {
                "name": "python",
                "version": "3.11",
            },
        },
        "nbformat": 4,
        "nbformat_minor": 5,
    }
    path.write_text(json.dumps(nb, indent=1, ensure_ascii=False) + "\n", encoding="utf-8")
    return path


def execute_notebook(path: Path | str) -> Path:
    """Execute all code cells in-place and populate Jupyter v4.5 outputs."""
    path = Path(path).resolve()
    nb = json.loads(path.read_text(encoding="utf-8"))

    orig_cwd = os.getcwd()
    os.chdir(path.parent)

    ns: Dict[str, Any] = {"__name__": "__main__"}
    exec_count = 0

    captured_pngs: List[str] = []

    def _capture_open_figs():
        for fignum in plt.get_fignums():
            fig = plt.figure(fignum)
            buf = io.BytesIO()
            fig.savefig(buf, format="png", dpi=150, bbox_inches="tight")
            buf.seek(0)
            captured_pngs.append(base64.b64encode(buf.read()).decode("ascii"))
        plt.close("all")

    orig_show = plt.show
    plt.show = lambda *a, **kw: _capture_open_figs()

    try:
        for idx, cell in enumerate(nb["cells"]):
            if cell["cell_type"] != "code":
                continue
            exec_count += 1
            cell["execution_count"] = exec_count
            code_str = "".join(cell["source"])
            # Strip IPython magic lines like %matplotlib inline cleanly
            cleaned_lines = [
                ln for ln in code_str.splitlines(keepends=True)
                if not ln.lstrip().startswith("%")
            ]
            cleaned_code = "".join(cleaned_lines)

            stdout_buf = io.StringIO()
            stderr_buf = io.StringIO()
            captured_pngs.clear()
            outputs: List[Dict[str, Any]] = []

            try:
                with redirect_stdout(stdout_buf), redirect_stderr(stderr_buf):
                    exec(compile(cleaned_code, f"{path.name}:cell_{exec_count}", "exec"), ns)
                # Catch any figure left open without plt.show()
                if plt.get_fignums():
                    _capture_open_figs()
            except Exception as exc:
                tb = traceback.format_exc()
                raise RuntimeError(
                    f"Error executing {path.name} cell #{exec_count}:\n{tb}"
                ) from exc

            out_text = stdout_buf.getvalue()
            err_text = stderr_buf.getvalue()
            if out_text:
                outputs.append(
                    {
                        "name": "stdout",
                        "output_type": "stream",
                        "text": out_text.splitlines(keepends=True),
                    }
                )
            if err_text:
                outputs.append(
                    {
                        "name": "stderr",
                        "output_type": "stream",
                        "text": err_text.splitlines(keepends=True),
                    }
                )
            for b64 in captured_pngs:
                outputs.append(
                    {
                        "data": {
                            "image/png": b64,
                            "text/plain": ["<Figure>"],
                        },
                        "metadata": {},
                        "output_type": "display_data",
                    }
                )
            cell["outputs"] = outputs
    finally:
        plt.show = orig_show
        plt.close("all")
        os.chdir(orig_cwd)

    path.write_text(json.dumps(nb, indent=1, ensure_ascii=False) + "\n", encoding="utf-8")
    print(f"[Notebook] Executed {exec_count} code cells cleanly: {path.name}")
    return path
