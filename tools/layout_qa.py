#!/usr/bin/env python3
"""LaTeX 版成品的版面自動檢查（唯讀；不發任何網路請求）。

用法：
  python3 tools/layout_qa.py                 # 檢查 output/ 下所有 *_A4_tex.pdf
  python3 tools/layout_qa.py MA103 MA105     # 只檢查指定經
  python3 tools/layout_qa.py MA103 -v        # 逐頁列出留白
  python3 tools/layout_qa.py --montage DIR   # 另外產生低解析度拼貼圖（每圖 8 頁）供目視

需要：pdfplumber（pip install pdfplumber）；--montage 另需 poppler 的 pdftoppm 與 ImageMagick 的 montage。
讀取 PDF 與同名 .aux（build.py --tex 寫入的列／段／註釋位置標記）。

檢查項目
  留白    對照區每欄 >28pt 的垂直空隙，分三類：
            等待  同一列另一欄較長，本欄等它（逐段對讀的固有代價）
            換頁  兩欄的該列都已結束，下一列卻沒接在本頁（換頁／註釋放不下造成，可檢討）
            推擠  本欄該列還沒完，下一行連同註釋被推到下一頁
  對齊    每列左右起點是否同頁；列終點頁差；跨頁的列左右欄在各換頁點的進度差（以字數計）
  註釋    註文是否與註號同頁、有無遺失
  版面    文字超出版心、蓋到頁碼、頁面近空白、左右欄重疊、註釋超出頁底
  日誌    .log 的 Overfull／Underfull 數量、缺字（Missing character）
"""
import re, subprocess, sys
from pathlib import Path

import pdfplumber

ROOT = Path(__file__).resolve().parent.parent
MM = 72 / 25.4
PW, PH = 595.276, 841.89
X0, X1 = 11 * MM, PW - 9 * MM            # 版心左右
Y0, Y1 = 9 * MM, PH - 13 * MM            # 版心上下
MID = (X0 + X1) / 2
COLW = (X1 - X0 - 6 * MM) / 2             # 欄寬（columnsep 6mm）
DPI = 144
GAP = 28.0                               # 視為「大片留白」的門檻（pt）
TOL = 1.5                                # 字框超出版心的容許值（pt）


def sp2top(sp):
    return PH - int(sp) / 65536 * 72 / 72.27


def read_aux(aux):
    t = aux.read_text(encoding="utf-8", errors="replace") if aux.exists() else ""
    rm, re_ = {}, {}
    for i, s, pg, y in re.findall(r"\\RM\{(\d+)\}\{([LR])\}\{(\d+)\}\{(\d+)\}", t):
        rm[(int(i), s)] = (int(pg), sp2top(y))
    for i, s, pg, y in re.findall(r"\\RE\{(\d+)\}\{([LR])\}\{(\d+)\}\{(\d+)\}", t):
        re_[(int(i), s)] = (int(pg), sp2top(y))
    fm = {int(k): int(p) for k, p in re.findall(r"\\FM\{(\d+)\}\{(\d+)\}", t)}
    ft = {int(k): int(p) for k, p in re.findall(r"\\FT\{(\d+)\}\{(\d+)\}", t)}
    return rm, re_, fm, ft


def raster(pdf_path, n):
    """第 n 頁的灰階點陣（PIL Image, 144dpi）"""
    import io
    from PIL import Image
    r = subprocess.run(["pdftoppm", "-r", str(DPI), "-gray", "-f", str(n), "-l", str(n), str(pdf_path)], capture_output=True, check=True)
    return Image.open(io.BytesIO(r.stdout)).point(lambda v: 255 if v < 150 else 0)


def ink_bbox(img, box):
    """box（pt, 左上原點）內是否有墨跡；有則回傳墨跡外框（pt）"""
    k = DPI / 72
    x0, y0, x1, y1 = [int(round(v * k)) for v in box]
    x0, y0, x1, y1 = max(x0, 0), max(y0, 0), min(x1, img.width), min(y1, img.height)
    if x1 <= x0 or y1 <= y0:
        return None
    bb = img.crop((x0, y0, x1, y1)).getbbox()
    return ((bb[0] + x0) / k, (bb[2] + x0) / k, (bb[1] + y0) / k, (bb[3] + y0) / k) if bb else None


