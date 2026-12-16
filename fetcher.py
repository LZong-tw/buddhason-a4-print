"""對 agama.buddhason.org 的禮貌抓取層。

- 遵守 robots.txt 的 crawl-delay（站方目前為 60 秒；讀不到時預設 60）。**沒有繞過或調低的選項。**
- 間隔以 cache/.last_request 的時間戳跨次執行保存。已快取的檔案不再請求。
- 誠實的 User-Agent，不偽裝成瀏覽器或其他爬蟲。
- 偵測機器人驗證頁(Cloudflare)：中止、不快取，不嘗試繞過。
"""
import re, subprocess, sys, time
from pathlib import Path

BASE = "https://agama.buddhason.org"
UA = "agama-a4-print/0.2 (personal on-demand print layout; honors robots.txt crawl-delay)"
PAD = {"MA": 3, "SA": 4, "DA": 2, "AA": 3}     # 各部經號補零寬度（取自各部索引頁的實際連結）


def parse_id(raw):
    m = re.fullmatch(r"([A-Za-z]{2})0*(\d+)", raw.strip())
    if not m or m.group(1).upper() not in PAD:
        sys.exit(f"經號格式不對或尚未支援：{raw}（支援：{', '.join(PAD)}；例：MA100、MA99、SA1、DA1、AA1）")
    p, n = m.group(1).upper(), int(m.group(2))
    return p, f"{p}{n:0{PAD[p]}d}"


def page_url(sid):
    return f"{BASE}/{sid[:2]}/{sid}.htm"


CHALLENGE_MARKS = ("One moment, please", "Bot Verification", "recaptcha", "Just a moment", "cf-challenge", "captcha")


def looks_like_challenge(txt):
    """站方的機器人驗證頁（Cloudflare 或 reCAPTCHA）。比對前 4000 字，標記不分大小寫。"""
    head = txt[:4000].lower()
    return any(m.lower() in head for m in CHALLENGE_MARKS)


def _has_expected(txt, expect):
    """expect 為 None（不檢查）、字串，或多個候選字串（任一出現即可，用於新舊兩種頁面版面）"""
    if not expect:
        return True
    cands = (expect,) if isinstance(expect, str) else tuple(expect)
    return any(c in txt for c in cands)


class Fetcher:
    def __init__(self, cache: Path):
        self.cache = cache
        self.cache.mkdir(exist_ok=True)
        self._delay = None

    def cached(self, name):
        return (self.cache / name).exists()

    @property
    def delay(self):
        if self._delay is None:
            self._delay = 60
            txt = self._get(BASE + "/robots.txt", "robots.txt", wait=60)
            m = re.search(r"crawl-delay:\s*(\d+)", txt or "", flags=re.I)
            if m:
                self._delay = int(m.group(1))
        return self._delay

    def _get(self, url, name, wait=None, expect=None):
        p = self.cache / name
        if p.exists():
            txt = p.read_text(encoding="utf-8-sig", errors="replace")
            # 快取（含使用者自行用瀏覽器存入的檔案）也要驗證；不對就說明，但不刪除使用者的檔案
            if looks_like_challenge(txt) or not _has_expected(txt, expect):
                sys.exit(f"cache/{name} 的內容不像預期的頁面（可能是驗證頁、只存了文字、或存得不完整）。\n"
                         "請用瀏覽器「另存新檔」，類型選「網頁，僅 HTML」(HTML only)，覆蓋同名檔後再試。")
            return txt
        wait = self.delay if wait is None else wait
        st = self.cache / ".last_request"
        last = float(st.read_text()) if st.exists() else 0.0
        need = wait - (time.time() - last)
        if need > 0:
            print(f"（遵守 robots.txt crawl-delay={wait}s，等待 {need:.0f} 秒…）", file=sys.stderr, flush=True)
            time.sleep(need)
        r = subprocess.run(["curl", "-fsS", "-A", UA, "-o", str(p), url], capture_output=True, text=True)
        st.write_text(str(time.time()))
        if r.returncode:
            p.unlink(missing_ok=True)
            sys.exit(f"抓取失敗：{url}\n{r.stderr.strip()}\n(經號是否存在？或站方暫時無法回應，請稍後再試)")
        txt = p.read_text(encoding="utf-8-sig", errors="replace")
        if looks_like_challenge(txt):
            p.unlink(missing_ok=True)
            sys.exit(f"站方回應了機器人驗證頁而非內容：{url}\n"
                     "本工具不繞過驗證，也不會重試。可能是請求過於頻繁或站方暫時啟用驗證；請等一段時間後再試，"
                     "或自行用瀏覽器開啟該頁、另存成 cache/ 底下的同名 .htm（人工通過驗證取得，工具會直接使用）。")
        if not _has_expected(txt, expect):
            p.unlink(missing_ok=True)
            sys.exit(f"回應內容不像預期（缺少 {expect!r}），已丟棄、不快取：{url}\n"
                     "可能是未識別的驗證頁、錯誤頁，或站方改版。")
        return txt

    def get(self, url, name, expect=None):
        return self._get(url, name, expect=expect)
