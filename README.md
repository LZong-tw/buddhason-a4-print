# 莊春江讀經站 A4 列印版（南北傳對讀）

把 [莊春江讀經站](https://agama.buddhason.org/) 的經文頁重排成適合 **A4 紙本閱讀**的版面：**北傳阿含在左、南傳尼柯耶在右，逐段對讀**，名相註釋放在頁尾，經文與註釋分得開。

## 成品

| 經 | LaTeX 版（推薦） | WeasyPrint 版 | 對照 |
|---|---|---|---|
| 中阿含100經／苦陰經（下）↔ 中部14經 | [`MA100_A4_tex.pdf`](output/MA100_A4_tex.pdf)（13 頁） | [`MA100_A4.pdf`](output/MA100_A4.pdf)（14 頁） | 人工，17 列 |
| 中阿含101經／增上心經 ↔ 中部20經 | [`MA101_A4_tex.pdf`](output/MA101_A4_tex.pdf)（7 頁） | [`MA101_A4.pdf`](output/MA101_A4.pdf)（8 頁） | 人工，10 列 |
| 中阿含102經／念經 ↔ 中部19經／二種尋經 | [`MA102_A4_tex.pdf`](output/MA102_A4_tex.pdf)（12 頁） | [`MA102_A4.pdf`](output/MA102_A4.pdf)（12 頁） | 人工，9 列 |

成品含南傳對應的**巴利語經文**（站方頁面本身即有，排在文末）。不需要時加 `--no-pali`。

## 快速開始

```bash
pip install -r requirements.txt
python3 build.py MA101 --plan          # 先估算需要幾次網路請求（不發出請求）
python3 build.py MA101 --tex           # LaTeX 版 → output/MA101_A4_tex.pdf
python3 build.py MA101 --pdf           # WeasyPrint 版 → output/MA101_A4.pdf
python3 build.py MA101 --list          # 列出段落索引（寫對照表時用）
```

經號：`MA`、`SA`、`DA`、`AA` 加編號，補零自動處理（`MA99` → `MA099`、`SA1` → `SA0001`、`DA1` → `DA01`）。已測試：MA100、MA101、MA102（人工對照，出圖）、SA1（出圖）、DA1、AA1（僅確認解析）。**南傳各部（SN、MN、DN、AN…）作為獨立入口尚未支援**；`MN/index.htm` 實測回 HTTP 403，原因未查。

## 兩個排版後端

| | `--tex`（LaTeX paracol，**推薦**） | `--pdf`（WeasyPrint） |
|---|---|---|
| 註釋位置 | **真正的頁尾註**，在各自那一欄的頁底 | 每列對照之後的灰底註釋區 |
| 中文字型 | Noto Serif CJK（明體） | Noto Sans CJK（黑體） |
| 依賴 | xelatex、paracol、xeCJK（數百 MB） | `pip install weasyprint` |

```bash
apt install texlive-xetex texlive-latex-extra texlive-lang-chinese texlive-lang-cjk fonts-noto-cjk
```

WeasyPrint 無法在表格儲存格內做頁尾註（含註釋的列會被整列推到下一頁而留下大片空白），所以改為列後註；代價是跨頁的長列，註釋要到該列結束處才出現。調整字級：改 `print.css` 的 `html { font-size }`（正文）與 `.fn { font-size }`（註釋）。

## 對照怎麼來的

- **人工對照**：`alignments/<經號>.json`，目前有 MA100、MA101、MA102。左右哪一段對應哪一段**是編者的人工判斷**，經文並不標示南傳對應。
- **沒有對照表的經**：自動用**依字數比例的近似對齊**，封面會標明。這不是語意對齊：用 MA100 檢驗，自動邊界與人工邊界完全吻合的只有 16/33，其餘多為 ±1 段；兩經順序不同、或一方有大段獨有內容時會錯位。這只是**一部經**的樣本，不能外推。
- **兩經順序不同處不重排南傳**，以「見第 N 列」交叉指引標示（例：MA100 第 12 列 ↔ MN 5–7 在第 4 列）。對照列號僅供本文件內定位，非原典編號。
- **備註來源標示**：每列小字備註標明 **〔經文原有〕**（字串確實出現在該列經文中，例：MA101 的「第一相」；**程式會驗證**，找不到就降級並警告）或 **〔編者〕**（編者判斷）。在 JSON 用 `ma_note_by` / `mn_note_by`（`text` 或 `editor`，預設 `editor`）設定。
- **新增對照表**：`--list` 看段落索引，參照 `alignments/MA101.json` 的格式寫一份。

## 抓取規則（重要）

站方 robots.txt 要求 **crawl-delay 60 秒**，並明列 AI 訓練爬蟲為 Disallow。本工具：

- 強制遵守 60 秒間隔（`fetcher.py`），**沒有調低或繞過的選項**；已快取的頁面（`cache/`，不入版控）不重複請求。
- 抓到機器人驗證頁時中止、不快取，不嘗試繞過。
- 定位是個人按需、逐經使用，**不是全站爬蟲**：北傳四部約 2087 經，以 60 秒/頁連續抓取約 35 小時。

規模、robots.txt 全文要點與授權查證見 [docs/SITE.md](docs/SITE.md)；設計決策、試錯與現成輪子調查見 [docs/WORKFLOW.md](docs/WORKFLOW.md)。

## 限制

- 註釋含大量菩提比丘、智髻比丘英譯對照，頁尾註偏多，可略讀。
- 註號：LaTeX 版為每欄各自編號；WeasyPrint 版為全文連續編號。
- 一欄比另一欄短時，另一欄會等它，頁面內有空洞（逐段對讀本身的代價）。
- 我只仔細檢查了部分頁面的渲染，不是每頁；LaTeX 版仍有未逐條處理的 Overfull/Underfull 警告。

## 列印設定

A4、**縮放 100%（實際大小）**、**雙面長邊翻轉**、黑白即可。

## 授權

- **程式碼**：MIT（[`LICENSE`](LICENSE)）。
- **經文內容與產出的 PDF／HTML／TeX／對照表**：莊春江讀經站，**CC BY-NC-SA 4.0**（姓名標示－非商業性－相同方式分享）；本版為版面重排（改作），依相同方式分享以同樣授權釋出。詳見 [LICENSE-CONTENT.md](LICENSE-CONTENT.md)。
- **巴利語經文**是站方頁面自己發布的內容，標示來源為「台灣嘉義法雨道場流通的 word 版本」，本工具原樣收錄並保留該出處標示；法雨道場那一端的授權我無法另行確認。不需要時加 `--no-pali`。