def intervals(chars):
    """字元 → 合併後的行區間 [(top, bottom)]"""
    iv = sorted((c["top"], c["bottom"]) for c in chars)
    out = []
    for a, b in iv:
        if out and a <= out[-1][1] + 0.5:
            out[-1][1] = max(out[-1][1], b)
        else:
            out.append([a, b])
    return out


def analyze(sid, out_dir=None):
    out_dir = out_dir or ROOT / "output"
    pdf_path = out_dir / f"{sid}_A4_tex.pdf"
    rm, re_, fm, ft = read_aux(out_dir / f"{sid}_A4_tex.aux")
    last_par = max([v[0] for v in re_.values()] + [v[0] for v in rm.values()] + [0])
    R = dict(sid=sid, issues=[], gaps=[], geo={}, body={}, bchars={}, pages=0, par_pages=last_par, rm=rm, re=re_, fm=fm, ft=ft)
    with pdfplumber.open(pdf_path) as pdf:
        R["pages"] = len(pdf.pages)
        for n, page in enumerate(pdf.pages, 1):
            chars = [c for c in page.chars if c["text"].strip()]
            footer = [c for c in chars if c["top"] > Y1 + 2]
            main = [c for c in chars if c["top"] <= Y1 + 2]
            # --- 版面檢查（以實際墨跡為準：字框含標點擠壓後的空白半形，不能直接拿來比邊界）---
            ink = raster(pdf_path, n)
            ftop = min(c["top"] for c in footer) if footer else PH
            for name, box in (("超出左邊界", (0, 0, X0 - TOL, PH)), ("超出右邊界", (X1 + TOL, 0, PW, PH)),
                              ("超出上邊界", (0, 0, PW, Y0 - TOL)), ("內文侵入頁碼區", (0, Y1 + 4.5, PW, ftop - 1)),
                              ("頁碼下方有墨跡", (0, Y1 + 26, PW, PH))):
                bb = ink_bbox(ink, box)
                if bb:
                    R["issues"].append((n, name, "墨跡 x=%.1f–%.1f y=%.1f–%.1f" % bb))
            if not footer:
                R["issues"].append((n, "無頁碼", ""))
            if len(main) < 150:
                R["issues"].append((n, "頁面近空白", f"僅 {len(main)} 字"))
            vr = [l for l in page.lines if abs(l["x0"] - l["x1"]) < 0.5 and abs(l["x0"] - MID) < 2]
            if n > last_par or not vr:
                continue
            # --- 對照區 ---
            T, B = min(l["top"] for l in vr), max(l["bottom"] for l in vr)
            hl = [l for l in page.lines if abs(l["top"] - l["bottom"]) < 0.5 and l["top"] > T + 2]
            full = [l["top"] for l in hl if l["x1"] - l["x0"] > (X1 - X0) * 0.9]     # 跨頁寬的註釋線（整頁式註釋）
            for name, box in (("左欄文字進入欄間", (X0 + COLW + TOL, T, MID - 1.2, B + 4)), ("右欄文字進入欄間", (MID + 1.2, T, X1 - COLW - TOL, B + 4))):
                bb = ink_bbox(ink, box)
                if bb:
                    R["issues"].append((n, name, "墨跡 x=%.1f–%.1f y=%.1f–%.1f" % bb))
            R["geo"][n] = dict(T=T, B=B)
            for s, (a, b) in (("L", (X0, MID)), ("R", (MID, X1))):
                cs = [c for c in main if (a if s == "R" else 0) <= (c["x0"] + c["x1"]) / 2 < (b if s == "L" else PW) and T - 2 <= c["top"] <= B + 4]
                rules = [l["top"] for l in hl if a - 1 <= l["x0"] and l["x1"] <= b + 1 and l["x1"] - l["x0"] > 100] + full
                rule = min(rules) if rules else None
                body_end = rule if rule else B
                bchars = [c for c in cs if c["bottom"] <= body_end + 1]
                body = intervals(bchars)
                R["body"][(n, s)] = body
                R["bchars"][(n, s)] = [((c["top"] + c["bottom"]) / 2) for c in bchars if c["size"] > 10.5]
                fn = intervals([c for c in cs if c["top"] > body_end - 1]) if rule else []
                if fn and fn[-1][1] > Y1 + TOL + 3:
                    R["issues"].append((n, "註釋超出頁底", f"{s} 欄註釋底 {fn[-1][1]:.1f} > {Y1:.1f}"))
                # 留白：欄頂→第一行、行與行之間、最後一行→註釋線（或區底）
                edges = [(T, T)] + [tuple(x) for x in body] + [(body_end, body_end)]
                for (a0, b0), (a1, b1) in zip(edges, edges[1:]):
                    if a1 - b0 > GAP:
                        R["gaps"].append(dict(page=n, col=s, y0=b0, y1=a1, h=a1 - b0, bottom=(a1 == body_end), top=(b0 == T)))
                # 欄底：註釋（或經文）之後到版心底。欄沒排滿時註釋緊跟在經文下面，空白落在註釋下方
                last = fn[-1][1] if fn else (body[-1][1] if body else T)
                if rule and B - last > GAP:
                    R["gaps"].append(dict(page=n, col=s, y0=last, y1=B, h=B - last, bottom=True, top=False, below=True))
                R.setdefault("colarea", 0)
                R["colarea"] += B - T
    g = R["geo"].get(last_par)
    R["length"] = (last_par - 1 + (g["B"] - Y0) / (Y1 - Y0)) if g else float(last_par)   # 對照區總長（頁，含小數）
    classify(R)
    return R


