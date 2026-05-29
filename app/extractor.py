import json
import re
from datetime import datetime
from app.models import Project
from app.draft_generator import _get_api_key


EXTRACTION_PROMPT = """\
以下はクラウドワークスの案件ページのテキスト内容です。
案件情報を抽出してJSONのみで返してください（前置き・説明文不要）。

【ページ内容】
{content}

【出力形式】
{{
  "title": "案件タイトル",
  "description": "案件説明を200文字以内に要約",
  "budget_min": 最低予算の整数（円、不明は0）,
  "budget_max": 最高予算の整数（円、不明は0）,
  "budget_type": "fixed" または "hourly",
  "client_rating": クライアント評価の小数（0.0〜5.0、不明は0.0）,
  "client_reviews": レビュー件数の整数（不明は0）,
  "proposals_count": 現在の応募数の整数（不明は0）,
  "category": "カテゴリ名",
  "skills": "スキル1 スキル2 スキル3（スペース区切り）",
  "deadline": "YYYY-MM-DD形式の文字列またはnull"
}}"""


def extract_project(url: str, content: str) -> Project:
    """ページ内容からProject情報をClaudeで抽出する"""
    api_key = _get_api_key()
    if api_key:
        data = _extract_with_claude(content, api_key)
    else:
        data = _extract_with_rules(content)

    p = Project()
    p.title = _str(data.get("title")) or "（タイトル不明）"
    p.description = _str(data.get("description"))
    p.budget_min = _int(data.get("budget_min"))
    p.budget_max = _int(data.get("budget_max"))
    p.budget_type = _str(data.get("budget_type")) or "fixed"
    p.client_rating = _float(data.get("client_rating"))
    p.client_reviews = _int(data.get("client_reviews"))
    p.proposals_count = _int(data.get("proposals_count"))
    p.category = _str(data.get("category"))
    p.skills = _str(data.get("skills"))
    p.deadline = _date(data.get("deadline"))
    p.url = url
    p.created_at = datetime.now().isoformat()
    return p


def _extract_with_claude(content: str, api_key: str) -> dict:
    import anthropic
    client = anthropic.Anthropic(api_key=api_key)

    truncated = content[:6000] if len(content) > 6000 else content

    message = client.messages.create(
        model="claude-haiku-4-5-20251001",
        max_tokens=1024,
        messages=[{"role": "user", "content": EXTRACTION_PROMPT.format(content=truncated)}],
    )

    raw = message.content[0].text
    match = re.search(r"\{.*\}", raw, re.DOTALL)
    if match:
        return json.loads(match.group())
    return {}


def _extract_with_rules(content: str) -> dict:
    """APIキーなしのフォールバック（簡易ルールベース）"""
    lines = [l.strip() for l in content.split("\n") if l.strip()]
    data: dict = {
        "title": lines[0] if lines else "（タイトル不明）",
        "description": " ".join(lines[1:8]),
        "budget_min": 0,
        "budget_max": 0,
        "budget_type": "fixed",
        "client_rating": 0.0,
        "client_reviews": 0,
        "proposals_count": 0,
        "category": "",
        "skills": "",
        "deadline": None,
    }

    # 予算を正規表現で抽出
    amounts = re.findall(r"(\d{1,3}(?:,\d{3})+|\d{4,})\s*円", content)
    if amounts:
        vals = sorted(int(a.replace(",", "")) for a in amounts[:4])
        data["budget_min"] = vals[0]
        data["budget_max"] = vals[-1] if len(vals) > 1 else 0

    if "時給" in content or "hourly" in content.lower():
        data["budget_type"] = "hourly"

    # 応募数
    m = re.search(r"(\d+)\s*人が応募|応募数[：:]\s*(\d+)", content)
    if m:
        data["proposals_count"] = int(m.group(1) or m.group(2))

    return data


# ── 型変換ユーティリティ ──────────────────────────

def _str(v) -> str:
    return str(v).strip() if v is not None else ""


def _int(v) -> int:
    try:
        return int(str(v).replace(",", "").strip())
    except Exception:
        return 0


def _float(v) -> float:
    try:
        return float(str(v).strip())
    except Exception:
        return 0.0


def _date(v) -> str | None:
    if not v or str(v).lower() == "null":
        return None
    s = str(v).strip()
    # YYYY-MM-DD 形式ならそのまま
    if re.match(r"\d{4}-\d{2}-\d{2}", s):
        return s[:10]
    return None
