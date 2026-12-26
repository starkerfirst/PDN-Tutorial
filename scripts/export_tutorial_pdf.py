"""
Compile the VLSI_Shan (VLSI 2026) Tutorial Notebooks (Ch00-Ch07) into:
  1. Complete merged 8-chapter book PDF at the repository root:
       VLSI_Shan_Zero_to_One_VR_Tutorial.pdf
  2. Standalone per-chapter PDFs inside each chapter's own subfolder:
       ch00_vr_fundamentals/ch00_vr_fundamentals.pdf
       ...
       ch07_physical_implementation_and_verification/ch07_physical_implementation_and_verification.pdf
  3. Optional local internal edition PDF (strictly outside Git, e.g. under $TAPEOUT_WORK/internal_docs/)
     via `--internal-nb <nb.ipynb> --out <out.pdf>`.

Uses an offline Tectonic XeTeX engine configured via environment variables
(TECTONIC_BIN, TECTONIC_CACHE_DIR, XDG_CACHE_HOME) with local Noto Sans CJK SC
+ Libertine math fonts (zero network dependency, zero hardcoded server paths).
"""

from __future__ import annotations

import argparse
import base64
import json
import os
import re
import shutil
import subprocess
import sys
from pathlib import Path
from typing import List, Optional, Tuple

SCRIPTS_DIR = Path(__file__).resolve().parent
ROOT = SCRIPTS_DIR.parent
sys.path.insert(0, str(SCRIPTS_DIR))
import eda_runner as eda

TECTONIC_BIN = os.environ.get("TECTONIC_BIN", "tectonic")
TECTONIC_CACHE = os.environ.get("TECTONIC_CACHE_DIR", "")
XDG_CACHE = os.environ.get("XDG_CACHE_HOME", "")

AUTHOR_NAME = "Bohan Yang"
AUTHOR_AFFIL = "ECE, HKUST"
AUTHOR_EMAIL = "bohan.yang@connect.ust.hk"
AUTHOR_FOOTNOTE = "Assisted by Gemini 4 Neon."
REPO_URL = "https://github.com/starkerfirst/PDN-Tutorial"


# ---------------------------------------------------------------------------
# Safe LaTeX escaping & Markdown -> XeLaTeX converter
# ---------------------------------------------------------------------------
def sanitize_math(math_str: str) -> str:
    """Keep math mode strictly on cached Libertine math fonts + CJK mbox."""
    def _repl_text(m):
        inner = m.group(1)
        has_cjk = any("\u4e00" <= ch <= "\u9fff" for ch in inner)
        if has_cjk:
            inner_esc = inner.replace("_", r"\_").replace("%", r"\%").replace("&", r"\&")
            return r"\mbox{\smzh " + inner_esc + "}"
        inner_clean = inner.replace("_", r"\_").replace("%", r"\%").replace("&", r"\&")
        return r"\mathrm{" + inner_clean + "}"

    s = re.sub(r"\\text\{([^{}]*)\}", _repl_text, math_str)
    while r"\underbrace{" in s:
        idx = s.find(r"\underbrace{")
        p = idx + len(r"\underbrace{")
        depth = 1
        while p < len(s) and depth > 0:
            if s[p] == "{":
                depth += 1
            elif s[p] == "}":
                depth -= 1
            p += 1
        arg_a = s[idx + len(r"\underbrace{") : p - 1]
        rest = s[p:]
        if rest.startswith("_{"):
            q = 2
            depth = 1
            while q < len(rest) and depth > 0:
                if rest[q] == "{":
                    depth += 1
                elif rest[q] == "}":
                    depth -= 1
                q += 1
            arg_b = rest[2 : q - 1]
            s = s[:idx] + r"\underset{" + arg_b + r"}{\underline{" + arg_a + r"}}" + rest[q:]
        else:
            s = s[:idx] + r"\underline{" + arg_a + r"}" + rest
    s = s.replace("μ", r"\mu ").replace("Ω", r"\Omega ").replace("°", r"^\circ ")
    s = s.replace("Φ", r"\Phi ").replace("Δ", r"\Delta ").replace("η", r"\eta ")
    # In newtxmath+libertine, \mathbf drops Greek letters (\Delta, \Omega, \eta, ...);
    # use \boldsymbol whenever a \mathbf{...} group contains a Greek macro.
    def _fix_mathbf(text: str) -> str:
        out = []
        i = 0
        n = len(text)
        while i < n:
            if text.startswith(r"\mathbf{", i):
                j = i + len(r"\mathbf{")
                depth = 1
                while j < n and depth > 0:
                    if text[j] == "{":
                        depth += 1
                    elif text[j] == "}":
                        depth -= 1
                    j += 1
                inner = text[i + len(r"\mathbf{") : j - 1]
                if re.search(r"\\(Delta|Omega|eta|mu|omega|zeta|alpha|beta|gamma|lambda|pi|Phi|Sigma)\b", inner):
                    out.append(r"{\color{navyframe}" + _fix_mathbf(inner) + "}")
                else:
                    out.append(r"\mathbf{" + _fix_mathbf(inner) + "}")
                i = j
            else:
                out.append(text[i])
                i += 1
        return "".join(out)
    s = _fix_mathbf(s)
    s = s.replace("≈", r"\approx ").replace("≤", r"\le ").replace("≥", r"\ge ")
    s = s.replace("±", r"\pm ").replace("×", r"\times ").replace("→", r"\to ")
    s = s.replace("↔", r"\leftrightarrow ").replace("⇒", r"\Rightarrow ")
    s = s.replace("−", "-").replace("–", "-").replace("--", r"\mbox{--}")
    return s


