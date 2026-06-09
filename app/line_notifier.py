"""
LINE Notify 通知モジュール。
- トークンは data/line_config.json に保存（.gitignore済み）
- 自動送信は is_enabled()=True かつ notify() 呼び出し時のみ
- テスト送信はボタン押下の手動操作のみ
- 自動送信の有効化はユーザー承認後に実装予定
"""
import json
import os
import requests
from pathlib import Path

from app.models import Project

CONFIG_PATH = Path(__file__).parent.parent / "data" / "line_config.json"
LINE_NOTIFY_URL = "https://notify-api.line.me/api/notify"
RANK_ORDER = {"S": 4, "A": 3, "B": 2, "C": 1, "D": 0}


def load_config() -> dict:
    if CONFIG_PATH.exists():
        try:
            return json.loads(CONFIG_PATH.read_text(encoding="utf-8"))
        except Exception:
            pass
    return {"token": "", "enabled": False, "min_rank": "A"}


def save_config(config: dict) -> None:
    CONFIG_PATH.parent.mkdir(exist_ok=True)
    CONFIG_PATH.write_text(json.dumps(config, ensure_ascii=False, indent=2), encoding="utf-8")


def get_token() -> str:
    """環境変数 → Streamlit Secrets → ローカル設定ファイルの順で取得"""
    token = os.getenv("LINE_NOTIFY_TOKEN", "")
    if not token:
        try:
            import streamlit as st
            token = st.secrets.get("LINE_NOTIFY_TOKEN", "")
        except Exception:
            pass
    if not token:
        token = load_config().get("token", "")
    return token


def is_enabled() -> bool:
    return load_config().get("enabled", False)


def get_min_rank() -> str:
    return load_config().get("min_rank", "A")


def should_notify(p: Project) -> bool:
    """案件が通知対象かどうか判定"""
    if not p.priority:
        return False
    min_rank = get_min_rank()
    return RANK_ORDER.get(p.priority, 0) >= RANK_ORDER.get(min_rank, 3)


def format_message(p: Project) -> str:
    return (
        f"\n新着案件【{p.priority}ランク・{p.score}点】\n"
        f"{p.title}\n"
        f"予算: {p.budget_display}\n"
        f"競合: {p.proposals_count}件\n"
        f"受注確率: {p.win_probability}%\n"
        f"難易度: {p.difficulty}\n"
        f"{p.url}"
    )


def test_connection(token: str) -> tuple[bool, str]:
    """テストメッセージを送信（手動ボタン押下時のみ使用）"""
    if not token:
        return False, "トークンが入力されていません"
    try:
        resp = requests.post(
            LINE_NOTIFY_URL,
            headers={"Authorization": f"Bearer {token}"},
            data={"message": "\n【テスト】CrowdWorks通知システムの接続テストです。正常に動作しています。"},
            timeout=10,
        )
        if resp.status_code == 200:
            return True, "テスト送信成功"
        if resp.status_code == 401:
            return False, "認証エラー: トークンが無効です"
        return False, f"エラー {resp.status_code}: {resp.text[:80]}"
    except requests.exceptions.Timeout:
        return False, "タイムアウト（10秒）。ネットワークを確認してください"
    except Exception as e:
        return False, f"接続エラー: {str(e)[:80]}"


def notify(p: Project) -> tuple[bool, str]:
    """
    案件通知を送信する。
    enabled=False の場合は送信せず理由を返す。
    ※ 自動呼び出しはユーザー承認後に crawler.py へ組み込み予定。
    """
    if not is_enabled():
        return False, "自動通知は無効（設定で有効化してください）"
    token = get_token()
    if not token:
        return False, "LINEトークンが未設定"
    if not should_notify(p):
        return False, f"{p.priority}ランクは通知対象外（最低: {get_min_rank()}ランク）"
    try:
        resp = requests.post(
            LINE_NOTIFY_URL,
            headers={"Authorization": f"Bearer {token}"},
            data={"message": format_message(p)},
            timeout=10,
        )
        if resp.status_code == 200:
            return True, "通知送信済み"
        return False, f"送信エラー {resp.status_code}"
    except Exception as e:
        return False, f"送信エラー: {str(e)[:60]}"
