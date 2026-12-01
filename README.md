# MA100 A4 列印版

把 [莊春江工作室 中阿含100經](https://agama.buddhason.org/MA/MA100.htm)（含增壹阿含41品1經、南傳中部14經、巴利語、南北傳比對）重排成適合 A4 紙本閱讀的版面。

**成品：** `output/MA100_A4_tex.pdf`、`output/MA101_A4_tex.pdf`（LaTeX 版，推薦）；`output/MA100_A4.pdf`、`output/MA101_A4.pdf`（WeasyPrint 版）。

## 兩個排版後端

| | `--tex`（LaTeX paracol，**推薦**） | `--pdf`（WeasyPrint） |
|---|---|---|
| 註釋位置 | **真正的頁尾註**，在各自那一欄的頁底 | 每列對照後的灰底註釋區 |
| 頁數 | 13 | 14 |
| 中文字型 | Noto Serif CJK（明體，適合長篇閱讀） | Noto Sans CJK（黑體） |
| 依賴 | xelatex + paracol + xeCJK（約數百 MB） | `pip install weasyprint` |
| 輸出 | `output/MA100_A4_tex.pdf` | `output/MA100_A4.pdf` |

```bash
python3 build.py MA100 --tex --no-pali   # 需: apt install texlive-xetex texlive-latex-extra texlive-lang-chinese texlive-lang-cjk fonts-noto-cjk
python3 build.py MA100 --pdf --no-pali   # 需: pip install -r requirements.txt
```

## 版型（WeasyPrint 版細節）

- **左北傳（中阿含100）／右南傳（中部14）逐段對讀**，依內容人工分成 17 列；表頭每頁重複。
- **註釋緊跟在各列對照之後**（小字雙欄），不用翻到經末。同一列左右引用相同名相註時只印一次。註號為全文連續編號。
- 增壹阿含41品1經（只有部分與 MA100 平行）接在對照表後，單欄排版。巴利語經文因授權不明，預設不收錄（見授權）。
- 留白壓縮：邊界 9–11 mm、正文 11pt、註釋 9pt。全文 14 頁（雙面 7 張）。
- 純黑白、有頁碼。

## 對讀的限制（誠實說明）

- 左右對應是**人工依內容判斷**，不是逐字對齊。MA 段落切得較碎、MN 較長，所以一列可能是 1 對 3。
- **兩經順序不同處不重排南傳**：MA「欲無樂…我知如真」一段（第 12 列）對應南傳較前面的 MN 5–7（第 4 列）；表中以「見第 N 列」交叉指引標示。對照表每列左側有列號 1–17，僅供本文件內定位，非原典編號。
- 目前人工對照表有 MA100、MA101（`alignments/`）；其他經用自動近似對齊。
- 註釋含大量菩提比丘、智髻比丘英譯對照，頁尾註因此偏多，可略讀。
- **註釋是「每列之後」，不是真正的頁尾註。** WeasyPrint 對表格儲存格內的頁尾註處理不良，會讓整列被推到下一頁而留出大片空白，所以改成列後註。代價是跨頁的長列，註釋會在該列結束處（可能是下一頁）才出現。
- 字級可調：改 `print.css` 的 `html { font-size }`（正文）與 `.fn { font-size }`（註釋）後重新產生，頁數會隨之增減。

## 列印設定

- A4、**縮放 100%（實際大小）**，不要選「符合頁面」
- **雙面列印，長邊翻轉**
- 黑白即可

## 重新產生

```bash
pip install -r requirements.txt
python3 build.py MA100          # 只產生 output/MA100_A4.html（可用瀏覽器列印）
python3 build.py MA100 --pdf    # 另產 PDF（需 pip install weasyprint>=62 與 Noto Sans CJK TC 字型）
```

其他經（如 `MA101`）理論上可用 `python3 build.py MA101`，但未逐一測試；版面結構若與 MA100 不同可能需微調。


## 其他經（通用工具）

支援北傳四部：`MA`、`SA`、`DA`、`AA`（補零寬度自動處理）。一頁對應多部南傳經（如 SA1 ↔ 相應部 22.12/13/14/51）時，會合併成南傳欄並加小標。


```bash
python3 build.py SA1 --plan     # 先估算需要幾次網路請求（不發出請求）
python3 build.py SA1 --tex      # 抓取（自動遵守 60 秒間隔）並排版
python3 build.py MA99 --pdf     # 經號補零自動處理：MA099 / SA0001 / DA01 / AA001
```

沒有人工對照表的經，預設用**依字數比例的自動近似對齊**（封面會標明）。這**不是**語意對齊：用 MA100 檢驗，自動邊界與人工邊界完全吻合的僅約一半（16/33），其餘多為 ±1 段。
**全站規模、站方 robots.txt 規則與本工具的限制見 [docs/SITE.md](docs/SITE.md)** —— 重點：站方要求每次請求間隔 60 秒，北傳四部約 2087 經 ≈ 35 小時，本工具強制遵守、不提供繞過。

## 對照備註的來源標示

對照表每列的小字備註都會標明來源：

- **〔經文原有〕**：該字串確實出現在該列的經文裡（例：MA101 每段末的「當以數數念此第一相」）。**程式會驗證**：標為 `text` 的備註若在該列經文中找不到，會自動降級為編者判斷並警告。
- **〔編者〕**：編者判斷（例：「南傳此義見前：第 4 列」）。

另外，**左右哪一段對應哪一段本身一律是編者的人工判斷**，經文並不會標示南傳對應；只有北傳自身的標記（如「第一相」）可能是經文原有。在 `alignments/*.json` 用 `ma_note_by` / `mn_note_by`（`text` 或 `editor`）設定。

## 新增其他經的對照表

```bash
python3 build.py MA101 --list      # 列出兩部經的段落索引
cp alignments/MA100.json alignments/MA101.json   # 參照格式，改成該經的分組
python3 build.py MA101 --pdf
```

沒有 `alignments/<經號>.json` 的經會依序單欄排版（封面會標明「此經尚無逐段對照表」）。
設計決策、試錯紀錄與現成輪子調查見 [docs/WORKFLOW.md](docs/WORKFLOW.md)。

**站方限制：** 抓不到時（經號不存在、HTTP 500 或機器人驗證頁），工具會中止並不快取壞頁，不會繞過驗證。

## 授權

- **程式碼**：MIT（`LICENSE`）。
- **經文內容與產生的 PDF／HTML／TeX／對照表**：莊春江讀經站，**CC BY-NC-SA 4.0**（姓名標示－非商業性－相同方式分享）。本版為版面重排（改作），依「相同方式分享」同樣以 CC BY-NC-SA 4.0 釋出。詳見 [LICENSE-CONTENT.md](LICENSE-CONTENT.md)。
- 巴利語經文（來源為法雨道場 word 版，授權不明）**預設不收錄**：repo 內成品皆以 `--no-pali` 產生；自己本機要用可去掉該旗標。