def escape_plain_text(text: str) -> str:
    """Escape LaTeX special characters in ordinary prose (outside math & code)."""
    repl = [
        ("\\", r"\textbackslash{}"),
        ("{", r"\{"),
        ("}", r"\}"),
        ("#", r"\#"),
        ("%", r"\%"),
        ("&", r"\&"),
        ("_", r"\_"),
        ("^", r"\textasciicircum{}"),
        ("~", r"\textasciitilde{}"),
        ("$", r"\$"),
        ("→", r"$\to$"),
        ("⇒", r"$\Rightarrow$"),
        ("↔", r"$\leftrightarrow$"),
        ("≈", r"$\approx$"),
        ("≤", r"$\le$"),
        ("≥", r"$\ge$"),
        ("±", r"$\pm$"),
        ("×", r"$\times$"),
        ("Ω", r"$\Omega$"),
        ("μ", r"$\mu$"),
        ("Φ", r"$\Phi$"),
        ("Δ", r"$\Delta$"),
        ("η", r"$\eta$"),
        ("°", r"$^\circ$"),
        ("−", "-"),
        ("–", "-"),
        ("—", "—"),
    ]
    for a, b in repl:
        text = text.replace(a, b)
    return text


def render_inline_md(line: str) -> str:
    """Convert inline Markdown (**bold**, *italic*, `code`, $math$, links) into safe XeLaTeX."""
    bold_segs = re.split(r"(\*\*[^*\n]+?\*\*)", line)
    if len(bold_segs) > 1:
        parts = []
        for seg in bold_segs:
            if seg.startswith("**") and seg.endswith("**") and len(seg) > 4:
                parts.append(r"{\bfzh " + render_inline_md(seg[2:-2]) + "}")
            elif seg:
                parts.append(render_inline_md(seg))
        return "".join(parts)

    tokens: List[Tuple[str, str]] = []
    i = 0
    n = len(line)
    buf = []

    def flush_buf():
        if buf:
            tokens.append(("text", "".join(buf)))
            buf.clear()

    while i < n:
        if line[i] == "`":
            j = line.find("`", i + 1)
            if j != -1:
                flush_buf()
                tokens.append(("code", line[i + 1 : j]))
                i = j + 1
                continue
        if line[i] == "$" and not (i + 1 < n and line[i + 1] == "$"):
            j = i + 1
            while j < n:
                if line[j] == "$" and line[j - 1] != "\\":
                    break
                j += 1
            if j < n:
                flush_buf()
                tokens.append(("math", line[i + 1 : j]))
                i = j + 1
                continue
        buf.append(line[i])
        i += 1
    flush_buf()

    out_parts = []
    for kind, content in tokens:
        if kind == "math":
            out_parts.append("$" + sanitize_math(content) + "$")
        elif kind == "code":
            c_esc = (
                content.replace("\\", r"\textbackslash{}")
                .replace("{", r"\{")
                .replace("}", r"\}")
                .replace("#", r"\#")
                .replace("%", r"\%")
                .replace("&", r"\&")
                .replace("_", r"\_")
                .replace("^", r"\textasciicircum{}")
                .replace("~", r"\textasciitilde{}")
                .replace("$", r"\$")
            )
            out_parts.append(r"{\ttinline " + c_esc + "}")
        else:
            link_segs = re.split(r"(\[[^\]]+\]\(https?://[^)]+\))", content)
            for lseg in link_segs:
                lm = re.match(r"^\[([^\]]+)\]\((https?://[^)]+)\)$", lseg)
                if lm:
                    lbl, url = lm.group(1), lm.group(2)
                    url_esc = url.replace("%", r"\%").replace("#", r"\#").replace("_", r"\_")
                    out_parts.append(r"\href{" + url_esc + "}{" + escape_plain_text(lbl) + "}")
                    continue
                segs = re.split(r"(\*\*[^*]+?\*\*)", lseg)
                for seg in segs:
                    if seg.startswith("**") and seg.endswith("**") and len(seg) > 4:
                        inner = seg[2:-2]
                        out_parts.append(r"{\bfzh " + escape_plain_text(inner) + "}")
                    else:
                        isegs = re.split(r"(?<!\*)\*([^*\n]+?)\*(?!\*)", seg)
                        for k_i, iseg in enumerate(isegs):
                            if k_i % 2 == 1:
                                out_parts.append(r"{\bfzh " + escape_plain_text(iseg) + "}")
                            else:
                                out_parts.append(escape_plain_text(iseg))
    return "".join(out_parts)