def classify(R):
    """用 .aux 的列標記把每個留白歸類"""
    rm, re_ = R["rm"], R["re"]
    for g in R["gaps"]:
        s, o, n = g["col"], ("R" if g["col"] == "L" else "L"), g["page"]
        # 留白上緣之前，本欄最後開始的列
        started = [(i, v) for (i, ss), v in rm.items() if ss == s and (v[0] < n or (v[0] == n and v[1] <= g["y0"] + 14))]
        if g.get("below"):      # 註釋下方的空白：以該欄經文最後一行的位置判斷是哪一列
            yb = (R["body"].get((n, s)) or [[0, g["y0"]]])[-1][1]
            started = [(i, v) for (i, ss), v in rm.items() if ss == s and (v[0] < n or (v[0] == n and v[1] <= yb + 14))]
        row = max((i for i, _ in started), default=0)
        # 本欄沒有內容的列（留白），以另一欄為準
        ostarted = [i for (i, ss), v in rm.items() if ss == o and (v[0] < n or (v[0] == n and v[1] <= g["y0"] + 14))]
        row = max([row] + ostarted)
        g["row"] = row
        e, oe = re_.get((row, s)), re_.get((row, o))
        ended = (e is None) or e[0] < n or (e[0] == n and e[1] <= g["y0"] + 14)
        o_ended = (oe is None) or oe[0] < n or (oe[0] == n and oe[1] <= g["y0"] + 14)
        ob = R["body"].get((n, o), [])
        cover = sum(max(0, min(b, g["y1"]) - max(a, g["y0"])) + 6 for a, b in ob if b > g["y0"] and a < g["y1"])
        if cover > 0.5 * g["h"]:
            g["kind"] = "等待"          # 另一欄在這段高度有經文：本欄在等它
        elif not ended:
            g["kind"] = "推擠"
        elif not o_ended:
            g["kind"] = "等待"
        elif not any(v[0] > n or (v[0] == n and v[1] > g["y0"] + 14) for v in rm.values()):
            g["kind"] = "文末"          # 對照區最後一頁、之後沒有任何列：不是可回收的留白
        else:
            g["kind"] = "換頁" if g["bottom"] else "等待"


