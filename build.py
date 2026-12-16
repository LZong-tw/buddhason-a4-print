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
    # 分頁對齊：編譯後從 .aux 讀每列左右欄起點頁碼；不同頁的列，下次編譯在該列前讓兩欄一起換頁，
    # 直到沒有錯位（只增不減，最多 5 輪；結果只取決於輸入，可重現）。
    breaks = set()
    (OUT / f"{SID}_A4_tex.aux").unlink(missing_ok=True)  # 舊版 .aux 的格式可能不同
    for _ in range(5):
        (OUT / f"{SID}_A4_tex.tex").write_text(
            texout.render(ma, mn, ALIGN_ROWS, ea, [t for t in pl if t], meta, cp, dedupe, breaks), encoding="utf-8")
        for _ in range(2):
            r = subprocess.run(["xelatex", "-interaction=nonstopmode", "-halt-on-error", f"{SID}_A4_tex.tex"],
                               cwd=OUT, capture_output=True, text=True)
        if r.returncode:
            break
        aux = (OUT / f"{SID}_A4_tex.aux").read_text(encoding="utf-8", errors="replace")
        start = {}
        for i, side, pg in re.findall(r"\\RM\{(\d+)\}\{([LR])\}\{(\d+)\}", aux):
            start.setdefault(int(i), {})[side] = int(pg)
        bad = {i for i, v in start.items() if len(v) == 2 and v["L"] != v["R"]}
        if not bad:
            break
        breaks |= bad
    print("wrote", OUT / f"{SID}_A4_tex.pdf" if r.returncode == 0 else "xelatex 失敗，見 output/*.log")
    if r.returncode:
        print(r.stdout[-1500:])
    else:
        if breaks:
            print("分頁對齊：在第", ", ".join(map(str, sorted(breaks))), "列前換頁")
        if bad:
            print("警告[分頁]：第", ", ".join(map(str, sorted(bad))), "列左右欄起點仍不同頁")
        fm = dict(re.findall(r"\\FM\{(\d+)\}\{(\d+)\}", aux))
        ft = dict(re.findall(r"\\FT\{(\d+)\}\{(\d+)\}", aux))
        off = [k for k in fm if ft.get(k) != fm[k]]
        if off:
            print(f"警告[註釋]：{len(off)} 條註文不在註號那一頁（或遺失）")

if "--pdf" in sys.argv:
    from weasyprint import HTML
    HTML(str(OUT / f"{SID}_A4.html")).write_pdf(str(OUT / f"{SID}_A4.pdf"))
    print("wrote", OUT / f"{SID}_A4.pdf")