def convert_md_table(table_lines: List[str]) -> str:
    """Convert a GFM Markdown table into crisp, auto-wrapped LaTeX booktabs table(s)."""
    rows = []
    for ln in table_lines:
        stripped = ln.strip().strip("|")
        cells = [c.strip() for c in stripped.split("|")]
        rows.append(cells)
    if len(rows) < 2:
        return ""
    header = rows[0]
    body = rows[2:]
    ncols = len(header)

    if ncols == 2:
        widths = [0.28, 0.66]
    elif ncols == 3:
        widths = [0.22, 0.36, 0.36]
    elif ncols == 4:
        widths = [0.18, 0.22, 0.36, 0.18]
    elif ncols == 5:
        widths = [0.14, 0.19, 0.21, 0.20, 0.20]
    elif ncols == 6:
        widths = [0.13, 0.16, 0.17, 0.11, 0.13, 0.21]
    elif ncols == 7:
        widths = [0.135, 0.095, 0.095, 0.105, 0.105, 0.165, 0.180]
    else:
        widths = [0.88 / ncols] * ncols

    ra_prefix = r">{\raggedright\arraybackslash}p{"
    lw_suffix = r"\linewidth}"
    col_spec = " ".join(f"{ra_prefix}{w:.3f}{lw_suffix}" for w in widths)

    chunk_size = 11 if ncols == 7 else (8 if ncols == 6 else 10)
    chunks = [body[k : k + chunk_size] for k in range(0, max(len(body), 1), chunk_size)]
    all_tex = []
    for c_idx, chunk in enumerate(chunks):
        tex = []
        tex.append(r"\begin{center}")
        if ncols >= 6:
            tex.append(r"\tinyzh\setlength{\tabcolsep}{3.0pt}\renewcommand{\arraystretch}{1.26}")
        else:
            tex.append(r"\smzh\setlength{\tabcolsep}{4.2pt}\renewcommand{\arraystretch}{1.26}")
        tex.append(r"\begin{tabular}{" + col_spec + "}")
        tex.append(r"\toprule")
        hdr_font = r"\bftiny" if ncols >= 6 else r"\bfsm"
        hdr_cells = list(header)
        if c_idx > 0:
            hdr_cells[0] = hdr_cells[0] + " (续)"
        tex.append(" & ".join("{" + hdr_font + " " + render_inline_md(h) + "}" for h in hdr_cells) + r" \\")
        tex.append(r"\midrule")
        for row in chunk:
            row_pad = (row + [""] * ncols)[:ncols]
            tex.append(" & ".join(render_inline_md(c) for c in row_pad) + r" \\")
        tex.append(r"\bottomrule")
        tex.append(r"\end{tabular}")
        tex.append(r"\end{center}\rmzh")
        all_tex.append("\n".join(tex))
    return "\n\n".join(all_tex)


def render_verbatim_box(text: str, title: str = "", bg: str = "codebg", frame: str = "codeframe", max_lines: int = 75) -> str:
    """Render code, netlists, or stdout safely inside a clean monospaced tcolorbox."""
    raw_lines = text.rstrip("\n").splitlines()
    if len(raw_lines) > max_lines:
        raw_lines = raw_lines[:max_lines] + [f"... ({len(raw_lines) - max_lines} more lines; see full file in repo) ..."]

    rendered = []
    for ln in raw_lines:
        chunks = [ln[k : k + 102] for k in range(0, max(len(ln), 1), 102)]
        for ch in chunks:
            esc = (
                ch.replace("\\", r"\textbackslash{}")
                .replace("{", r"\{")
                .replace("}", r"\}")
                .replace("#", r"\#")
                .replace("%", r"\%")
                .replace("&", r"\&")
                .replace("_", r"\_")
                .replace("^", r"\textasciicircum{}")
                .replace("~", r"\textasciitilde{}")
                .replace("$", r"\$")
                .replace(" ", r"\ ")
            )
            rendered.append(esc if esc else r"\ ")

    title_opt = f",title={{\\bfsm\\color{{white}} {escape_plain_text(title)}}},coltitle=white,colbacktitle={frame}" if title else ""
    body = "\\\\{}\n".join(rendered)
    return (
        f"\\begin{{tcolorbox}}[breakable,colback={bg},colframe={frame},boxrule=0.5pt,arc=2pt,"
        f"top=4pt,bottom=4pt,left=6pt,right=6pt{title_opt}]\n"
        f"{{\\ttbox\\setlength{{\\baselineskip}}{{9.6pt}}\\noindent {body}}}\n"
        f"\\end{{tcolorbox}}"
    )


