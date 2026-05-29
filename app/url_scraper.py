import os
import time

# 許可するURLパターン（公開ページのみ）
ALLOWED_URL_PATTERNS = [
    "crowdworks.jp/public/jobs/",
    "crowdworks.jp/public/employees/",
]

RATE_LIMIT_DELAY = 2  # 過度なアクセスを防ぐための待機秒数


def scrape_url(url: str) -> str:
    """
    公開CrowdWorksページの内容をMarkdownで取得する。
    Firecrawl APIキーがあればFirecrawlを使用、なければrequests+BSで取得。
    """
    validate_url(url)
    time.sleep(RATE_LIMIT_DELAY)

    key = _get_firecrawl_key()
    if key:
        return _scrape_with_firecrawl(url, key)
    return _scrape_with_requests(url)


def validate_url(url: str) -> None:
    """公開ページ以外は拒否する"""
    if not any(pat in url for pat in ALLOWED_URL_PATTERNS):
        raise ValueError(
            "対応しているURLは CrowdWorks の公開案件ページ"
            "（https://crowdworks.jp/public/jobs/XXXXX）のみです。"
        )


def _get_firecrawl_key() -> str:
    key = os.getenv("FIRECRAWL_API_KEY", "")
    if key:
        return key
    try:
        import streamlit as st
        key = st.secrets.get("FIRECRAWL_API_KEY", "")
    except Exception:
        pass
    return key


def _scrape_with_firecrawl(url: str, api_key: str) -> str:
    try:
        from firecrawl import FirecrawlApp
    except ImportError:
        raise ImportError(
            "firecrawl-py がインストールされていません。"
            "requirements.txt に firecrawl-py を追加して再デプロイしてください。"
        )
    app = FirecrawlApp(api_key=api_key)
    doc = app.scrape(url, formats=["markdown"])
    return doc.markdown or ""


def _scrape_with_requests(url: str) -> str:
    """FirecrawlキーなしのフォールバックHTMLパーサー"""
    import requests
    from bs4 import BeautifulSoup

    headers = {
        "User-Agent": (
            "Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) "
            "AppleWebKit/537.36 (KHTML, like Gecko) Chrome/124.0 Safari/537.36"
        ),
        "Accept-Language": "ja,en;q=0.9",
    }
    resp = requests.get(url, headers=headers, timeout=15)
    resp.raise_for_status()

    soup = BeautifulSoup(resp.text, "html.parser")
    for tag in soup(["script", "style", "nav", "footer", "header"]):
        tag.decompose()

    return soup.get_text(separator="\n", strip=True)