def log_stats(sid, out_dir=None):
    p = (out_dir or ROOT / "output") / f"{sid}_A4_tex.log"
    t = p.read_text(encoding="utf-8", errors="replace") if p.exists() else ""
    d = {k: len(re.findall(k, t)) for k in (r"Overfull \\hbox", r"Overfull \\vbox", r"Underfull \\hbox", r"Underfull \\vbox")}
    d["miss"] = sorted(set(re.findall(r"Missing character: There is no (\S+) \((U\+[0-9A-F]+)\)", t)))
    return d


def align_stats(R):
    rm, re_ = R["rm"], R["re"]
    rows = sorted({i for i, _ in rm})
    both = [i for i in rows if (i, "L") in rm and (i, "R") in rm]
    start_bad = [i for i in both if rm[(i, "L")][0] != rm[(i, "R")][0]]
    start_dy = max([abs(rm[(i, "L")][1] - rm[(i, "R")][1]) for i in both if i not in start_bad] + [0])
    eb = [i for i in both if (i, "L") in re_ and (i, "R") in re_]
    end_diff = {i: re_[(i, "R")][0] - re_[(i, "L")][0] for i in eb}
    return dict(rows=len(rows), both=len(both), start_bad=start_bad, start_dy=start_dy,
                end_diff={i: d for i, d in end_diff.items() if d}, span={i: (re_[(i, "L")][0] - rm[(i, "L")][0], re_[(i, "R")][0] - rm[(i, "R")][0]) for i in eb})


def split_stats(R):
    """跨頁的列：左右欄在每個換頁點「已經排了這一格的多少」（以經文字數計）。
    兩欄的比例差越大，同一列的左右內容在紙上離得越遠（要翻頁才對得上）。
    回傳 {列: (左欄各頁字數, 右欄各頁字數, 最大比例差)}，只含兩欄都有內容且至少一欄跨頁的列。"""
    rm, re_ = R["rm"], R["re"]
    per = {}                                   # (row, side) -> {page: chars}
    for (n, s), ys in R["bchars"].items():
        here = sorted((v[1], i) for (i, ss), v in rm.items() if ss == s and v[0] == n)
        cont = [i for (i, ss), v in rm.items() if ss == s and v[0] < n and re_.get((i, s), (0,))[0] >= n]
        for yc in ys:
            row = max(cont) if cont else None
            for y0, i in here:
                if yc >= y0 - 13:
                    row = i
            if row is not None:
                d = per.setdefault((row, s), {})
                d[n] = d.get(n, 0) + 1
    out = {}
    for i in sorted({i for i, _ in per}):
        L, Rr = per.get((i, "L")), per.get((i, "R"))
        if not L or not Rr or (len(L) == 1 and len(Rr) == 1):
            continue
        pages = sorted(set(L) | set(Rr))
        tl, tr, cl, cr, worst = sum(L.values()), sum(Rr.values()), 0, 0, 0.0
        for n in pages[:-1]:
            cl += L.get(n, 0); cr += Rr.get(n, 0)
            worst = max(worst, abs(cl / tl - cr / tr))
        out[i] = ([L.get(n, 0) for n in pages], [Rr.get(n, 0) for n in pages], worst, pages)
    return out


def note_stats(R):
    fm, ft = R["fm"], R["ft"]
    return dict(marks=len(fm), texts=len(ft), off=[k for k in fm if ft.get(k) != fm[k]], orphan=[k for k in ft if k not in fm])


def montage(sid, dest, per=8, out_dir=None):
    out_dir = out_dir or ROOT / "output"
    dest = Path(dest); dest.mkdir(parents=True, exist_ok=True)
    tmp = dest / f"_{sid}"
    subprocess.run(["pdftoppm", "-r", "42", "-png", str(out_dir / f"{sid}_A4_tex.pdf"), str(tmp)], check=True)
    pngs = sorted(dest.glob(f"_{sid}-*.png"))
    outs = []
    for k in range(0, len(pngs), per):
        o = dest / f"{sid}_m{k // per + 1}.png"
        subprocess.run(["montage", *map(str, pngs[k:k + per]), "-tile", f"{per // 2}x2", "-geometry", "+3+3",
                        "-background", "#888", str(o)], check=True)
        outs.append(o)
    for p in pngs:
        p.unlink()
    return outs


