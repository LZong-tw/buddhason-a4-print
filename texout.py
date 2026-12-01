"""LaTeX(paracol + xeCJK)後端：與 HTML/WeasyPrint 後端共用同一份解析結果與對照表。"""
import re

_ESC = {"\\": r"\textbackslash{}", "&": r"\&", "%": r"\%", "$": r"\$", "#": r"\#", "_": r"\_",
        "{": r"\{", "}": r"\}", "~": r"\textasciitilde{}", "^": r"\textasciicircum{}"}


def esc(t):
    return "".join(_ESC.get(c, c) for c in t)


def inline(html):
    """含 <br>/<sup> 等簡單標記的 HTML 片段 → LaTeX 文字"""
    html = re.sub(r"<br\s*/?>", "\x00", html, flags=re.I)
    html = re.sub(r"</?b>", lambda m: "\x01" if m.group(0) == "<b>" else "\x02", html, flags=re.I)
    html = re.sub(r"<[^>]+>", "", html)
    import html as H
    html = H.unescape(html)
    return esc(html).replace("\x00", r"\par ").replace("\x01", r"\textbf{").replace("\x02", "}")


def para(p_html):
    """段落 HTML（內含 <span class="fn">註</span>）→ 文字 + \\footnote{}"""
    out, pos = [], 0
    for m in re.finditer(r'<span class="fn"[^>]*>(.*?)</span>', p_html, flags=re.S):
        out.append(inline(p_html[pos:m.start()]))
        out.append(r"\footnote{" + inline(m.group(1)) + "}")
        pos = m.end()
    out.append(inline(p_html[pos:]))
    return "".join(out)


PREAMBLE = r"""
\documentclass[11pt,a4paper]{article}
\usepackage[a4paper,top=9mm,bottom=13mm,left=11mm,right=9mm,footskip=6mm]{geometry}
\usepackage{fontspec}
\usepackage{xeCJK}
\usepackage{paracol}
\usepackage{multicol}
\usepackage{xcolor}
\usepackage{fancyhdr}
\usepackage{lastpage}
\setmainfont{DejaVu Serif}
\setsansfont{DejaVu Sans}
\setCJKmainfont{Noto Serif CJK TC}
\setCJKsansfont{Noto Sans CJK TC}
\xeCJKsetup{AutoFallBack=true}
\linespread{1.25}
\setlength{\parindent}{2em}
\setlength{\parskip}{0.2em}
\setlength{\columnsep}{6mm}
\setlength{\columnseprule}{0.4pt}
\pagestyle{fancy}\fancyhf{}
\renewcommand{\headrulewidth}{0pt}
\cfoot{\sffamily\scriptsize %(footer)s\ \ --\ \ \thepage\,/\,\pageref{LastPage}}
% 頁尾註：無襯線、9pt、灰色細線，與經文區隔
\renewcommand{\footnotesize}{\fontsize{9}{12.5}\selectfont}
\renewcommand{\footnoterule}{\vspace*{1mm}\hrule width\columnwidth height .6pt\vspace*{1mm}}
\makeatletter
\renewcommand\@makefntext[1]{\sffamily\footnotesize\noindent\@makefnmark\,#1}
\makeatother
\footnotelayout{c}
\newcommand{\rown}[1]{{\sffamily\bfseries\footnotesize [#1]\,}}
\newcommand{\xref}[1]{{\sffamily\scriptsize\color[gray]{.3}#1}\par}
\begin{document}
\sloppy
"""


def render(ma, mn, rows, ea, pali_lines, meta, cell_paras, dedupe):
    L = [PREAMBLE.replace("%(footer)s", esc(meta["footer"]))]
    L.append(r"{\sffamily\bfseries\Large %s}\hfill{\sffamily\footnotesize %s}\par" % (esc(meta["title"]), esc(meta["sub"])))
    L.append(r"{\sffamily\scriptsize %s}\par" % esc(meta["head"]))
    L.append(r"{\sffamily\fontsize{6.5}{8}\selectfont\color[gray]{.25} %s}\par\vspace{1mm}\hrule\vspace{1mm}" % esc(meta["license"]))
    L.append(r"\begin{paracol}{2}")
    L.append(r"{\sffamily\bfseries\small %s}\switchcolumn{\sffamily\bfseries\small %s}\switchcolumn*" % (esc("北傳　" + ma["title"]), esc("南傳　" + mn["title"])))
    for i, (lr, rr, ln, rn) in enumerate(rows, 1):
        left = cell_paras(ma, lr)
        left_join = "".join(left)
        right = [dedupe(p, left_join) for p in cell_paras(mn, rr)]
        L.append(r"\noindent\rown{%d}" % i)
        if ln:
            L.append(r"\xref{%s}" % esc(ln))
        L += [para(p) + r"\par" for p in left]
        L.append(r"\switchcolumn")
        if rn:
            L.append(r"\xref{%s}" % esc(rn))
        L += [para(p) + r"\par" for p in right]
        L.append(r"\switchcolumn*")
    L.append(r"\end{paracol}")
    for s in ea:
        L.append(r"\vspace{2mm}{\sffamily\bfseries\small %s}\ {\sffamily\scriptsize %s}\par" % (esc(s["title"]), esc(s["sub"])))
        for ind, p in s["paras"]:
            L.append(para(p) + r"\par")
    if pali_lines:
        L.append(r"\clearpage{\sffamily\bfseries 巴利語經文}\par\small\setlength{\parindent}{0pt}\begin{multicols}{2}")
        L += [esc(t) + r"\par" for t in pali_lines]
        L.append(r"\end{multicols}")
    L.append(r"\end{document}")
    return "\n".join(L)
