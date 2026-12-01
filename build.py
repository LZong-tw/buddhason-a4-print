#!/usr/bin/env python3
"""把 agama.buddhason.org 的 MA100 頁面轉成適合 A4 列印的 HTML / PDF。

用法:  python3 build.py [MA100] [--pdf]
需要:  python3, beautifulsoup4, lxml, curl;  --pdf 另需 weasyprint(>=62, 頁尾註)
"""
import re, subprocess, sys
from pathlib import Path
from bs4 import BeautifulSoup

BASE = "https://agama.buddhason.org"
_raw = next((a for a in sys.argv[1:] if not a.startswith("-")), "MA100").upper()
_m = re.fullmatch(r"([A-Z]+)0*(\d+)", _raw)
if not _m:
    sys.exit(f"經號格式不對：{_raw}（例：MA100、MA99 或 MA099）")
SID = f"{_m.group(1)}{int(_m.group(2)):03d}"   # 站上網址是三位數補零，如 MA099
ROOT = Path(__file__).parent
CACHE, OUT = ROOT / "cache", ROOT / "output"
CACHE.mkdir(exist_ok=True); OUT.mkdir(exist_ok=True)


def fetch(url, name):
    p = CACHE / name
    if not p.exists():
        r = subprocess.run(["curl", "-fsS", "-A", "ma-a4-print/0.1 (personal print layout)", "-o", str(p), url],
                           capture_output=True, text=True)
        if r.returncode:
            p.unlink(missing_ok=True)
            sys.exit(f"抓取失敗：{url}\n{r.stderr.strip()}\n(經號是否存在？站上網址為三位數補零，如 MA099；或站方暫時無法回應，請稍後再試)")
        if "One moment, please" in p.read_text(encoding="utf-8", errors="replace")[:2000]:
            p.unlink(missing_ok=True)
            sys.exit(f"站方回應了機器人驗證頁而非經文：{url}\n"
                     "可能是經號不存在，或抓取過於頻繁；請確認經號後稍後再試。本工具不繞過驗證；已快取的頁面不會重複抓取(cache/)。")
    return p.read_text(encoding="utf-8-sig", errors="replace")


page = fetch(f"{BASE}/MA/{SID}.htm", f"{SID}.htm")
soup = BeautifulSoup(page, "lxml")
_notes_files = {}


def global_note(n):
    f = n // 100
    if f not in _notes_files:
        _notes_files[f] = BeautifulSoup(fetch(f"{BASE}/note/note{f}.htm", f"note{f}.htm"), "lxml")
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
        txt = global_note(n) if kind == "note" else comp.get(n, "")
        used_comp.add(n) if kind == "local" else None
        a.replace_with(BeautifulSoup(a.get_text() + f'<span class="fn" data-g="{kind[0]}{n}">{txt}</span>', "html.parser"))
    body = s.body.decode_contents() if s.body else s.decode_contents()
    return body.strip()


def split_lines(div):
    inner = "".join(str(c) for c in div.contents)
    return re.split(r"<br\s*/?>", inner, flags=re.I)


def sutras_from(div, cls):
    out, cur = [], None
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


sutras = []
sutras += sutras_from(soup.select_one("div#center div.agama"), "agama")
sutras += sutras_from(soup.select_one("div#center div.nikaya"), "nikaya")
pali = soup.select_one("div#center div.pali")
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

def load_align(sid):
    p = ROOT / "alignments" / f"{sid}.json"
    if not p.exists():
        return None
    import json
    rows = json.loads(p.read_text(encoding="utf-8"))["rows"]
    return [(tuple(r["ma"]) if r["ma"] else None, tuple(r["mn"]) if r["mn"] else None,
             r.get("ma_note", ""), r.get("mn_note", "")) for r in rows]


ALIGN_ROWS = load_align(SID)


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


body = [f'<header class="cover"><h1>{page_title}　<small>{"南北傳逐段對讀" if (len(sutras) > 1 and ALIGN_ROWS) else "依序排版（此經尚無逐段對照表）"}</small></h1>'
        f'<p>{" ／ ".join(heads)}　｜　關涉主題：{subject.replace("關涉主題：", "")}</p>'
        f'<p class="src">來源：莊春江工作室 {BASE}/MA/{SID}.htm　‧　版式重排僅供個人閱讀列印{"　‧　左右對應為人工依內容分組，非逐字對齊" if ALIGN_ROWS else ""}</p></header>']
ma = next(x for x in sutras if x["cls"] == "agama" and "中阿含" in x["title"])
mn = next((x for x in sutras if x["cls"] == "nikaya"), None)
ea = [x for x in sutras if x is not ma and x["cls"] == "agama"]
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

if "--tex" in sys.argv:
    # 另一後端：LaTeX paracol（真正的頁尾註 + 平行欄）。需 xelatex、paracol、xeCJK
    import texout
    cp = lambda st, rng: [p for _, p in st["paras"][rng[0]:rng[1] + 1]] if rng else []
    pl = [BeautifulSoup(l, "lxml").get_text().replace("\u3000", " ").strip() for l in split_lines(pali)[1:]] if pali else []
    tex = texout.render(ma, mn, ALIGN_ROWS, ea, [t for t in pl if t],
                        dict(title=page_title, sub="南北傳逐段對讀", footer=page_title,
                             head=" ／ ".join(heads) + "　｜　關涉主題：" + subject.replace("關涉主題：", "")),
                        cp, dedupe)
    (OUT / f"{SID}_A4_tex.tex").write_text(tex, encoding="utf-8")
    for _ in range(2):
        r = subprocess.run(["xelatex", "-interaction=nonstopmode", "-halt-on-error", f"{SID}_A4_tex.tex"],
                           cwd=OUT, capture_output=True, text=True)
    print("wrote", OUT / f"{SID}_A4_tex.pdf" if r.returncode == 0 else "xelatex 失敗，見 output/*.log")
    if r.returncode:
        print(r.stdout[-1500:])

if "--pdf" in sys.argv:
    from weasyprint import HTML
    HTML(str(OUT / f"{SID}_A4.html")).write_pdf(str(OUT / f"{SID}_A4.pdf"))
    print("wrote", OUT / f"{SID}_A4.pdf")