def main(argv):
    verbose = "-v" in argv
    mdir = argv[argv.index("--montage") + 1] if "--montage" in argv else None
    odir = Path(argv[argv.index("--dir") + 1]) if "--dir" in argv else ROOT / "output"
    skip = {mdir, str(odir)} if "--dir" in argv else {mdir}
    sids = [a for a in argv if not a.startswith("-") and a not in skip]
    if not sids:
        sids = sorted(p.name[:-11] for p in odir.glob("*_A4_tex.pdf"))
    tot_issues = 0
    print("經     頁(對照,長度)  大片留白pt(占對照欄面積)  等待/換頁/推擠  起點錯頁 終點頁差列 註釋錯頁 Overfull(h/v) Underfull(h/v) 版面問題")
    for sid in sids:
        R = analyze(sid, odir)
        A, N, Lg = align_stats(R), note_stats(R), log_stats(sid, odir)
        by = {k: sum(g["h"] for g in R["gaps"] if g["kind"] == k) for k in ("等待", "換頁", "推擠", "文末")}
        tot = sum(by.values()) - by["文末"]
        v = [Lg[k] for k in (r"Overfull \\hbox", r"Overfull \\vbox", r"Underfull \\hbox", r"Underfull \\vbox")]
        S = split_stats(R)
        far = {i: x for i, x in S.items() if x[2] > 0.34}
        print(f"{sid}  {R['pages']:3d}({R['par_pages']:2d},{R['length']:5.2f})  {tot:7.0f} ({100 * tot / max(R.get('colarea', 1), 1):4.1f}%)"
              f"   {by['等待']:5.0f}/{by['換頁']:5.0f}/{by['推擠']:5.0f}   {len(A['start_bad']):3d}     {len(A['end_diff']):3d}"
              f"      {len(N['off']) + len(N['orphan']):3d}     {v[0]}/{v[1]}         {v[2]}/{v[3]}        {len(R['issues'])}")
        tot_issues += len(R["issues"]) + len(A["start_bad"]) + len(N["off"]) + len(N["orphan"]) + v[0] + v[1] + len(Lg["miss"])
        for ch, cp in Lg["miss"]:
            print(f"    !! 缺字「{ch}」（{cp}）：字型沒有這個字，成品中是空的")
        print(f"    跨頁列 {len(S)} 列；左右進度差 >1/3 的 {len(far)} 列" + ("：" + "、".join(f"第{i}列({x[2]:.0%})" for i, x in far.items()) if far else ""))
        if verbose:
            for g in sorted(R["gaps"], key=lambda g: (g["page"], g["col"], g["y0"])):
                print(f"    p{g['page']:<2d} {g['col']} 欄  {g['h']:5.0f}pt  y={g['y0']:.0f}–{g['y1']:.0f}  第{g['row']}列  {g['kind']}")
            if A["end_diff"]:
                print("    列終點頁差（右−左）：", A["end_diff"])
            for i, (l, r, w, pages) in S.items():
                print(f"    第{i}列 p{pages[0]}–{pages[-1]}  左各頁字數 {l}  右 {r}  最大進度差 {w:.0%}")
            print(f"    註號 {N['marks']}、註文 {N['texts']}；同頁起點最大垂直差 {A['start_dy']:.1f}pt")
        for n, k, d in R["issues"][:40 if verbose else 6]:
            print(f"    !! p{n} {k} {d}")
        if len(R["issues"]) > 6 and not verbose:
            print(f"    !! …共 {len(R['issues'])} 項（-v 看全部）")
        if mdir:
            for o in montage(sid, mdir, out_dir=odir):
                print("    拼貼圖", o)
    return 1 if tot_issues else 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
