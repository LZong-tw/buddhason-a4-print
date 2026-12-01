#!/usr/bin/env python3
"""把 agama.buddhason.org 的 MA100 頁面轉成適合 A4 列印的 HTML / PDF。

用法:  python3 build.py [MA100] [--pdf]
需要:  python3, beautifulsoup4, lxml, curl;  --pdf 另需 node + playwright(chromium)
"""
import re, subprocess, sys
from pathlib import Path
from bs4 import BeautifulSoup

BASE = "https://agama.buddhason.org"
SID = next((a for a in sys.argv[1:] if a.upper().startswith("MA")), "MA100").upper()
ROOT = Path(__file__).parent
CACHE, OUT = ROOT / "cache", ROOT / "output"
CACHE.mkdir(exist_ok=True); OUT.mkdir(exist_ok=True)


def fetch(url, name):
    p = CACHE / name
    if not p.exists():
        subprocess.run(["curl", "-fsS", "-o", str(p), url], check=True)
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
        if kind == "note":
            seq = notes.setdefault(n, len(notes) + 1)
            mark = f"<sup class=n>{seq}</sup>"
        else:
            mark = f"<sup class=c>比{n}</sup>"
        a.replace_with(BeautifulSoup(a.get_text() + mark, "html.parser"))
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


def sutra_html(s):
    h = [f'<section class="sutra {s["cls"]}">',
         f'<h2>{s["title"]}</h2><p class="sub">{s["sub"]}</p>']
    for indent, p in s["paras"]:
        h.append(f'<p class="{"i" if indent else "h"}">{p}</p>')
    if s["notes"]:
        h.append('<div class="notes"><h3>註釋</h3><ol>')
        for gid, seq in sorted(s["notes"].items(), key=lambda kv: kv[1]):
            h.append(f'<li value="{seq}">{global_note(gid)}</li>')
        h.append("</ol></div>")
    h.append("</section>")
    return "\n".join(h)


body = [f'<header class="cover"><h1>{page_title}</h1>'
        f'<p>{" ／ ".join(heads)}</p><p class="subj">關涉主題：{subject.replace("關涉主題：", "")}</p>'
        f'<p class="src">來源：莊春江工作室 {BASE}/MA/{SID}.htm　‧　版式重排僅供個人閱讀列印</p></header>']
for s in sutras:
    body.append(sutra_html(s))
if comp:
    body.append('<section class="sutra comp"><h2>南北傳經文比對</h2><p class="sub">(莊春江作)　　內文以「比１」「比２」…標示</p><ol class="cmp">')
    for k in sorted(comp):
        body.append(f'<li value="{k}">{comp[k]}</li>')
    body.append("</ol></section>")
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

if "--pdf" in sys.argv:
    subprocess.run(["node", str(ROOT / "render_pdf.js"), str(OUT / f"{SID}_A4.html"),
                    str(OUT / f"{SID}_A4.pdf"), page_title], check=True)
    print("wrote", OUT / f"{SID}_A4.pdf")
