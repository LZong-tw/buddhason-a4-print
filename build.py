#!/usr/bin/env python3
"""把 agama.buddhason.org 的 MA100 頁面轉成適合 A4 列印的 HTML / PDF。

用法:  python3 build.py [MA100] [--pdf]
需要:  python3, beautifulsoup4, lxml, curl;  --pdf 另需 weasyprint(>=62, 頁尾註)
"""
import os, re, subprocess, sys
from pathlib import Path
from bs4 import BeautifulSoup
import fetcher

# 讓輸出可重現（同樣輸入 → 逐位元組相同的 PDF），避免每次重建都在 git 產生無意義的 diff。
# 固定時間戳預設為 2026-12-01 00:00 UTC；可用環境變數 SOURCE_DATE_EPOCH 覆蓋。
os.environ.setdefault("SOURCE_DATE_EPOCH", "1796083200")
os.environ.setdefault("FORCE_SOURCE_DATE", "1")

BASE = fetcher.BASE
_raw = next((a for a in sys.argv[1:] if not a.startswith("-")), "MA100")
PREFIX, SID = fetcher.parse_id(_raw)           # 補零寬度依各部而異：MA099 / SA0001 / DA01 / AA001
ROOT = Path(__file__).parent
CACHE, OUT = ROOT / "cache", ROOT / "output"
OUT.mkdir(exist_ok=True)
F = fetcher.Fetcher(CACHE)


def fetch(url, name, expect=None):
    return F.get(url, name, expect=expect)


