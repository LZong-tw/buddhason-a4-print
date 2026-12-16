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


_FN = re.compile(r'<span class="fn"[^>]*>(.*?)</span>', re.S)


class Notes:
    """全文連續註號，以及「註文改放同頁另一欄」的安排。

    每條註依出現順序（第 1 列左、第 1 列右、第 2 列左…）得到編號 n；左右欄不再各自從 1 起算。
    place[n] 指定 n 的註文改掛在另一欄的哪個位置（註號仍留在原字後面）：
      ("rm", 列)   該欄第「列」列的起點
      ("before", m) / ("after", m)   緊貼在註 m 的註文之前／之後
    """

    def __init__(self, place=None):
        self.place = place or {}
        self.text, self.info = {}, {}
        self.n = 0

    def start(self):
        self.n = 0
        self.chars = {}
        self.at = {}
        for n, (kind, key) in sorted(self.place.items()):
            self.at.setdefault((kind, key), []).append(n)

    def hosted(self, kind, key):
        return "".join(r"\fnt{%d}{%s}" % (n, self.text.get(n, "")) for n in self.at.get((kind, key), ()))

    def para(self, p_html, row=0, col="E"):
        """段落 HTML（內含 <span class="fn">註</span>）→ 文字 + 註號 + 註文"""
        out, pos = [], 0
        for m in _FN.finditer(p_html):
            self.n += 1
            n = self.n
            self.text[n] = inline(m.group(1))
            self.chars[(row, col)] = self.chars.get((row, col), 0) + len(re.sub(r"<[^>]+>", "", p_html[pos:m.start()]))
            self.info[n] = (row, col, self.chars[(row, col)])      # 列、欄、在該格經文中的字數位置
            out.append(inline(p_html[pos:m.start()]))
            out.append(r"\fnm{%d}" % n + self.hosted("before", n))
            if n not in self.place:
                out.append(r"\fnt{%d}{%s}" % (n, self.text[n]))
            out.append(self.hosted("after", n))
            pos = m.end()
        self.chars[(row, col)] = self.chars.get((row, col), 0) + len(re.sub(r"<[^>]+>", "", p_html[pos:]))
        out.append(inline(p_html[pos:]))
        return "".join(out)


