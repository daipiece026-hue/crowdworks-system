"""
案件AI分析モジュール。
Claude API（Haiku）で受注確率・収益性・納品難易度を分析する。
APIキーがない場合はルールベースのフォールバックを使用。
"""
import json
import os
import re

from app.models import Project

_PROMPT = """\
以下のクラウドワークス案件を分析し、JSONのみ返してください（説明文不要）。

タイトル: {title}
説明: {description}
予算: {budget}
スキル: {skills}
スコア: {score}点（{priority}ランク）
AI活用スコア: {ai_score}/100
応募数: {proposals}件
難易度判定: {difficulty}

返すJSON:
{{
  "win_rate": 受注確率%(0-100の整数),
  "expected_profit": 予想利益・円(整数。固定報酬は予算×0.7、時給案件は月5万想定),
  "work_hours_min": 作業時間・最小(整数・時間単位),
  "work_hours_max": 作業時間・最大(整数・時間単位),
  "claude_code_deliverable": "yes" か "partial" か "no",
  "claude_code_reason": "Claude Codeで納品可能かの理由（1文・日本語）",
  "advice": "応募判断のアドバイス（1文・日本語）"
}}

claude_code_deliverable の基準:
- yes: スクレイピング・自動化・データ処理・ライティング・SNS運用等、AIツール主体で完結できる
- partial: 一部AIで効率化できるが、手作業・専門知識・人的判断が必要
- no: インフラ構築・チーム開発・対面作業・高難度技術等でAI活用が難しい"""


def analyze_project(p: Project) -> dict:
    """案件を分析して結果dictを返す。Claude API失敗時はフォールバック。"""
    api_key = _get_api_key()
    if api_key:
        result = _analyze_with_claude(p, api_key)
        if result:
            return result
    return _fallback_analysis(p)


def _analyze_with_claude(p: Project, api_key: str) -> dict | None:
    try:
        import anthropic
        client = anthropic.Anthropic(api_key=api_key)

        msg = client.messages.create(
            model="claude-haiku-4-5-20251001",
            max_tokens=400,
            messages=[{
                "role": "user",
                "content": _PROMPT.format(
                    title=p.title,
                    description=(p.description or "")[:600],
                    budget=p.budget_display,
                    skills=p.skills or "不明",
                    score=p.score,
                    priority=p.priority,
                    ai_score=p.ai_score,
                    proposals=p.proposals_count,
                    difficulty=p.difficulty or "不明",
                ),
            }],
        )

        text = msg.content[0].text.strip()
        m = re.search(r'\{.*\}', text, re.DOTALL)
        if not m:
            return None
        data = json.loads(m.group())
        required = {"win_rate", "expected_profit", "work_hours_min", "work_hours_max",
                    "claude_code_deliverable", "claude_code_reason", "advice"}
        if required.issubset(data.keys()):
            return data
    except Exception:
        pass
    return None


def _fallback_analysis(p: Project) -> dict:
    """ルールベースの簡易分析（APIなし時）"""
    # 受注確率
    n = p.proposals_count
    wr = {0: 60, 1: 55, 2: 50, 3: 45}.get(n) or (30 if n <= 8 else 18 if n <= 15 else 8)
    if p.ai_score >= 80:
        wr = min(80, wr + 15)
    elif p.ai_score >= 60:
        wr = min(70, wr + 8)

    # 予想利益
    budget = p.budget_max if p.budget_max > 0 else p.budget_min
    if p.budget_type == "hourly":
        expected_profit = 50000
    elif budget > 0:
        expected_profit = int(budget * 0.7)
    else:
        expected_profit = 0

    # 作業時間（概算）
    if p.budget_type == "hourly":
        wh_min, wh_max = 20, 40
    elif budget >= 200000:
        wh_min, wh_max = 80, 160
    elif budget >= 80000:
        wh_min, wh_max = 30, 80
    elif budget >= 30000:
        wh_min, wh_max = 5, 20
    elif budget > 0:
        wh_min, wh_max = 1, 5
    else:
        wh_min, wh_max = 3, 10

    # Claude Code納品判定
    if p.ai_score >= 80:
        deliverable, reason = "yes", "AI活用スコアが高くClaude Codeで対応可能な案件です。"
    elif p.ai_score >= 50:
        deliverable, reason = "partial", "一部AIで効率化できますが手作業が必要な部分があります。"
    else:
        deliverable, reason = "no", "AI活用が難しく手動作業が中心になる可能性があります。"

    # アドバイス
    if p.priority == "S":
        advice = "最優先で応募してください。競合が増える前に素早くアプローチを。"
    elif p.priority == "A":
        advice = "積極的に応募を検討してください。スコア・条件ともに良好です。"
    elif p.priority == "B":
        advice = "競合数と予算を確認してから応募を判断してください。"
    else:
        advice = "難易度または条件が厳しいため慎重に判断してください。"

    return {
        "win_rate": wr,
        "expected_profit": expected_profit,
        "work_hours_min": wh_min,
        "work_hours_max": wh_max,
        "claude_code_deliverable": deliverable,
        "claude_code_reason": reason,
        "advice": advice,
        "_source": "fallback",
    }


def _get_api_key() -> str:
    key = os.getenv("ANTHROPIC_API_KEY", "")
    if key:
        return key
    try:
        import streamlit as st
        return st.secrets.get("ANTHROPIC_API_KEY", "")
    except Exception:
        return ""
