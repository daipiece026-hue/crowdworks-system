"""
LINE Messaging API 通知モジュール。
LINE Notify は2025年3月31日に終了済みのため Messaging API を使用。

認証情報は Streamlit Secrets または環境変数から取得:
  LINE_CHANNEL_ACCESS_TOKEN
  LINE_USER_ID

通知ルール:
  - 対象: Sランク案件のみ
  - 上限: 1回の巡回で最大5件
  - 二重通知防止: 通知済みURLを data/line_notified_urls.json に記録
  - トークン未設定時はエラーにせず (False, reason) を返す
"""
import json
import os
import requests
from pathlib import Path

from app.models import Project

LINE_PUSH_URL = "https://api.line.me/v2/bot/message/push"
NOTIFIED_URLS_PATH = Path(__file__).parent.parent / "data" / "line_notified_urls.json"
MAX_NOTIFY_PER_CRAWL = 5


# ── 認証情報 ──────────────────────────────────────────────

def get_credentials() -> tuple[str, str]:
    """(channel_access_token, user_id) を返す。未設定は空文字。"""
    token = os.getenv("LINE_CHANNEL_ACCESS_TOKEN", "")
    user_id = os.getenv("LINE_USER_ID", "")
    if not token or not user_id:
        try:
            import streamlit as st
            token = token or st.secrets.get("LINE_CHANNEL_ACCESS_TOKEN", "")
            user_id = user_id or st.secrets.get("LINE_USER_ID", "")
        except Exception:
            pass
    return token, user_id


def is_configured() -> bool:
    """両方のキーが設定されているか"""
    token, user_id = get_credentials()
    return bool(token) and bool(user_id)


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
    """通知対象かどうか（Sランクかつ URL あり）"""
    return p.priority == "S" and bool(p.url)


def format_message(p: Project) -> str:
    return (
        f"【新着Sランク案件】\n"
        f"{p.title}\n\n"
        f"スコア: {p.score}点\n"
        f"予算: {p.budget_display}\n"
        f"競合: {p.proposals_count}件\n"
        f"{p.url}"
    )


# ── 送信 ─────────────────────────────────────────────────

def _push_message(token: str, user_id: str, text: str) -> tuple[bool, str]:
    try:
        resp = requests.post(
            LINE_PUSH_URL,
            headers={
                "Authorization": f"Bearer {token}",
                "Content-Type": "application/json",
            },
            json={"to": user_id, "messages": [{"type": "text", "text": text}]},
            timeout=10,
        )
        if resp.status_code == 200:
            return True, "送信成功"
        if resp.status_code == 401:
            return False, "認証エラー: LINE_CHANNEL_ACCESS_TOKEN が無効です"
        if resp.status_code == 400:
            return False, f"パラメータエラー: LINE_USER_ID を確認してください ({resp.text[:80]})"
        return False, f"エラー {resp.status_code}: {resp.text[:80]}"
    except requests.exceptions.Timeout:
        return False, "タイムアウト（10秒）"
    except Exception as e:
        return False, f"送信エラー: {str(e)[:80]}"


def test_connection() -> tuple[bool, str]:
    """テストメッセージを手動送信（設定画面のボタン用）"""
    token, user_id = get_credentials()
    if not token or not user_id:
        missing = []
        if not token:
            missing.append("LINE_CHANNEL_ACCESS_TOKEN")
        if not user_id:
            missing.append("LINE_USER_ID")
        return False, f"未設定: {', '.join(missing)}"
    return _push_message(
        token, user_id,
        "【テスト】CrowdWorks通知システムの接続テストです。\n正常に動作しています。",
    )


def notify(p: Project) -> tuple[bool, str]:
    """
    1件通知する。エラー時は例外を上げず (False, reason) を返す。
    ※ 自動呼び出しはユーザー承認後に crawler.py へ組み込み予定。
    """
    if not should_notify(p):
        return False, f"{p.priority}ランクは対象外（Sランクのみ）"
    if not is_configured():
        return False, "LINE_CHANNEL_ACCESS_TOKEN または LINE_USER_ID が未設定"
    if p.url and p.url in load_notified_urls():
        return False, "送信済み（二重通知防止）"

    token, user_id = get_credentials()
    ok, msg = _push_message(token, user_id, format_message(p))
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
