# 莊春江讀經站 A4 列印版（南北傳對讀）

把 [莊春江讀經站](https://agama.buddhason.org/) 的經文頁重排成適合 **A4 紙本閱讀**的版面：**北傳阿含在左、南傳尼柯耶在右，逐段對讀**，名相註釋放在頁尾，經文與註釋分得開。

## 成品

在 [`output/`](output/)：`<經號>_A4_tex.pdf`（LaTeX 版，推薦）與 `<經號>_A4.pdf`（WeasyPrint 版）。含南傳對應的**巴利語經文**（站方頁面本身即有，排在文末）；不需要時加 `--no-pali`。

有人工對照表（`alignments/<經號>.json`）的經輸出到 `output/`；沒有的經（依字數比例的自動近似對齊，**未經人工檢查**）輸出到 [`output/auto/`](output/auto/)，封面也會標明。輸出可重現：固定時間戳（`SOURCE_DATE_EPOCH`，可用環境變數覆蓋），同樣輸入得到逐位元組相同的 PDF。

## 快速開始

```bash
pip install -r requirements.txt
python3 build.py MA101 --plan          # 先估算需要幾次網路請求（不發出請求）
python3 build.py MA101 --tex           # LaTeX 版 → output/MA101_A4_tex.pdf（註釋較多的長經要編譯數十次，約 1～3 分鐘）
python3 build.py MA101 --pdf           # WeasyPrint 版 → output/MA101_A4.pdf
python3 build.py MA101 --list          # 列出段落索引（寫對照表時用）
```

經號：`MA`、`SA`、`DA`、`AA` 加編號，補零自動處理（`MA99` → `MA099`、`SA1` → `SA0001`、`DA1` → `DA01`）。已出圖測試過北傳 MA、SA；DA、AA 僅確認解析。**南傳各部（SN、MN、DN、AN…）作為獨立入口尚未支援**；`MN/index.htm` 實測回 HTTP 403，原因未查。

## 兩個排版後端

| | `--tex`（LaTeX paracol，**推薦**） | `--pdf`（WeasyPrint） |
|---|---|---|
| 註釋位置 | **真正的頁尾註**，在註號那一頁的頁底（左欄或右欄） | 每列對照之後的灰底註釋區 |
| 中文字型 | Noto Serif CJK（明體） | Noto Sans CJK（黑體） |
| 依賴 | xelatex、paracol、xeCJK（數百 MB） | `pip install weasyprint` |

```bash
apt install texlive-xetex texlive-latex-extra texlive-lang-chinese texlive-lang-cjk fonts-noto-cjk fonts-hanazono   # fonts-hanazono 供罕用字（如 U+23624「𣘤」）使用，沒裝則該字缺字、建置會警告
```

WeasyPrint 無法在表格儲存格內做頁尾註（含註釋的列會被整列推到下一頁而留下大片空白），所以改為列後註；代價是跨頁的長列，註釋要到該列結束處才出現。調整字級：改 `print.css` 的 `html { font-size }`（正文）與 `.fn { font-size }`（註釋）。

## 對照怎麼來的

- **人工對照**：`alignments/<經號>.json`，已有的見 [`alignments/`](alignments/)。左右哪一段對應哪一段**是編者的人工判斷**，經文並不標示南傳對應。
- **沒有對照表的經**：自動用**依字數比例的近似對齊**，封面會標明。這不是語意對齊：用 MA100 檢驗，自動邊界與人工邊界完全吻合的只有 16/33，其餘多為 ±1 段；兩經順序不同、或一方有大段獨有內容時會錯位。這只是**一部經**的樣本，不能外推。
- **兩經順序不同處**：盡可能並排對到。錯位的那段移到對應處並說明它在原經的位置，**不重複印同一段**；沒有對應的段落該欄留白並加說明。對照列號僅供本文件內定位，非原典編號。
- **自動檢查**：建置時會檢查對照表的漏段、重複、順序倒退與寫死的列號並發出警告；語意是否對得上仍需人工判斷。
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
- 註號：兩個後端都是全文連續編號。LaTeX 版的註文一定在註號那一頁的頁底，但**不一定在同一欄**：某一欄的註釋太多、另一欄頁底有空位時，建置程式會把幾條註文改放到同頁另一欄（註號不動），以減少留白與頁數；封面有一行說明。只有實際編譯後對照區確實沒變長、且每條註文都與註號同頁時才採用；`--no-balance` 可關閉。
- 一欄比另一欄短時，另一欄會等它，頁面內有空洞（逐段對讀本身的代價）。
- LaTeX 版在建置時會檢查：每列左右欄是否起點同頁（錯位的列自動在前面換頁）、註釋是否與註號同頁、有無缺字與 Overfull，並在有問題時警告。為了對齊，換頁處會在其中一欄留下空白。
- 成品的版面可用 `python3 tools/layout_qa.py`（另需 `pip install pdfplumber`）檢查：留白、對齊、註釋同頁、文字是否超出版心或蓋到頁碼；加 `--montage <目錄>` 產生拼貼圖供目視。

## 列印設定

A4、**縮放 100%（實際大小）**、**雙面長邊翻轉**、黑白即可。

## 授權

- **程式碼**：MIT（[`LICENSE`](LICENSE)）。
- **經文內容與產出的 PDF／HTML／TeX／對照表**：莊春江讀經站，**CC BY-NC-SA 4.0**（姓名標示－非商業性－相同方式分享）；本版為版面重排（改作），依相同方式分享以同樣授權釋出。詳見 [LICENSE-CONTENT.md](LICENSE-CONTENT.md)。
- **巴利語經文**是站方頁面自己發布的內容，標示來源為「台灣嘉義法雨道場流通的 word 版本」，本工具原樣收錄並保留該出處標示；法雨道場那一端的授權我無法另行確認。不需要時加 `--no-pali`。