def convert_markdown_cell(
    md_text: str,
    nb_dir: Path,
    is_first_cell: bool = False,
    standalone: bool = False,
) -> str:
    """Convert a full Markdown cell into clean XeLaTeX."""
    lines = md_text.splitlines()
    out: List[str] = []
    i = 0
    n = len(lines)

    while i < n:
        line = lines[i]
        stripped = line.strip()

        if not stripped:
            out.append("")
            i += 1
            continue

        if stripped in ("---", "***", "___"):
            out.append(r"\par\smallskip\noindent\textcolor{rulegray}{\rule{\linewidth}{0.6pt}}\par\smallskip")
            i += 1
            continue

        if stripped.startswith("```"):
            lang = stripped[3:].strip()
            code_lines = []
            i += 1
            while i < n and not lines[i].strip().startswith("```"):
                code_lines.append(lines[i])
                i += 1
            i += 1
            code_body = "\n".join(code_lines)
            out.append(render_verbatim_box(code_body, title=f"Diagram / Code ({lang})" if lang else "Architecture / Circuit Diagram"))
            continue

        if stripped.startswith("$$"):
            if stripped.endswith("$$") and len(stripped) > 4:
                math_body = stripped[2:-2]
                out.append(r"\[" + sanitize_math(math_body) + r"\]")
                i += 1
            else:
                math_lines = [stripped[2:]]
                i += 1
                while i < n and "$$" not in lines[i]:
                    math_lines.append(lines[i])
                    i += 1
                if i < n:
                    end_part = lines[i].split("$$")[0]
                    math_lines.append(end_part)
                    i += 1
                out.append(r"\[" + sanitize_math("\n".join(math_lines)) + r"\]")
            continue

        if stripped.startswith("# "):
            title = stripped[2:].strip()
            if is_first_cell:
                if not standalone:
                    out.append(r"\clearpage")
                out.append(r"\phantomsection")
                out.append(r"\addcontentsline{toc}{section}{" + render_inline_md(title) + "}")
                out.append(r"\begin{tcolorbox}[colback=navybg,colframe=navyframe,arc=3pt,boxrule=0.8pt,top=8pt,bottom=8pt,left=10pt,right=10pt]")
                out.append(r"{\color{white}\chtitle " + render_inline_md(title) + r"}")
                out.append(r"\end{tcolorbox}\vspace{2pt}")
                if standalone:
                    out.append(
                        r"{\smzh\color{slatehdr} {\bfsm " + AUTHOR_NAME + r"}\footnotemark[1] (" + AUTHOR_AFFIL + r")"
                        r" \quad$\cdot$\quad Email: \href{mailto:" + AUTHOR_EMAIL + r"}{" + AUTHOR_EMAIL + r"}"
                        r" \quad$\cdot$\quad Repo: \href{" + REPO_URL + r"}{PDN-Tutorial}}\par\vspace{2pt}"
                        r"\footnotetext[1]{" + AUTHOR_FOOTNOTE + r"}"
                    )
            else:
                out.append(r"\par\bigskip{\hizh\color{navyframe} " + render_inline_md(title) + r"}\par\smallskip")
            i += 1
            continue

        if stripped.startswith("## "):
            title = stripped[3:].strip()
            out.append(r"\par\medskip\phantomsection\addcontentsline{toc}{subsection}{" + render_inline_md(title) + "}")
            out.append(r"{\noindent\subzh\color{navyframe} " + render_inline_md(title) + r"}\par\nopagebreak\vspace{2pt}\noindent\textcolor{accentblue}{\rule{\linewidth}{0.5pt}}\par\nopagebreak\smallskip")
            i += 1
            continue

        if stripped.startswith("### "):
            title = stripped[4:].strip()
            out.append(r"\par\smallskip{\noindent\subsubzh\color{slatehdr} " + render_inline_md(title) + r"}\par\nopagebreak\vspace{2pt}")
            i += 1
            continue

        if stripped.startswith("#### "):
            title = stripped[5:].strip()
            out.append(r"\par\smallskip{\noindent\bfzh\color{accentblue} " + render_inline_md(title) + r"}\par\nopagebreak\vspace{1pt}")
            i += 1
            continue

        # Standalone Markdown image ![Caption](path) — wrapped in minipage so figure & caption NEVER split!
        m_img = re.match(r"^!\[([^\]]*)\]\(([^)]+)\)$", stripped)
        if m_img:
            cap, rel_path = m_img.group(1).strip(), m_img.group(2).strip()
            img_path = (nb_dir / rel_path).resolve()
            if not img_path.exists():
                raise FileNotFoundError(f"Missing Markdown image '{rel_path}' in {nb_dir}")
            out.append(
                "\n".join([
                    r"\par\smallskip\noindent\begin{minipage}{\linewidth}\centering",
                    rf"\includegraphics[width=0.96\linewidth,height=0.39\textheight,keepaspectratio]{{{img_path.as_posix()}}}",
                    (r"\par\vspace{3pt}{\smzh\color{slatehdr} " + render_inline_md(cap) + r"}") if cap else "",
                    r"\end{minipage}\par\smallskip",
                ])
            )
            i += 1
            continue

        if stripped.startswith(">"):
            q_lines = []
            while i < n and lines[i].strip().startswith(">"):
                q_lines.append(lines[i].strip().lstrip(">").strip())
                i += 1
            q_tex = []
            for ql in q_lines:
                m_qnum = re.match(r"^(\d+\.)\s+(.*)$", ql)
                if not ql:
                    q_tex.append(r"\par\smallskip")
                elif ql.startswith("- "):
                    q_tex.append(r"\par\noindent\quad$\bullet$\ " + render_inline_md(ql[2:]))
                elif m_qnum:
                    q_tex.append(r"\par\smallskip\noindent\quad{\bfzh " + m_qnum.group(1) + r"}\ " + render_inline_md(m_qnum.group(2)))
                else:
                    q_tex.append(render_inline_md(ql) + " ")
            out.append(
                r"\begin{tcolorbox}[breakable,colback=calloutbg,colframe=accentblue,leftrule=3pt,rightrule=0.3pt,toprule=0.3pt,bottomrule=0.3pt,arc=2pt,top=5pt,bottom=5pt,left=8pt,right=8pt]"
                + "\n"
                + "\n".join(q_tex)
                + "\n"
                + r"\end{tcolorbox}"
            )
            continue

        if "|" in stripped and i + 1 < n and re.match(r"^\s*\|?[\s:\-|]+\|[\s:\-|]*$", lines[i + 1]):
            t_lines = []
            while i < n and "|" in lines[i].strip():
                t_lines.append(lines[i])
                i += 1
            out.append(convert_md_table(t_lines))
            continue

        if re.match(r"^(\- |\* |\d+\.\s+)", stripped):
            is_enum = bool(re.match(r"^\d+\.\s+", stripped))
            env = "enumerate" if is_enum else "itemize"
            sub_sym = r"$\bullet$" if is_enum else r"$\circ$"
            base_indent = len(lines[i]) - len(lines[i].lstrip(" "))
            has_item = False
            out.append(rf"\begin{{{env}}}[leftmargin=1.8em,itemsep=2pt,topsep=3pt]")
            while i < n and re.match(r"^\s*(\- |\* |\d+\.\s+)", lines[i]):
                lead_spaces = len(lines[i]) - len(lines[i].lstrip(" "))
                is_sub = has_item and lead_spaces >= base_indent + 2 and bool(re.match(r"^\s*(\- |\* )", lines[i]))
                item_txt = re.sub(r"^\s*(\- |\* |\d+\.\s+)", "", lines[i]).strip()
                i += 1
                cont = [item_txt]
                while i < n and lines[i].strip() and not re.match(r"^\s*(\- |\* |\d+\.\s+|#|>|\|)", lines[i]) and not lines[i].strip().startswith("$$"):
                    cont.append(lines[i].strip())
                    i += 1
                if is_sub:
                    out.append(r"\par\vspace{1.5pt}\noindent\hspace*{0.6em}" + sub_sym + r"\ " + render_inline_md(" ".join(cont)))
                else:
                    out.append(r"\item " + render_inline_md(" ".join(cont)))
                    has_item = True
                while i < n and lines[i].strip().startswith("$$"):
                    ms = lines[i].strip()
                    if ms.endswith("$$") and len(ms) > 4:
                        out.append(r"\[" + sanitize_math(ms[2:-2]) + r"\]")
                        i += 1
                    else:
                        ml = [ms[2:]]
                        i += 1
                        while i < n and "$$" not in lines[i]:
                            ml.append(lines[i])
                            i += 1
                        if i < n:
                            ml.append(lines[i].split("$$")[0])
                            i += 1
                        out.append(r"\[" + sanitize_math("\n".join(ml)) + r"\]")
            out.append(rf"\end{{{env}}}")
            continue

        para_lines = [stripped]
        i += 1
        while i < n:
            nxt = lines[i].strip()
            if (
                not nxt
                or nxt.startswith(("#", ">", "```", "$$", "---", "!["))
                or re.match(r"^(\- |\* |\d+\.\s+)", nxt)
                or ("|" in nxt and i + 1 < n and re.match(r"^\s*\|?[\s:\-|]+\|", lines[i + 1]))
            ):
                break
            para_lines.append(nxt)
            i += 1
        out.append(render_inline_md(" ".join(para_lines)) + r"\par\smallskip")

    return "\n".join(out)


