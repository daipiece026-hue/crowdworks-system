"""
Discord Webhook 通知モジュール。
新着Sランク案件を Discord チャンネルに通知する。

認証情報は Streamlit Secrets または環境変数から取得:
  DISCORD_WEBHOOK_URL

通知ルール:
  - 対象: Sランク案件のみ
  - 上限: 1回の巡回で最大5件
  - 二重通知防止: 通知済みURLを data/discord_notified_urls.json に記録
  - Webhook未設定時はエラーにせず (False, reason) を返す
"""
import json
import os
import requests
from pathlib import Path

from app.models import Project

NOTIFIED_URLS_PATH = Path(__file__).parent.parent / "data" / "discord_notified_urls.json"
MAX_NOTIFY_PER_CRAWL = 5
EMBED_COLOR_S_RANK = 0xFF6B00  # オレンジ


# ── 認証情報 ──────────────────────────────────────────────

def get_webhook_url() -> str:
    """DISCORD_WEBHOOK_URL を返す。未設定は空文字。"""
    url = os.getenv("DISCORD_WEBHOOK_URL", "")
    if not url:
        try:
            import streamlit as st
            url = st.secrets.get("DISCORD_WEBHOOK_URL", "")
        except Exception:
            pass
    return url


def is_configured() -> bool:
    return bool(get_webhook_url())


# ── 二重通知防止 ──────────────────────────────────────────

def load_notified_urls() -> set:
    if NOTIFIED_URLS_PATH.exists():
        try:
            return set(json.loads(NOTIFIED_URLS_PATH.read_text(encoding="utf-8")))
        except Exception:
            pass
    return set()


def save_notified_urls(urls: set) -> None:
    NOTIFIED_URLS_PATH.parent.mkdir(exist_ok=True)
    NOTIFIED_URLS_PATH.write_text(
        json.dumps(sorted(urls), ensure_ascii=False),
        encoding="utf-8",
    )


def _mark_as_notified(url: str) -> None:
    urls = load_notified_urls()
    urls.add(url)
    save_notified_urls(urls)


# ── 通知判定・フォーマット ─────────────────────────────────

def should_notify(p: Project) -> bool:
    return p.priority == "S" and bool(p.url)


def _build_embed(p: Project) -> dict:
    return {
        "title": p.title[:256],
        "url": p.url,
        "color": EMBED_COLOR_S_RANK,
        "fields": [
            {"name": "スコア", "value": f"{p.score}点", "inline": True},
            {"name": "予算", "value": p.budget_display, "inline": True},
            {"name": "競合", "value": f"{p.proposals_count}件", "inline": True},
        ],
        "footer": {"text": "CrowdWorks 新着Sランク案件"},
    }


# ── 送信 ─────────────────────────────────────────────────

def _post_webhook(webhook_url: str, content: str, embeds: list | None = None) -> tuple[bool, str]:
    payload: dict = {"content": content}
    if embeds:
        payload["embeds"] = embeds
    try:
        resp = requests.post(webhook_url, json=payload, timeout=10)
        if resp.status_code in (200, 204):
            return True, "送信成功"
        if resp.status_code == 401:
            return False, "認証エラー: Webhook URLが無効です"
        if resp.status_code == 404:
            return False, "Webhook URLが見つかりません（URLを確認してください）"
        return False, f"エラー {resp.status_code}: {resp.text[:80]}"
    except requests.exceptions.Timeout:
        return False, "タイムアウト（10秒）"
    except Exception as e:
        return False, f"送信エラー: {str(e)[:80]}"


def test_connection() -> tuple[bool, str]:
    """テストメッセージを送信（設定画面のボタン用）"""
    webhook_url = get_webhook_url()
    if not webhook_url:
        return False, "未設定: DISCORD_WEBHOOK_URL"
    return _post_webhook(
        webhook_url,
        "【テスト】CrowdWorks通知システムの接続テストです。\n正常に動作しています。",
    )


def notify(p: Project) -> tuple[bool, str]:
    """
    1件通知する。エラー時は例外を上げず (False, reason) を返す。
    ※ 自動呼び出しはユーザー承認後に crawler.py へ組み込み予定。
    """
    if not should_notify(p):
        return False, f"{p.priority}ランクは対象外（Sランクのみ）"
    webhook_url = get_webhook_url()
    if not webhook_url:
        return False, "DISCORD_WEBHOOK_URL が未設定"
    if p.url and p.url in load_notified_urls():
        return False, "送信済み（二重通知防止）"

    ok, msg = _post_webhook(
        webhook_url,
        "**【新着Sランク案件】**",
        embeds=[_build_embed(p)],
    )
    if ok and p.url:
        _mark_as_notified(p.url)
    return ok, msg


def notify_batch(projects: list[Project]) -> list[dict]:
    """
    複数案件を一括通知（最大 MAX_NOTIFY_PER_CRAWL 件）。
    自動巡回からの呼び出し用。承認後に crawler.py から呼び出し予定。
    returns: [{"title": ..., "ok": bool, "msg": str}, ...]
    """
    results = []
    sent = 0
    for p in projects:
        if sent >= MAX_NOTIFY_PER_CRAWL:
            break
        ok, msg = notify(p)
        results.append({"title": p.title[:40], "ok": ok, "msg": msg})
        if ok:
            sent += 1
    return results
