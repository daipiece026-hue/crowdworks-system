import os
from app.models import Project, Draft
from app import database as db
from config import MY_SKILLS


MY_PROFILE = """
・AIツール（ChatGPT・Claude）を活用して効率的に作業します
・得意分野：Python自動化、スクレイピング、データ処理、Streamlitアプリ開発
・丁寧なコミュニケーションと納期厳守を心がけています
・不明点は事前に確認し、認識のズレなく納品します
"""


def _get_api_key() -> str:
    """ローカル（.env）とStreamlit Cloud（st.secrets）の両方からAPIキーを取得"""
    key = os.getenv("ANTHROPIC_API_KEY", "")
    if key:
        return key
    try:
        import streamlit as st
        key = st.secrets.get("ANTHROPIC_API_KEY", "")
    except Exception:
        pass
    return key


def generate_draft(project: Project, custom_profile: str = "") -> str:
    profile = custom_profile or MY_PROFILE
    api_key = _get_api_key()

    if api_key:
        return _generate_with_claude(project, profile, api_key)
    return _generate_template(project)


def _generate_with_claude(project: Project, profile: str, api_key: str) -> str:
    import anthropic
    client = anthropic.Anthropic(api_key=api_key)

    prompt = f"""以下のクラウドワークス案件に対する応募文を作成してください。

【案件情報】
タイトル: {project.title}
説明: {project.description}
予算: {project.budget_display}
カテゴリ: {project.category}
必要スキル: {project.skills}

【自分のプロフィール】
{profile}

【応募文の要件】
- 400〜600文字程度
- 案件の要件に具体的に言及する
- AIツールを活用して効率的に対応できることをアピール
- 納期・コミュニケーションへの姿勢を示す
- 丁寧だが簡潔な文体
- 最後に「よろしくお願いいたします」で締める

応募文のみを出力してください（前置き不要）。"""

    message = client.messages.create(
        model="claude-haiku-4-5-20251001",
        max_tokens=1024,
        messages=[{"role": "user", "content": prompt}],
    )
    return message.content[0].text


def _generate_template(project: Project) -> str:
    skills_list = project.skills_list
    my_matching = [
        s for s in MY_SKILLS
        if any(s.lower() in sk.lower() or sk.lower() in s.lower() for sk in skills_list)
    ]

    skill_mention = ""
    if my_matching:
        skill_mention = f"特に{', '.join(my_matching[:3])}については対応実績があります。"

    return f"""はじめまして。応募させていただきます。

「{project.title}」の案件を拝見し、ぜひお力になれればと思いご連絡いたしました。

【自己紹介・対応方針】
AIツール（ChatGPT・Claude）を積極的に活用することで、効率的かつ高品質な成果物を提供します。{skill_mention}
ご要件を丁寧にヒアリングした上で作業を進め、進捗は定期的にご報告いたします。

【本案件への取り組み方】
まず仕様を確認し、認識のズレがないよう事前に合意を取ります。
不明点があれば遠慮なくご質問しながら進めますので、初めてのご依頼の方もお気軽にどうぞ。
納期厳守を最優先に取り組みます。

ご不明な点があればお気軽にメッセージください。
どうぞよろしくお願いいたします。"""


def save_and_get_draft(project_id: int, content: str) -> Draft:
    existing = db.get_drafts(project_id)
    version = len(existing) + 1
    draft = Draft(project_id=project_id, content=content, version=version)
    draft.id = db.save_draft(draft)
    return draft