def render_chapter_cells(
    ch_idx: int,
    img_dir: Path,
    standalone: bool = False,
    nb_path_override: Optional[Path] = None,
) -> Tuple[List[str], int]:
    """Convert one chapter notebook's cells into XeLaTeX blocks."""
    nb_path = nb_path_override if nb_path_override is not None else eda.ch_nb_path(ch_idx)
    nb_name = nb_path.name
    nb = json.loads(nb_path.read_text(encoding="utf-8"))
    blocks: List[str] = []
    first_md = True
    img_counter = 0

    for cell in nb["cells"]:
        ctype = cell["cell_type"]
        src = "".join(cell["source"]).strip()

        if ctype == "markdown":
            blocks.append(convert_markdown_cell(src, nb_path.parent, is_first_cell=first_md, standalone=standalone))
            first_md = False
        elif ctype == "code":
            ec = cell.get("execution_count", "")
            blocks.append(
                render_verbatim_box(
                    src,
                    title=f"Ch{ch_idx:02d} Code Cell [In {ec}] ({nb_name})",
                    bg="codebg",
                    frame="codeframe",
                    max_lines=60,
                )
            )
            stdout_chunks = []
            for out in cell.get("outputs", []):
                otype = out.get("output_type")
                if otype == "stream" and out.get("name") == "stdout":
                    stdout_chunks.append("".join(out.get("text", [])))
                elif otype == "display_data" and "image/png" in out.get("data", {}):
                    img_counter += 1
                    png_path = img_dir / f"fig_{ch_idx:02d}_{img_counter:02d}.png"
                    png_path.write_bytes(base64.b64decode(out["data"]["image/png"]))
                    blocks.append(
                        "\n".join([
                            r"\begin{center}",
                            rf"\includegraphics[width=0.98\linewidth,height=0.44\textheight,keepaspectratio]{{{png_path.as_posix()}}}",
                            r"\end{center}\vspace{2pt}",
                        ])
                    )
            if stdout_chunks:
                stdout_full = "".join(stdout_chunks).strip()
                if stdout_full:
                    blocks.append(
                        render_verbatim_box(
                            stdout_full,
                            title=f"EDA Simulation Output [Out {ec}]",
                            bg="outbg",
                            frame="outframe",
                            max_lines=55,
                        )
                    )
    return blocks, img_counter


