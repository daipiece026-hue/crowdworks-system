"""
CrowdWorks公開案件の自動巡回エンジン。
- 公開検索ページからURLを一括収集
- 各案件ページをFirecrawlで取得
- Claude で構造化・スコアリングしてDB保存
- 2〜3秒のレート制限で過負荷を防ぐ
"""
import re
import time
from typing import Generator
from urllib.parse import urlencode

from app import database as db
from app.extractor import extract_project
from app.scorer import score_project

BASE_SEARCH_URL = "https://crowdworks.jp/public/jobs/search"
SEARCH_DELAY = 3   # 検索ページ取得後の待機秒数
JOB_DELAY = 2      # 案件ページ取得間の待機秒数


def build_search_url(keyword: str) -> str:
    params = {
        "search[keyword]": keyword,
        "order": "score",
        "keep_search_condition": "1",
    }
    return f"{BASE_SEARCH_URL}?{urlencode(params)}"


def crawl(
    keywords: list[str],
    max_per_keyword: int = 10,
    min_score: int = 40,
) -> Generator[dict, None, None]:
    """
    案件を巡回するジェネレータ。
    各ステップで {"type": "info"|"success"|"warning"|"error"|"done", "message": str} を yield する。
    """
    existing_urls = {p.url for p in db.get_all_projects() if p.url}
    total_added = 0

    for keyword in keywords:
        search_url = build_search_url(keyword)
        yield {"type": "info", "message": f"「{keyword}」を検索中..."}

        try:
            time.sleep(SEARCH_DELAY)
            content = _fetch_page(search_url)
            job_urls = _extract_job_urls(content)

            if not job_urls:
                yield {"type": "warning", "message": f"「{keyword}」: 案件URLが見つかりませんでした"}
                continue

            new_urls = [u for u in job_urls if u not in existing_urls][:max_per_keyword]
            yield {"type": "info", "message": f"「{keyword}」: {len(job_urls)}件発見 → 新規{len(new_urls)}件を取得します"}

            for url in new_urls:
                time.sleep(JOB_DELAY)
                try:
                    job_content = _fetch_page(url)
                    if not job_content or len(job_content) < 300:
                        yield {"type": "warning", "message": f"内容が取得できませんでした: {url[-30:]}"}
                        continue

                    p = extract_project(url, job_content)
                    score_project(p)

                    if not p.title or p.title == "（タイトル不明）":
                        yield {"type": "warning", "message": "タイトル不明のためスキップ"}
                        continue

                    if p.score < min_score:
                        yield {"type": "info", "message": f"スコア{p.score}点（{min_score}点未満）のためスキップ: {p.title[:30]}"}
                        continue

                    db.upsert_project(p)
                    existing_urls.add(url)
                    total_added += 1
                    yield {
                        "type": "success",
                        "message": f"[{p.priority}・{p.score}点] {p.title[:45]}",
                    }

                except Exception as e:
                    yield {"type": "error", "message": f"取得エラー: {str(e)[:80]}"}

        except Exception as e:
            yield {"type": "error", "message": f"「{keyword}」検索エラー: {str(e)[:80]}"}

    yield {"type": "done", "message": f"巡回完了: {total_added}件をDBに追加しました"}


def _fetch_page(url: str) -> str:
    from app.url_scraper import _get_firecrawl_key, _scrape_with_firecrawl, _scrape_with_requests
    key = _get_firecrawl_key()
    if key:
        try:
            return _scrape_with_firecrawl(url, key)
        except Exception:
            # Firecrawl失敗時はrequestsにフォールバック
            pass
    return _scrape_with_requests(url)


def _extract_job_urls(content: str) -> list[str]:
    """検索結果ページから案件URLを抽出（絶対URL・相対URL両対応）"""
    absolute = re.findall(r'https://crowdworks\.jp/public/jobs/(\d+)', content)
    relative = re.findall(r'(?<!\d)/public/jobs/(\d+)', content)
    all_ids = list(dict.fromkeys(absolute + relative))  # 順序を保ちつつ重複除去
    return [f"https://crowdworks.jp/public/jobs/{jid}" for jid in all_ids]
