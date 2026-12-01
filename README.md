# MA100 A4 列印版

把 [莊春江工作室 中阿含100經](https://agama.buddhason.org/MA/MA100.htm)（含增壹阿含41品1經、南傳中部14經、巴利語、南北傳比對）重排成適合 A4 紙本閱讀的版面。

**成品：** [`output/MA100_A4.pdf`](output/MA100_A4.pdf)（14 頁 = 雙面 7 張）

## 兩個排版後端

| | `--tex`（LaTeX paracol，**推薦**） | `--pdf`（WeasyPrint） |
|---|---|---|
| 註釋位置 | **真正的頁尾註**，在各自那一欄的頁底 | 每列對照後的灰底註釋區 |
| 頁數 | 13 | 14 |
| 中文字型 | Noto Serif CJK（明體，適合長篇閱讀） | Noto Sans CJK（黑體） |
| 依賴 | xelatex + paracol + xeCJK（約數百 MB） | `pip install weasyprint` |
| 輸出 | `output/MA100_A4_tex.pdf` | `output/MA100_A4.pdf` |

```bash
python3 build.py MA100 --tex   # 需: apt install texlive-xetex texlive-latex-extra texlive-lang-chinese texlive-lang-cjk fonts-noto-cjk
python3 build.py MA100 --pdf   # 需: pip install -r requirements.txt
```

## 版型（WeasyPrint 版細節）

- **左北傳（中阿含100）／右南傳（中部14）逐段對讀**，依內容人工分成 17 列；表頭每頁重複。
- **註釋緊跟在各列對照之後**（小字雙欄），不用翻到經末。同一列左右引用相同名相註時只印一次。註號為全文連續編號。
- 增壹阿含41品1經（只有部分與 MA100 平行）接在對照表後，單欄排版；巴利語經文獨立起頁、雙欄。
- 留白壓縮：邊界 9–11 mm、正文 11pt、註釋 9pt。全文 14 頁（雙面 7 張）。
- 純黑白、有頁碼。

## 對讀的限制（誠實說明）

- 左右對應是**人工依內容判斷**，不是逐字對齊。MA 段落切得較碎、MN 較長，所以一列可能是 1 對 3。
- **兩經順序不同處不重排南傳**：MA「欲無樂…我知如真」一段（第 12 列）對應南傳較前面的 MN 5–7（第 4 列）；表中以「見第 N 列」交叉指引標示。對照表每列左側有列號 1–17，僅供本文件內定位，非原典編號。
- 目前只有 MA100 有對照表（`alignments/MA100.json`）；其他經退回單欄依序排版。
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


## 新增其他經的對照表

```bash
python3 build.py MA101 --list      # 列出兩部經的段落索引
cp alignments/MA100.json alignments/MA101.json   # 參照格式，改成該經的分組
python3 build.py MA101 --pdf
```

沒有 `alignments/<經號>.json` 的經會依序單欄排版（封面會標明「此經尚無逐段對照表」）。
設計決策、試錯紀錄與現成輪子調查見 [docs/WORKFLOW.md](docs/WORKFLOW.md)。

**站方限制：** 抓不到時（經號不存在、站方暫時回 HTTP 500 或機器人驗證頁），工具會中止並不快取壞頁，不會繞過驗證。注意站上網址是三位數補零（`MA099`），工具會自動補。

## 版權

經文、標點、註釋、比對皆為**莊春江**所作，版權屬原作者／原網站。本 repo 只提供版面重排工具與個人閱讀用成品，請於流通前確認原站的使用規範，並保留來源標示。