def note_height(tex, width=260.8, lead=13.0):
    """估計一條註文在欄寬下的高度（pt）：只用來決定要不要搬，搬完一律以實際編譯結果驗證。"""
    h = 0
    for i, part in enumerate(tex.split(r"\par ")):
        t = re.sub(r"\\[a-zA-Z]+\{?|[{}]", "", part)
        w = sum(9.0 if ord(c) > 0x2E7F else 5.1 for c in t) + (9 if i == 0 else 0)
        h += max(1, -(-w // width)) * lead
    return h


PREAMBLE = r"""
\documentclass[11pt,a4paper]{article}
\usepackage[a4paper,top=9mm,bottom=13mm,left=11mm,right=9mm,footskip=6mm]{geometry}
\usepackage{fontspec}
\usepackage{xeCJK}
\usepackage{paracol}
\usepackage{multicol}
\usepackage{needspace}
\usepackage{xcolor}
\usepackage{fancyhdr}
\usepackage{lastpage}
\setmainfont{DejaVu Serif}
\setsansfont{DejaVu Sans}
\setCJKmainfont{Noto Serif CJK TC}
\setCJKsansfont{Noto Sans CJK TC}
\xeCJKsetup{AutoFallBack=true}
% 罕用字（CJK 擴展 B 區，如 MA104 的「𣘤」U+23624）主字型沒有時，退而使用花園明朝 B（fonts-hanazono）；
% 系統沒裝就略過，缺字會在建置時以「警告[缺字]」提示。
\IfFontExistsTF{HanaMinB}{\setCJKfallbackfamilyfont{\CJKrmdefault}{HanaMinB}}{}
% 圈號數字 ①–⑳、㉑–㊿ 交給中文字型：DejaVu 只有 ①–⑩，⑪ 以後會變成空白（缺字）
\xeCJKDeclareCharClass{CJK}{"2460 -> "2473, "3251 -> "325F, "32B1 -> "32BF}
\linespread{1.25}
\setlength{\parindent}{2em}
\setlength{\parskip}{0.2em}
\setlength{\columnsep}{6mm}
\setlength{\columnseprule}{0.4pt}
\pagestyle{fancy}\fancyhf{}
\renewcommand{\headrulewidth}{0pt}
\cfoot{\sffamily\scriptsize %(footer)s\ \ --\ \ \thepage\,/\,\pageref{LastPage}}
% 頁尾註：無襯線、9pt、灰色細線，與經文區隔
% 註文行距 13pt（原為 12.5pt×\linespread 1.25 ≈ 15.6pt）：字級不變，註釋區較緊湊
\renewcommand{\footnotesize}{\linespread{1}\fontsize{9}{13}\selectfont}
% 註釋區可用到整欄高（LaTeX 預設上限 8in）。超過上限的註會被延到後頁，
% paracol 再把延後的註放進另一欄／前一頁——實測 MA102～105 共 38 條註文不在註號那頁。
\dimen\footins=\textheight
% 註釋線本身必須不佔高度（LaTeX 的假設）；原本的 1mm＋線＋1mm 沒被算進版面，欄底會超出版心約 2～6pt。
% 改把這 6.29pt 併入 \skip\footins，外觀相同，但 TeX 會把它算進去。
\setlength{\skip\footins}{16.29pt plus 4pt minus 2pt}
\renewcommand{\footnoterule}{\kern-3.445pt\hrule width\columnwidth height .6pt\kern2.845pt}
\footnotelayout{c}
% 版面自檢：列起點與註號／註文所在頁寫入 .aux（build.py 讀取，用來對齊分頁並檢查註釋是否同頁）
\newcommand{\RM}[4]{}\newcommand{\RE}[4]{}\newcommand{\PE}[2]{}\newcommand{\FM}[2]{}\newcommand{\FT}[3]{}
\makeatletter
\newcommand{\rowmark}[2]{\pdfsavepos\write\@auxout{\string\RM{#1}{#2}{\thepage}{\the\pdflastypos}}}
\newcommand{\paraend}{\pdfsavepos\write\@auxout{\string\PE{\thepage}{\the\pdflastypos}}}
\newcommand{\rowend}[2]{\pdfsavepos\write\@auxout{\string\RE{#1}{#2}{\thepage}{\the\pdflastypos}}}
\renewcommand\@makefnmark{\hbox{%
  \edef\x{\write\@auxout{\string\FM{\@thefnmark}{\noexpand\thepage}}}\x\@textsuperscript{\normalfont\@thefnmark}}}
\renewcommand\@makefntext[1]{\sffamily\footnotesize\noindent
  \pdfsavepos\edef\x{\write\@auxout{\string\FT{\@thefnmark}{\noexpand\thepage}{\noexpand\the\pdflastypos}}}\x\hbox{\@textsuperscript{\normalfont\@thefnmark}}\,#1}
% 註號全文連續（由 texout.py 直接給號，不靠 LaTeX 計數器——paracol 的計數器是每欄各一份）
\newcommand{\fnm}[1]{\footnotemark[#1]}
\newcommand{\fnt}[2]{\footnotetext[#1]{#2}}
\makeatother
\newcommand{\rown}[1]{{\sffamily\bfseries\footnotesize [#1]\,}}
\newcommand{\xref}[1]{{\sffamily\scriptsize\color[gray]{.3}\interlinepenalty10000 #1\par}\nopagebreak}
\begin{document}
\sloppy
"""


NOTE_HINT = "註釋：編號全文連續（不分左右欄）；註文印在註號那一頁的頁底，可能在左欄，也可能在右欄，請依號碼找。"


def render(ma, mn, rows, ea, pali_lines, meta, cell_paras, dedupe, breaks=(), place=None):
    """回傳 (tex 原始碼, Notes)。先空跑一次取得所有註文（搬到另一欄的註文可能出現在它的註號之前）。"""
    N = Notes(place)
    for final in (False, True):
        N.start()
        tex = _render(N, ma, mn, rows, ea, pali_lines, meta, cell_paras, dedupe, breaks)
    return tex, N


def _render(N, ma, mn, rows, ea, pali_lines, meta, cell_paras, dedupe, breaks):
    L = [PREAMBLE.replace("%(footer)s", esc(meta["footer"]))]
    L.append(r"{\sffamily\bfseries\Large %s}\hfill{\sffamily\footnotesize %s}\par" % (esc(meta["title"]), esc(meta["sub"])))
    L.append(r"{\sffamily\scriptsize %s}\par" % esc(meta["head"]))
    L.append(r"{\sffamily\fontsize{6.5}{8}\selectfont\color[gray]{.25} %s\par %s}\par\vspace{1mm}\hrule\vspace{1mm}" % (esc(meta["license"]), esc(NOTE_HINT)))
    L.append(r"\begin{paracol}{2}")
    L.append(r"{\sffamily\bfseries\small %s}\switchcolumn{\sffamily\bfseries\small %s}\switchcolumn*" % (esc("北傳　" + ma["title"]), esc("南傳　" + mn["title"])))
    for i, (lr, rr, ln, rn) in enumerate(rows, 1):
        left = cell_paras(ma, lr)
        left_join = "".join(left)
        right = [dedupe(p, left_join) for p in cell_paras(mn, rr)]
        if i in breaks:  # build.py 發現此列左右起點不同頁：兩欄一起換頁
            L.append(r"\clearpage")
        L.append(r"\noindent\rowmark{%d}{L}%s\rown{%d}" % (i, N.hosted("rm", (i, "L")), i))
        if ln:
            L.append(r"\xref{%s}" % esc(ln))
        L += [N.para(p, i, "L") + r"\par" for p in left]
        if left:
            L.append(r"\rowend{%d}{L}" % i)
        L.append(r"\switchcolumn")
        rc = ([r"\xref{%s}" % esc(rn)] if rn else []) + [N.para(p, i, "R") + r"\par" for p in right]
        if rc:
            rc[0] = r"\leavevmode\rowmark{%d}{R}%s" % (i, N.hosted("rm", (i, "R"))) + rc[0]
        if right:
            rc.append(r"\rowend{%d}{R}" % i)
        L += rc
        L.append(r"\switchcolumn*")
    L.append(r"\end{paracol}\paraend")
    for s in ea:
        L.append(r"\vspace{2mm}{\sffamily\bfseries\small %s}\ {\sffamily\scriptsize %s}\par" % (esc(s["title"]), esc(s["sub"])))
        for ind, p in s["paras"]:
            L.append(N.para(p) + r"\par")
    if pali_lines:
        # multicols 會把 \emergencystretch 設回 8pt，長複合詞排不進去就整行凸出欄外（Overfull）；
        # 這裡放寬回 3em，並允許行尾最多留 2em（巴利語長詞多，硬要齊右會出現很鬆的行）
        L.append(r"\par\vspace{3mm}\small\setlength{\parindent}{0pt}\begin{multicols}{2}[{\sffamily\bfseries\normalsize 巴利語經文}\vspace{1mm}][8\baselineskip]\emergencystretch=3em\rightskip=0pt plus 2em\relax")
        L += [esc(t) + r"\par" for t in pali_lines]
        L.append(r"\end{multicols}")
    L.append(r"\end{document}")
    return "\n".join(L)


def render_single(sutras, meta):
    """沒有南傳對應（如舊版頁面 MA108）：單欄依序排列，頁尾註與對讀版相同樣式。"""
    L = [PREAMBLE.replace("%(footer)s", esc(meta["footer"]))]
    L.append(r"{\sffamily\bfseries\Large %s}\hfill{\sffamily\footnotesize %s}\par" % (esc(meta["title"]), esc(meta["sub"])))
    L.append(r"{\sffamily\scriptsize %s}\par" % esc(meta["head"]))
    L.append(r"{\sffamily\fontsize{6.5}{8}\selectfont\color[gray]{.25} %s}\par\vspace{1mm}\hrule\vspace{1mm}" % esc(meta["license"]))
    N = Notes()
    N.start()
    for s in sutras:
        L.append(r"\vspace{2mm}{\sffamily\bfseries\small %s}\ {\sffamily\scriptsize %s}\par" % (esc(s["title"]), esc(s["sub"])))
        for ind, p in s["paras"]:
            L.append(N.para(p) + r"\par")
    L.append(r"\end{document}")
    return "\n".join(L)