def latex_preamble(header_right: str = "Cadence Spectre 28nm + Xcelium RTL") -> str:
    return r"""\documentclass[10pt,a4paper]{article}
\usepackage[top=2.0cm,bottom=2.0cm,left=1.7cm,right=1.7cm]{geometry}
\usepackage{amsmath,booktabs,graphicx,xcolor,fancyhdr,enumitem,array,tcolorbox}
\tcbuselibrary{breakable}
\usepackage[libertine]{newtxmath}
\usepackage[colorlinks=true,linkcolor=navyframe,urlcolor=accentblue,bookmarks=true]{hyperref}

% Fonts: 100% local system CJK + Monospace + cached Libertine Math (zero network needed)
\font\rmzh="Noto Sans CJK SC" at 9.8pt
\font\bfzh="Noto Sans CJK SC Bold" at 9.8pt
\font\smzh="Noto Sans CJK SC" at 8.3pt
\font\bfsm="Noto Sans CJK SC Bold" at 8.3pt
\font\tinyzh="Noto Sans CJK SC" at 7.5pt
\font\bftiny="Noto Sans CJK SC Bold" at 7.5pt
\font\chtitle="Noto Sans CJK SC Bold" at 14.5pt
\font\hizh="Noto Sans CJK SC Bold" at 13.0pt
\font\subzh="Noto Sans CJK SC Bold" at 11.5pt
\font\subsubzh="Noto Sans CJK SC Bold" at 10.3pt
\font\coverbig="Noto Sans CJK SC Bold" at 21pt
\font\coversub="Noto Sans CJK SC" at 11.5pt
\font\authorfont="Noto Sans CJK SC Bold" at 11.5pt
\font\ttinline="Noto Sans Mono CJK SC" at 8.0pt
\font\ttbox="Noto Sans Mono CJK SC" at 6.6pt

\renewcommand{\normalfont}{\rmzh}
\renewcommand{\normalsize}{\rmzh}
\renewcommand{\small}{\smzh}
\renewcommand{\footnotesize}{\smzh}
\renewcommand{\scriptsize}{\tinyzh}
\renewcommand{\bfseries}{\bfzh}
\renewcommand{\rmfamily}{\rmzh}
\renewcommand{\sffamily}{\rmzh}
\renewcommand{\ttfamily}{\ttinline}
\makeatletter
\renewcommand{\@makefnmark}{\hbox{\ensuremath{^{\@thefnmark}}}}
\makeatother

\XeTeXlinebreaklocale "zh"
\XeTeXlinebreakskip = 0pt plus 1pt

\definecolor{navybg}{HTML}{1B365D}
\definecolor{navyframe}{HTML}{122643}
\definecolor{accentblue}{HTML}{2B6CB0}
\definecolor{slatehdr}{HTML}{2D3748}
\definecolor{calloutbg}{HTML}{F0F7FF}
\definecolor{codebg}{HTML}{F7F9FC}
\definecolor{codeframe}{HTML}{4A5568}
\definecolor{outbg}{HTML}{F5FBF5}
\definecolor{outframe}{HTML}{2F855A}
\definecolor{rulegray}{HTML}{CBD5E0}

\pagestyle{fancy}
\fancyhf{}
\fancyhead[L]{\smzh\color{slatehdr} VLSI\_Shan (VLSI 2026) 零基础集成开关电源与数字协同 EDA 复现教程}
\fancyhead[R]{\smzh\color{slatehdr} """ + header_right + r"""}
\fancyfoot[C]{\smzh\thepage}
\renewcommand{\headrulewidth}{0.4pt}

\setlength{\parindent}{0pt}
\setlength{\parskip}{3pt}

\begin{document}
\rmzh
\renewcommand{\thefootnote}{\fnsymbol{footnote}}
"""


def compile_tex(tex_content: str, out_pdf_path: Path, build_dir: Path) -> Path:
    build_dir.mkdir(parents=True, exist_ok=True)
    tex_path = build_dir / (out_pdf_path.stem + ".tex")
    tex_path.write_text(tex_content, encoding="utf-8")

    env = os.environ.copy()
    if TECTONIC_CACHE:
        env["TECTONIC_CACHE_DIR"] = TECTONIC_CACHE
    if XDG_CACHE:
        env["XDG_CACHE_HOME"] = XDG_CACHE

    cmd = [TECTONIC_BIN, "--only-cached", str(tex_path), "--outdir", str(build_dir)]
    proc = subprocess.run(cmd, stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True, env=env)
    if proc.returncode != 0:
        print(proc.stdout[-3000:])
        raise RuntimeError(f"Tectonic PDF compilation failed for {out_pdf_path.name} (rc={proc.returncode})")

    built_pdf = build_dir / out_pdf_path.name
    out_pdf_path.parent.mkdir(parents=True, exist_ok=True)
    shutil.copy2(built_pdf, out_pdf_path)
    try:
        disp = str(out_pdf_path.relative_to(ROOT))
    except ValueError:
        disp = out_pdf_path.name
    print(f"[PDF] {disp} ({out_pdf_path.stat().st_size / (1024*1024):.2f} MB)")
    return out_pdf_path