if "--plan" in sys.argv:
    # 只估算需要的網路請求，不發出任何請求
    need = []
    if not F.cached(f"{SID}.htm"):
        need.append(f"{SID}.htm")
    else:
        nums = {int(x) // 100 for x in re.findall(r"note\(this,(\d+)\)", (CACHE / f"{SID}.htm").read_text(encoding="utf-8-sig", errors="replace"))}
        need += [f"note{n}.htm" for n in sorted(nums) if not F.cached(f"note{n}.htm")]
    if not F.cached("robots.txt"):
        need.insert(0, "robots.txt")
    d = 60
    print(f"{SID}: 需要 {len(need)} 次網路請求 {need}，依 crawl-delay={d}s 約 {len(need) * d // 60} 分鐘"
          + ("（頁面尚未快取，註釋檔數量待頁面抓到後才知道）" if not F.cached(f"{SID}.htm") else ""))
    sys.exit(0)


page = fetch(fetcher.page_url(SID), f"{SID}.htm", expect=('id="center"', "note(this,"))   # 經文頁必有 #center；否則視為非預期內容
soup = BeautifulSoup(page, "lxml")
_notes_files = {}


def global_note(n):
    f = n // 100
    if f not in _notes_files:
        _notes_files[f] = BeautifulSoup(fetch(f"{BASE}/note/note{f}.htm", f"note{f}.htm", expect="id=div"), "lxml")
    el = _notes_files[f].find(id=f"div{n}")
    return clean(el) if el else f"(註 {n} 取不到)"


def clean(el):
    """註釋內容：去掉連結，保留換行"""
    s = "".join(str(c) for c in el.contents)
    s = re.sub(r"</?a[^>]*>", "", s)
    return s.strip()


comp = {}
used_comp = set()
for sp in soup.select("div.comp span[id^=note]"):
    comp[int(sp["id"][4:])] = clean(sp)


def render_line(line_html, notes):
    """把一行 HTML 轉成正文，滑鼠註釋 → 上標編號。notes: {global_id: seq}"""
    s = BeautifulSoup(line_html, "lxml")
    for a in s.find_all("a"):
        m = re.search(r"(note|local)\(this,(\d+)\)", a.get("onmouseover", ""))
        if not m:
            a.unwrap(); continue
        kind, n = m.group(1), int(m.group(2))
        txt = ("" if "--list" in sys.argv else global_note(n)) if kind == "note" else comp.get(n, "")
        used_comp.add(n) if kind == "local" else None
        a.replace_with(BeautifulSoup(a.get_text() + f'<span class="fn" data-g="{kind[0]}{n}">{txt}</span>', "html.parser"))
    body = s.body.decode_contents() if s.body else s.decode_contents()
    return body.strip()


def split_lines(div):
    inner = "".join(str(c) for c in div.contents)
    return re.split(r"<br\s*/?>", inner, flags=re.I)


def sutras_from(div, cls):
    out, cur = [], None
    if div is None:          # 該頁沒有這一區（例如沒有南傳）
        return out
    for line in split_lines(div):
        t = BeautifulSoup(line, "lxml")
        name = t.select_one("span.sutra_name")
        if name:
            sub = t.get_text().replace(name.get_text(), "", 1).strip()
            cur = dict(cls=cls, title=name.get_text().strip(), sub=sub, paras=[], notes={})
            out.append(cur); continue
        txt = t.get_text().replace("　", "").strip()
        if not txt or cur is None:
            continue
        indent = line.lstrip().startswith("　") or line.lstrip().startswith("　")
        cur["paras"].append((indent, render_line(line, cur["notes"])))
    return out


def legacy_agama_div(soup):
    """舊版頁面（無 ExtJS 版面、無 div#center，如 MA108）：北傳全文在 form 內、標題用 <u>、南傳為「無」。
    轉成與新版相同的 div.agama，讓同一套解析可用。"""
    form = soup.select_one("form[name=search_form]")
    if form is None:
        return None
    html = "".join(str(c) for c in form.contents).split('<div style="display: none">')[0]
    html = html.replace("<u>", '<span class="sutra_name">').replace("</u>", "</span>")
    return BeautifulSoup(f'<div class="agama">{html}</div>', "lxml").select_one("div.agama")


LEGACY = soup.select_one("div#center") is None
sutras = []
sutras += sutras_from(legacy_agama_div(soup) if LEGACY else soup.select_one("div#center div.agama"), "agama")
sutras += sutras_from(soup.select_one("div#center div.nikaya"), "nikaya")
pali = None if "--no-pali" in sys.argv else soup.select_one("div#center div.pali")
if LEGACY:
    _form = soup.select_one("form[name=search_form]")
    _ft = _form.get_text("\n") if _form else ""
    subject = next((l.strip() for l in _ft.splitlines() if l.strip().startswith("關涉主題")), "")
    heads = [h.strip() for h in re.findall(r"(?:北傳|南傳):[^\n]+", _ft)]
else:
    subject = (soup.select_one("span.subject") or soup.new_tag("x")).get_text()
    heads = [x.get_text() for x in soup.select("div#north span.agama, div#north span.nikaya")]
page_title = soup.title.get_text()


# 比對註 4（sukhavihāritaro）內文沒有連結：掛在南傳「更有樂住處」第一次出現處
done = False
for st in sutras:
    if st["cls"] != "nikaya" or 4 not in comp:
        continue
    for i, (ind, p) in enumerate(st["paras"]):
        if not done and "更有樂住處" in p:
            st["paras"][i] = (ind, p.replace("更有樂住處", f'更有樂住處<span class="fn">{comp[4]}</span>', 1))
            used_comp.add(4); done = True
rest = [k for k in sorted(comp) if k not in used_comp]

def plain_len(p):
    return len(re.sub(r"<[^>]+>", "", re.sub(r'<span class="fn".*?</span>', "", p, flags=re.S)).replace("\u3000", "").strip())


def auto_align(ma, mn, tol=0.025, minc=120):
    """依累計字數比例把兩部經的段落單調對齊（近似，非語意對齊）。
    兩經內容順序不同、或一方有大段獨有內容時會錯位——此時請寫 alignments/<經號>.json。"""
    a = [plain_len(p) for _, p in ma["paras"]]
    b = [plain_len(p) for _, p in mn["paras"]]
    Ta, Tb = max(sum(a), 1), max(sum(b), 1)
    na, nb = len(a), len(b)
    rows, i, j = [], 0, 0
    while i < na or j < nb:
        si, sj = i, j
        if i < na: i += 1
        if j < nb: j += 1
        while True:
            A, B = sum(a[:i]) / Ta, sum(b[:j]) / Tb
            la, lb = sum(a[si:i]), sum(b[sj:j])
            if i >= na and j >= nb:
                break
            if A < B - tol and i < na:
                i += 1
            elif B < A - tol and j < nb:
                j += 1
            elif (la < minc or lb < minc) and (i < na or j < nb):
                if i < na: i += 1
                if j < nb: j += 1
            else:
                break
        rows.append(((si, i - 1) if i > si else None, (sj, j - 1) if j > sj else None, "", ""))
    return rows


def load_align(sid):
    p = ROOT / "alignments" / f"{sid}.json"
    if not p.exists():
        return None
    import json
    return json.loads(p.read_text(encoding="utf-8"))["rows"]


def _rng(v):
    """段落範圍：[起, 迄]；單段可寫 [k]（視為 [k, k]）。"""
    if not v:
        return None
    return (v[0], v[0]) if len(v) == 1 else tuple(v[:2])


def check_align(rows, ma, mn):
    """對照表自動檢查（只警告，不中止）：漏段、重複、順序倒退、寫死的列號、範圍不合法。
    刻意為對讀而移動的南傳／北傳段，在該列設 mn_moved／ma_moved 並於備註說明原序位置，檢查就不會把它當順序倒退。"""
    warns = []
    for side, st in (("ma", ma), ("mn", mn)):
        n, seen = len(st["paras"]), {}
        prev_end = -1
        for i, r in enumerate(rows, 1):
            g = _rng(r.get(side))
            if not g:
                continue
            if g[0] > g[1] or g[0] < 0 or g[1] >= n:
                warns.append(f"第 {i} 列 {side.upper()} 範圍 {g} 不合法（該經共 {n} 段，索引 0–{n - 1}）")
                continue
            for k in range(g[0], g[1] + 1):
                seen.setdefault(k, []).append(i)
            if not r.get(side + "_moved"):
                if g[0] <= prev_end:
                    warns.append(f"第 {i} 列的 {side.upper()} 段 {g[0]}–{g[1]} 在順序上不在前面已出現的段之後；"
                                 f"若是為對讀而刻意移動，請設 {side}_moved 並在備註說明該段在原經的位置")
                prev_end = max(prev_end, g[1])
        miss = [k for k in range(n) if k not in seen]
        if miss:
            warns.append(f"{side.upper()} 段 {miss} 沒有被任何一列涵蓋（經文會漏印）")
        for k, v in seen.items():
            if len(v) > 1:
                warns.append(f"{side.upper()} 段 {k} 在第 {v} 列重複出現（本工具不重複印同一段）")
    for i, r in enumerate(rows, 1):
        for key in ("ma_note", "mn_note"):
            if re.search(r"第\s*\d+\s*列", r.get(key, "") or ""):
                warns.append(f"第 {i} 列 {key} 寫死了列號，拆併列後會過期；請改用 {{row:標籤}}")
    for w in warns:
        print(f"警告[對照表 {SID}]：{w}", file=sys.stderr)
    return warns


def finalize_align(rows, ma, mn):
    """1) 列標籤：備註中的 {row:標籤} 換成實際列號（拆併列後不會過期）。
    2) 備註來源：*_note_by = text(經文原有) 的備註必須真的出現在該列經文中，否則降級為編者並警告。"""
    labels = {r["label"]: i for i, r in enumerate(rows, 1) if r.get("label")}

    def sub(note):
        def rep(m):
            if m.group(1) not in labels:
                sys.exit(f"{SID}：備註引用了不存在的列標籤 {{row:{m.group(1)}}}（現有標籤：{sorted(labels)}）")
            return f"第 {labels[m.group(1)]} 列"
        return re.sub(r"\{row:([^}]+)\}", rep, note or "")

    def mk(note, by, st, g):
        if not note:
            return ""
        if by == "text":
            txt = "".join(plain_text(p) for _, p in st["paras"][g[0]:g[1] + 1]) if g else ""
            if note in txt:
                return f"〔經文原有〕{note}"
            print(f"警告：{SID} 備註「{note}」標為經文原有，但在該列經文中找不到；改標為編者判斷", file=sys.stderr)
        return f"〔編者〕{note}"

    out = []
    for r in rows:
        lr, rr = _rng(r.get("ma")), _rng(r.get("mn"))
        out.append((lr, rr, mk(sub(r.get("ma_note")), r.get("ma_note_by", "editor"), ma, lr),
                    mk(sub(r.get("mn_note")), r.get("mn_note_by", "editor"), mn, rr)))
    return out


def plain_text(p):
    return re.sub(r"<[^>]+>", "", re.sub(r'<span class="fn".*?</span>', "", p, flags=re.S))


ALIGN_ROWS = None if "--auto" in sys.argv else load_align(SID)
AUTO = False
HUMAN = bool(ALIGN_ROWS) or not any(x["cls"] == "nikaya" for x in sutras)   # 沒有南傳就無對照可審      # 有人工對照表才算「已審」；否則輸出到 output/auto/（成品仍入版控，但目錄名標明未經人工檢查）


def cell(s, rng, note):
    h = []
    if note:
        h.append(f'<p class="xref">{note}</p>')
    if rng:
        for ind, p in s["paras"][rng[0]:rng[1] + 1]:
            h.append(f'<p class="{"i" if ind else "h"}">{p}</p>')
    return "".join(h)


def dedupe(right, left):
    """同一列左欄已有的註釋，右欄不再重複(兩經常引用同一名相註)"""
    seen = set(re.findall(r'data-g="([nl]\d+)"', left))
    return re.sub(r'<span class="fn" data-g="([nl]\d+)">.*?</span>',
                  lambda m: "" if m.group(1) in seen else m.group(0), right, flags=re.S)


_ctr = [0]


def extract(cell_html, bucket):
    """把儲存格內的註釋抽成上標編號，內容收進 bucket（每列之後印出）"""
    def sub(m):
        _ctr[0] += 1
        bucket.append((_ctr[0], m.group(1)))
        return f'<sup class="n">{_ctr[0]}</sup>'
    return re.sub(r'<span class="fn" data-g="[nl]\d+">(.*?)</span>', sub, cell_html, flags=re.S)


def parallel_html(ma, mn, rows):
    h = [f'<table class="par"><colgroup><col class="cn"><col><col></colgroup><thead><tr><th></th><th>北傳　{ma["title"]}</th><th>南傳　{mn["title"]}</th></tr></thead><tbody>']
    for i, (lr, rr, ln, rn) in enumerate(rows, 1):
        L = cell(ma, lr, ln)
        R = dedupe(cell(mn, rr, rn), L)
        notes = []
        L, R = extract(L, notes), extract(R, notes)
        h.append(f'<tr class="t"><td class="rn">{i}</td><td>{L}</td><td>{R}</td></tr>')
        if notes:
            items = "".join(f'<li><b>{n}.</b> {t}</li>' for n, t in notes)
            h.append(f'<tr class="nt"><td></td><td colspan="2"><div class="nl">註釋</div><ul>{items}</ul></td></tr>')
    h.append("</tbody></table>")
    return "\n".join(h)


if "--list" in sys.argv:
    # 輔助人工對照：列出每部經的段落索引
    for st in sutras:
        print(f"== [{st['cls']}] {st['title']}  ({len(st['paras'])} 段)")
        for i, (_, p) in enumerate(st["paras"]):
            t = re.sub(r"<[^>]+>", "", re.sub(r'<span class="fn".*?</span>', "", p, flags=re.S))
            print(f"{i:3d} {len(t):4d}字  {t[:36]}")
    sys.exit(0)


def sutra_html(s):
    h = [f'<section class="sutra {s["cls"]}">',
         f'<h2>{s["title"]}</h2><p class="sub">{s["sub"]}</p>']
    for indent, p in s["paras"]:
        h.append(f'<p class="{"i" if indent else "h"}">{p}</p>')
    h.append("</section>")
    return "\n".join(h)


ma = next(x for x in sutras if x["cls"] == "agama")
_mns = [x for x in sutras if x["cls"] == "nikaya"]


def merge_nikaya(mns):
    """一頁可對應多部南傳經（如 SA1 ↔ SN22.12/13/14/51）：合併為一欄，每部前加粗體小標"""
    if not mns:
        return None
    if len(mns) == 1:
        return mns[0]
    paras = []
    for st in mns:
        paras.append((False, f"<b>{st['title']}</b>"))
        paras += st["paras"]
    return dict(cls="nikaya", title=f"{mns[0]['title']} 等 {len(mns)} 經", sub="", paras=paras, notes={})


mn = merge_nikaya(_mns)
ea = [x for x in sutras if x is not ma and x["cls"] == "agama"]   # 同頁其他北傳經(如 MA100 之後的增壹 41.1)
if mn and ALIGN_ROWS:
    if "--list" not in sys.argv:
        check_align(ALIGN_ROWS, ma, mn)
    ALIGN_ROWS = finalize_align(ALIGN_ROWS, ma, mn)
if mn and not ALIGN_ROWS:
    ALIGN_ROWS, AUTO = auto_align(ma, mn), True

_subj = subject.replace("關涉主題：", "").strip()
HEAD_SUBJ = f"　｜　關涉主題：{_subj}" if _subj else ""     # 站方沒給主題時不印空標籤
LICENSE_LINE = ("經文、標點、註釋、比對：莊春江讀經站，CC BY-NC-SA 4.0（姓名標示－非商業性－相同方式分享）；"
                "本版僅變更版面排列（改作），亦以相同授權釋出。https://creativecommons.org/licenses/by-nc-sa/4.0/deed.zh-hant")
body = [f'<header class="cover"><h1>{page_title}　<small>{("南北傳對讀（自動近似對齊：依字數比例，非語意對齊）" if AUTO else "南北傳逐段對讀") if (mn and ALIGN_ROWS) else "依序排版"}</small></h1>'
        f'<p>{" ／ ".join(heads)}{HEAD_SUBJ}</p>'
        f'<p class="src">{LICENSE_LINE}</p><p class="src">來源：莊春江讀經站 {fetcher.page_url(SID)}　‧　版式重排僅供個人閱讀列印{("　‧　左右對應為依字數比例的自動近似，請勿當作權威對照" if AUTO else "　‧　左右對應為人工依內容分組，非逐字對齊") if ALIGN_ROWS else ""}</p></header>']
if not HUMAN:
    OUT = OUT / "auto"
    OUT.mkdir(parents=True, exist_ok=True)
if mn and ALIGN_ROWS:
    body.append(parallel_html(ma, mn, ALIGN_ROWS))
    for x in ea:
        body.append(sutra_html(x))
else:
    for x in sutras:
        body.append(sutra_html(x))
if rest:
    body.append('<section class="rest"><h3>南北傳比對（補充）</h3>' + "".join(f"<p>{comp[k]}</p>" for k in rest) + "</section>")
if pali:
    body.append('<section class="sutra pali"><h2>巴利語經文</h2><p class="sub">(台灣嘉義法雨道場流通的 word 版本)</p>')
    for line in split_lines(pali)[1:]:
        t = BeautifulSoup(line, "lxml").get_text().replace("　", " ").strip()
        if t:
            body.append(f"<p>{t}</p>")
    body.append("</section>")

css = (ROOT / "print.css").read_text(encoding="utf-8")
html = f'<!doctype html><html lang="zh-Hant"><head><meta charset="utf-8"><title>{page_title}</title><style>{css}</style></head><body>' + "\n".join(body) + "</body></html>"
(OUT / f"{SID}_A4.html").write_text(html, encoding="utf-8")
print("wrote", OUT / f"{SID}_A4.html")

if "--tex" in sys.argv and not mn:
    # 沒有南傳對應的頁面：單欄，頁尾註照常
    import texout
    (OUT / f"{SID}_A4_tex.aux").unlink(missing_ok=True)  # 舊版 .aux 的格式可能不同，會讓 xelatex 失敗
    (OUT / f"{SID}_A4_tex.tex").write_text(
        texout.render_single(sutras, dict(title=page_title, sub="依序排版", footer=page_title, license=LICENSE_LINE,
                                          head=" ／ ".join(heads) + HEAD_SUBJ)), encoding="utf-8")
    for _ in range(2):
        r = subprocess.run(["xelatex", "-interaction=nonstopmode", "-halt-on-error", f"{SID}_A4_tex.tex"],
                           cwd=OUT, capture_output=True, text=True)
    print("wrote", OUT / f"{SID}_A4_tex.pdf" if r.returncode == 0 else "xelatex 失敗，見 output/*.log")
elif "--tex" in sys.argv:
    # 另一後端：LaTeX paracol（真正的頁尾註 + 平行欄）。需 xelatex、paracol、xeCJK
    import texout
    cp = lambda st, rng: [p for _, p in st["paras"][rng[0]:rng[1] + 1]] if rng else []
    pl = [BeautifulSoup(l, "lxml").get_text().replace("\u3000", " ").strip() for l in split_lines(pali)[1:]] if pali else []
    meta = dict(title=page_title, sub=("自動近似對齊" if AUTO else "南北傳逐段對讀"), footer=page_title, license=LICENSE_LINE,
                head=" ／ ".join(heads) + HEAD_SUBJ)
    TEXF = f"{SID}_A4_tex"
    (OUT / f"{TEXF}.aux").unlink(missing_ok=True)  # 舊版 .aux 的格式可能不同
    BALANCE = "--no-balance" not in sys.argv

    def compile_tex(breaks, place):
        """寫出 .tex 並編譯一次；回傳 (returncode, stdout, 版面資訊)。版面資訊來自 .aux 的標記。"""
        tex, N = texout.render(ma, mn, ALIGN_ROWS, ea, [t for t in pl if t], meta, cp, dedupe, breaks, place)
        (OUT / f"{TEXF}.tex").write_text(tex, encoding="utf-8")
        r = subprocess.run(["xelatex", "-interaction=nonstopmode", "-halt-on-error", f"{TEXF}.tex"],
                           cwd=OUT, capture_output=True, text=True)
        if r.returncode:
            return r.returncode, r.stdout, None
        aux = (OUT / f"{TEXF}.aux").read_text(encoding="utf-8", errors="replace")
        pt = lambda sp: int(sp) / 65536
        start, pos, end = {}, {}, {}
        for i, side, pg, y in re.findall(r"\\RM\{(\d+)\}\{([LR])\}\{(\d+)\}\{(\d+)\}", aux):
            start.setdefault(int(i), {})[side] = int(pg)
            pos[(int(i), side)] = (int(pg), pt(y))
        for i, side, pg, y in re.findall(r"\\RE\{(\d+)\}\{([LR])\}\{(\d+)\}\{(\d+)\}", aux):
            end[(int(i), side)] = (int(pg), pt(y))
        fm = {int(k): int(p) for k, p in re.findall(r"\\FM\{(\d+)\}\{(\d+)\}", aux)}
        ft = {int(k): int(p) for k, p, _ in re.findall(r"\\FT\{(\d+)\}\{(\d+)\}\{(\d+)\}", aux)}
        fty = {int(k): pt(y) for k, _, y in re.findall(r"\\FT\{(\d+)\}\{(\d+)\}\{(\d+)\}", aux)}
        pe = re.search(r"\\PE\{(\d+)\}\{(\d+)\}", aux)
        return 0, r.stdout, dict(pe=(int(pe.group(1)), pt(pe.group(2))), start=start, pos=pos, end=end, fm=fm, ft=ft, fty=fty, N=N)

    YTOP, YBOT, PAGE = 845.05 - 9 * 2.84528, 13 * 2.84528, 600.0     # 版心上下緣（自頁底起算, pt）；PAGE＝「還有一整頁以上」的代表值

    other = {"L": "R", "R": "L"}

    def page_notes(p, A, place):
        N, start, fm = A["N"], A["start"], A["fm"]
        ok_row = lambda r: len(set(start.get(r, {}).values())) == 1
        on_p = [n for n, (r, c, _) in N.info.items() if c in "LR" and fm.get(n) == p and ok_row(r)]
        side = lambda n: other[N.info[n][1]] if n in place else N.info[n][1]
        return on_p, side, {n: texout.note_height(N.text[n]) for n in on_p}

    def pick(p, A, place, pinned, src, amount):
        """從 src 欄挑註文搬到同頁另一欄，總量不超過 amount/2 左右；回傳 {註號: 掛載位置}"""
        N, start = A["N"], A["start"]
        on_p, side, h = page_notes(p, A, place)
        dst = other[src]
        # 另一欄在這一頁可掛載的位置（依文件順序）：列起點、該欄自己的註
        anchors = [(r, 0, 0, ("rm", (r, dst))) for r, v in start.items() if v.get(dst) == p and len(set(v.values())) == 1]
        anchors += [(N.info[n][0], 1, n, ("note", n)) for n in on_p if N.info[n][1] == dst and n not in place]
        anchors.sort()
        if not anchors:
            return {}
        cands = sorted((n for n in on_p if N.info[n][1] == src and n not in place and n not in pinned), reverse=(src == "L"))
        mv, rem = {}, amount
        for n in cands:
            if h[n] >= rem:                       # 搬了反而超過
                continue
            r = N.info[n][0]
            # 讓每欄的註釋區維持註號遞增：插在「第一個號碼比它大的位置」之前，否則接在最後
            later = [a for a in anchors if (a[0] >= r if src == "L" else a[0] > r)]
            kind, key = (later[0] if later else anchors[-1])[3]
            if kind == "note":
                kind = "before" if later else "after"
            mv[n] = (kind, key)
            rem -= 2 * h[n]
        return mv

    def by_lag(p, A, place, pinned):
        """提案一：拉齊兩欄在頁底的進度。每欄算「落後量」——該欄的格子跨到下一頁→還剩多少沒排（正值）；
        格子已在本頁結束→頁底還空多少（負值）。落後較多的那欄把註文讓給另一欄。"""
        pos, end = A["pos"], A["end"]
        on_p, side, h = page_notes(p, A, place)

        def lag(s):
            cells = [r for (r, ss), (pg, _) in pos.items() if ss == s and pg <= p and (r, s) in end]
            if not cells:
                return 0.0
            epg, ey = end[(max(cells), s)]
            if epg > p:
                return (epg - p - 1) * PAGE + (YTOP - ey)
            notes = [A["fty"][n] for n in on_p if side(n) == s and n in A["fty"]]
            bottom = (max(notes) + 9 + 16.3) if notes else YBOT
            return -max((ey if epg == p else YTOP) - bottom, 0.0)

        diff = lag("L") - lag("R")
        return pick(p, A, place, pinned, "L" if diff > 0 else "R", abs(diff)) if abs(diff) >= 52 else {}

    def by_notes(p, A, place, pinned):
        """提案二：拉齊兩欄在這一頁的註釋量。"""
        on_p, side, h = page_notes(p, A, place)
        diff = sum(h[n] for n in on_p if side(n) == "L") - sum(h[n] for n in on_p if side(n) == "R")
        return pick(p, A, place, pinned, "L" if diff > 0 else "R", abs(diff)) if abs(diff) >= 26 else {}

    def by_lead(p, st):
        """提案三：某列因為第一行帶的註放不下而被整列推到下一頁時，把那一格開頭幾條註文改掛到另一欄的列起點。"""
        A, mv = st["A"], {}
        for i, s in st["pushed"].items():
            if i in st["breaks"] and A["start"][i].get(s) == p + 1 and other[s] in A["start"][i]:
                for n, (r, c, off) in A["N"].info.items():
                    if (r, c) == (i, s) and off <= 46 and n not in st["place"] and n not in st["pinned"]:
                        mv[n] = ("rm", (i, other[s]))
        return mv

    def settle(place, breaks, pinned, pushed):
        """編譯到穩定：註文沒落在註號那頁的搬移一律撤回（且不再搬）；左右起點不同頁的列，在其前讓兩欄一起換頁。"""
        place, breaks, pinned, pushed = dict(place), set(breaks), set(pinned), dict(pushed)
        for _ in range(40):
            rc, out, A = compile_tex(breaks, place)
            if rc:
                return dict(rc=rc, out=out, ok=False)
            off = [n for n in place if A["fm"].get(n) != A["ft"].get(n)]
            if off:
                for n in off:
                    del place[n]
                pinned |= set(off)
                continue
            bad = sorted(i for i, v in A["start"].items() if len(v) == 2 and v["L"] != v["R"])
            if bad:
                breaks.add(bad[0])
                pushed[bad[0]] = max(A["start"][bad[0]], key=A["start"][bad[0]].get)
                continue
            break
        epg, ey = A["pe"]                     # 對照區結束的位置（含最後一頁的註釋）
        fm, ft = A["fm"], A["ft"]
        ok = not bad and not off and all(ft.get(k) == fm[k] for k in fm) and len(fm) == len(ft) == len(A["N"].text)
        return dict(rc=0, out=out, A=A, place=place, breaks=breaks, pinned=pinned, pushed=pushed, ok=ok,
                    length=epg - 1 + (YTOP - ey) / (YTOP - YBOT))

    # 版面迴圈（結果只取決於輸入，可重現）。
    #   先求不搬註文的版面（只做分頁對齊）。再逐頁試幾種「把註文改放同頁另一欄」的提案，
    #   每個提案都實際編譯整份文件；只有驗證通過、而且對照區總長確實變短時才採用——所以不會比不搬更長。
    base = settle({}, set(), set(), {})
    cur, base_len = base, base.get("length")
    if base["rc"] == 0 and BALANCE:
        finals = []
        for neutral in (False, True):       # 兩種採用標準各跑一遍，取對照區較短的（一樣短就取搬得少的）
            cur = base
            p = 1
            while p <= cur["A"]["pe"][0]:
                A, best, tried = cur["A"], cur, []
                props = [by_lag(p, A, cur["place"], cur["pinned"]), by_notes(p, A, cur["place"], cur["pinned"]), by_lead(p, cur)]
                props.append({**props[0], **props[2]})
                for mv in props:
                    if not mv or mv in tried:
                        continue
                    tried.append(mv)
                    keep = {i for i in cur["breaks"] if min(A["start"][i].values()) <= p}
                    t = settle({**cur["place"], **mv}, keep, cur["pinned"], cur["pushed"])
                    if "--trace" in sys.argv:
                        print(f"  [{'寬' if neutral else '嚴'} 第 {p} 頁] 提案 {sorted(mv)} → 長度 {t.get('length', 0):.3f}（目前 {best['length']:.3f}）{'' if t['ok'] else ' 驗證不過'}", file=sys.stderr)
                    # 嚴：整份對照區確實變短才採用。寬：沒有變長也採用（後面的頁可能因此受益）。
                    if t["ok"] and (t["length"] < best["length"] - 0.02 or (neutral and best is cur and t["length"] <= cur["length"] + 0.002)):
                        best = t
                cur = best
                p += 1
            finals.append(cur)
        cur = min(finals, key=lambda t: (round(t["length"], 2), len(t["place"])))
    rc, out = cur["rc"], cur["out"]
    if rc == 0:
        breaks, place = cur["breaks"], cur["place"]
        rc, out, A = compile_tex(breaks, place)      # 定稿再編譯兩次：頁尾的總頁數要正確（版面不變）
        rc, out, A = compile_tex(breaks, place)
    print("wrote", OUT / f"{TEXF}.pdf" if rc == 0 else "xelatex 失敗，見 output/*.log")
    if rc:
        print(out[-1500:])
    else:
        if breaks:
            print("分頁對齊：在第", ", ".join(map(str, sorted(breaks))), "列前換頁")
        if place:
            print(f"註釋平衡：{len(place)} 條註文改放在同頁另一欄（註號不動）；對照區長度 {base_len:.2f} → {cur['length']:.2f} 頁")
        bad = sorted(i for i, v in A["start"].items() if len(v) == 2 and v["L"] != v["R"])
        if bad:
            print("警告[分頁]：第", ", ".join(map(str, bad)), "列左右欄起點仍不同頁")
        fm, ft = A["fm"], A["ft"]
        off = [k for k in fm if ft.get(k) != fm[k]] + [k for k in ft if k not in fm]
        if off or len(fm) != len(A["N"].text):
            print(f"警告[註釋]：{len(off)} 條註文不在註號那一頁；應有 {len(A['N'].text)} 條註，實得註號 {len(fm)}、註文 {len(ft)}")
        log = (OUT / f"{TEXF}.log").read_text(encoding="utf-8", errors="replace")
        miss = sorted(set(re.findall(r"Missing character: There is no (\S+) \((U\+[0-9A-F]+)\) in font ([^/:;]+)", log)))
        for ch, cp_, font in miss:
            print(f"警告[缺字]：{font.strip()} 沒有「{ch}」（{cp_}），成品中這個字是空的")
        nover = len(re.findall(r"Overfull \\[hv]box", log))
        if nover:
            print(f"警告[版面]：{nover} 個 Overfull（文字超出欄寬或頁高），見 {TEXF}.log")

if "--pdf" in sys.argv:
    from weasyprint import HTML
    HTML(str(OUT / f"{SID}_A4.html")).write_pdf(str(OUT / f"{SID}_A4.pdf"))
    print("wrote", OUT / f"{SID}_A4.pdf")