def build_single_nb_pdf(nb_path: Path, out_pdf: Path, ch_idx: int = 7, header_right: Optional[str] = None) -> Path:
    """Compile an arbitrary notebook (e.g., Internal Full Ch07 PDF) cleanly."""
    build_root = eda.TMP_SIM_DIR / "pdf_build_single"
    if build_root.exists():
        shutil.rmtree(build_root)
    img_dir = build_root / "imgs"
    img_dir.mkdir(parents=True, exist_ok=True)
    blocks, cnt = render_chapter_cells(ch_idx, img_dir, standalone=True, nb_path_override=nb_path)
    hdr = header_right or f"Chapter {ch_idx:02d} | {AUTHOR_NAME} ({AUTHOR_AFFIL})"
    tex = latex_preamble(header_right=hdr) + "\n\n".join(blocks) + "\n\n\\end{document}\n"
    res = compile_tex(tex, out_pdf, build_root / "compile")
    shutil.rmtree(build_root, ignore_errors=True)
    print(f"[Done] Compiled standalone notebook PDF ({cnt} embedded notebook plots).")
    return res


def build_all_pdfs() -> Path:
    build_root = eda.TMP_SIM_DIR / "pdf_build"
    if build_root.exists():
        shutil.rmtree(build_root)
    img_dir = build_root / "_nb_imgs"
    img_dir.mkdir(parents=True, exist_ok=True)

    # ------------------------------------------------------------------
    # 1. Compile full merged 8-chapter PDF (Ch00-Ch07) into repository ROOT
    # ------------------------------------------------------------------
    all_blocks: List[str] = []
    total_imgs = 0
    num_chapters = len(eda.CHAPTER_SLUGS)
    for ch in range(0, num_chapters):
        blocks, cnt = render_chapter_cells(ch, img_dir, standalone=False)
        all_blocks.extend(blocks)
        total_imgs += cnt

    cover_and_toc = r"""
% ========================== COVER PAGE ==========================
\thispagestyle{empty}
\vspace*{0.6cm}
\begin{tcolorbox}[colback=navybg,colframe=navyframe,arc=5pt,boxrule=1.2pt,top=20pt,bottom=20pt,left=18pt,right=18pt]
{\color{white}\coverbig 零基础集成开关电源（IVR）与数字协同设计实战教程\par}
\vspace{8pt}
{\color{rulegray}\coversub 以 VLSI 2026《10-MHz Integrated Voltage Regulator with Cycle-Accurate and Lightweight Predictive Control Achieving 5-mV Off-Chip Droop》（Zhi, Shan, Qu et al.）为主线——从零原理到真实 28nm 物理流片与板级测试系统\par}
\end{tcolorbox}

\vspace{0.45cm}
\begin{center}
{\authorfont\color{navyframe} """ + AUTHOR_NAME + r"""\footnotemark[1] \quad (""" + AUTHOR_AFFIL + r""")}\par\vspace{4pt}
{\rmzh\color{slatehdr} Email: \href{mailto:""" + AUTHOR_EMAIL + r"""}{""" + AUTHOR_EMAIL + r"""} \quad$\cdot$\quad GitHub: \href{""" + REPO_URL + r"""}{""" + REPO_URL + r"""}}\par
\end{center}
\footnotetext[1]{""" + AUTHOR_FOOTNOTE + r"""}

\vspace{0.35cm}
\begin{tcolorbox}[colback=calloutbg,colframe=accentblue,leftrule=4pt,arc=3pt,top=9pt,bottom=9pt,left=12pt,right=12pt]
{\bfzh 面向读者}：传统数字芯片设计与计算机体系结构方向博士生（零模拟/电源前置假设，从行为仿真直抵 28nm 真实可流片系统与 PCB/FPGA 测试台）\par\smallskip
{\bfzh 全链路工业级 EDA 工具链}：Cadence Spectre 24.1 + Virtuoso IC23.1 + Innovus 21.13 + Voltus 21.14 + Xcelium 25.03 $\cdot$ Synopsys DC / PrimeTime / PrimePower $\cdot$ Siemens Calibre DRC/LVS/xRC $\cdot$ KiCad 8 + Artix-7 FPGA\par\smallskip
{\bfzh 复现成果与八章核心导览}：
\begin{itemize}[leftmargin=1.6em,itemsep=2.0pt,topsep=3pt]
\item {\bfzh 第 0 章（零基础 VR 零件拆箱、工作流程与多级全景）}：从焦耳热账单讲透 48V$\to$IBV$\to$PoL 多级架构与垂直供电，拆箱 LDO / SCVR / 同步与多相 Buck / 2LSCBC 四大拓扑，逐纳秒演练稳态 4 阶段与瞬态 5 时刻联动；
\item {\bfzh 第 1 章（28nm 功率级物理与效率）}：引入 Cadence Spectre ({\ttinline dc}/{\ttinline tran}) 与 28nm 1.8V BSIM4 PDK，实测 $R_{\mathrm{on}}$ vs $C_g$ 权衡与死区直通破坏实验，复现 Fig. 10 效率曲线（峰值 {\bfzh 91.3\%} @ 1.3 V，对标论文 90.1\%）；
\item {\bfzh 第 2 章（反馈控制与稳定性）}：引入 Spectre {\ttinline stb} ({\ttinline iprobe}) 实测 Type-II 相位裕度 {\bfzh 72.4$^\circ$}，复现 $D>0.5$ 次谐波振荡与斜坡补偿，复现 Fig. 8 被动压降 {\bfzh 48.9 mV}（论文 48 mV）；
\item {\bfzh 第 3 章（多级 RLC PDN 与 IIR）}：引入 Spectre {\ttinline ac} 复现 Fig. 5 四阶 PDN 频响与阶跃响应，划清 1st vs 2nd Droop 边界，Q14 硬件定点 IIR 精度 {\bfzh 0.095\% NRMSE}；
\item {\bfzh 第 4 章（带宽匹配预测与 RTL）}：引入 Cadence Xcelium 跑 18 工作负载 200-TD 迷你 xPU/NPU RTL，双目标带宽匹配 Lasso 以 {\bfzh 78 个无乘法器稀疏 TD} 将 $I_{\mathrm{Load}}$ 误差压至 {\bfzh 1.50\%}（论文 1.5\%），0-LSB 验证 {\ttinline xpp\_78td.v}；
\item {\bfzh 第 5 章（APE 原位校准）}：Spectre 混合信号闭环自愈与 Fig. 6 的 {\bfzh 20$\times$ 失配 + $\pm$20\% 噪声} 4 事件收敛（88.4\%，20 次 MC 均值 {\bfzh 91.3\%}），Xcelium 验证 {\ttinline ape\_iir\_cal.v}；
\item {\bfzh 第 6 章（行为级全系统联合仿真与审计）}：闭环复现 Fig. 8 片外压降 {\bfzh 47.1 mV $\to$ 4.0 mV}（论文 48 $\to$ 5 mV）、Fig. 9 2-GS/s 传感器 1st/2nd Droop，跑通 Xcelium RTL $\to$ Spectre 协同仿真与 14 项误差审计；
\item {\bfzh 第 7 章（28nm 物理实现、后仿签核与 JSSC 级实测系统）}：完整交付 {\bfzh 2.0$\times$2.0 mm QFN-64 真实可流片 AI SoC + 全晶体管定制 IVR GDSII}（Chipyard Rocket + 8$\times$8 Gemmini + 15 硬核 SRAM 经 DC$\to$Innovus 200 MHz 三角 STA 0 违例 + Voltus IR/EM 签核；14,334 器件定制 IVR 经 Virtuoso 版图 + Calibre 0 DRC / LVS CORRECT / xRC PEX 寄生闭合与闭环后仿），并配套可投产 {\bfzh 6 层 KiCad 8 测试 PCB + Artix-7 FPGA + Python 自动化测试台} 与面积归一化 FOM 全面对标！
\end{itemize}
\end{tcolorbox}

\clearpage
\renewcommand{\thefootnote}{\arabic{footnote}}
{\hizh\color{navyframe} 全书目录}\par\vspace{3pt}\noindent\textcolor{accentblue}{\rule{\linewidth}{0.7pt}}\par\vspace{2pt}
\begingroup
\setlength{\parskip}{0pt}
\smzh\setlength{\baselineskip}{11.0pt}
\makeatletter
\renewcommand*\l@section[2]{%
  \addpenalty\@secpenalty\addvspace{4.5pt plus 1pt}%
  \begingroup\parindent\z@\rightskip\@pnumwidth\parfillskip-\@pnumwidth
  \leavevmode\bfsm #1\nobreak\hfil\nobreak\hb@xt@\@pnumwidth{\hss #2}\par\endgroup}
\@starttoc{toc}
\makeatother
\endgroup
\rmzh
"""

    full_tex = latex_preamble() + cover_and_toc + "\n\n".join(all_blocks) + "\n\n\\end{document}\n"
    full_pdf = ROOT / "VLSI_Shan_Zero_to_One_VR_Tutorial.pdf"
    compile_tex(full_tex, full_pdf, build_root / "full")

    # ------------------------------------------------------------------
    # 2. Compile standalone per-chapter PDFs inside each ch0X_* folder
    # ------------------------------------------------------------------
    for ch in range(0, num_chapters):
        slug = eda.CHAPTER_SLUGS[ch]
        ch_img_dir = build_root / f"ch{ch:02d}_imgs"
        ch_img_dir.mkdir(parents=True, exist_ok=True)
        ch_blocks, _ = render_chapter_cells(ch, ch_img_dir, standalone=True)
        ch_tex = (
            latex_preamble(header_right=f"Chapter {ch:02d} | {AUTHOR_NAME} ({AUTHOR_AFFIL})")
            + "\n\n".join(ch_blocks)
            + "\n\n\\end{document}\n"
        )
        ch_pdf = eda.ch_dir(ch) / f"{slug}.pdf"
        compile_tex(ch_tex, ch_pdf, build_root / f"ch{ch:02d}")

    # Clean all temporary PDF build intermediates
    shutil.rmtree(build_root, ignore_errors=True)
    print(f"[Done] Compiled full book ({total_imgs} notebook plots) + {num_chapters} standalone chapter PDFs cleanly.")
    return full_pdf


if __name__ == "__main__":
    ap = argparse.ArgumentParser(description="Export VLSI_Shan Tutorial Notebooks to PDF via offline Tectonic.")
    ap.add_argument("--internal-nb", type=Path, default=None, help="Compile a single local/internal notebook (e.g. Ch07 Internal Full).")
    ap.add_argument("--out", type=Path, default=None, help="Output PDF path for --internal-nb.")
    ap.add_argument("--ch", type=int, default=7, help="Chapter number header for --internal-nb.")
    ap.add_argument("--header", type=str, default=None, help="Custom right-hand page header for --internal-nb.")
    args = ap.parse_args()
    if args.internal_nb is not None:
        if args.out is None:
            raise SystemExit("--out is required with --internal-nb")
        build_single_nb_pdf(args.internal_nb, args.out, ch_idx=args.ch, header_right=args.header)
    else:
        build_all_pdfs()
