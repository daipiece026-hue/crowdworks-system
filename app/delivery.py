"""
受注案件の納品支援モジュール。
- タスク分解・実装計画の生成
- Claude Codeへのプロンプト生成
- 進捗報告・納品メッセージのテンプレート生成
"""
from app.models import Project
from app.draft_generator import _get_api_key


PLAN_PROMPT = """\
あなたはフリーランス案件の納品支援アドバイザーです。
以下の受注案件を、Claude Code（AIコーディングツール）を使って実装・納品するための計画を作成してください。

【案件情報】
タイトル: {title}
説明: {description}
スキル要件: {skills}
予算: {budget}

【前提】
- 実装者は実務未経験のフリーランサー
- Claude Codeに指示を出しながらコードを生成・実装する
- Python・スクレイピング・データ処理・AIツール活用が主な対応領域

以下の形式で出力してください（Markdownで）：

## 📋 タスク分解（5〜8ステップ）
（ステップごとに1〜2行の説明）

## 🤖 Claude Codeへの指示例
（そのままClaude Codeにコピペできるプロンプトを2〜3個、コードブロックで）

## ✅ 納品物チェックリスト
（チェックボックス形式）

## 📝 クライアントへの中間報告テンプレート
（丁寧な日本語、120〜150文字）

## 📬 納品時のメッセージテンプレート
（丁寧な日本語、150〜200文字）
"""

CODE_PROMPT = """\
以下の案件のPython実装を進めるためのClaude Codeプロンプトを生成してください。

タイトル: {title}
説明: {description}
スキル: {skills}

プロンプトを3段階で作ってください：
1. 要件確認・設計（Claude Codeに最初に貼るプロンプト）
2. 実装依頼（コーディングを依頼するプロンプト）
3. テスト・修正依頼（動作確認・バグ修正を依頼するプロンプト）

各プロンプトはコードブロック（```）で囲んでください。
"""


def generate_delivery_plan(project: Project) -> str:
    api_key = _get_api_key()
    if not api_key:
        return _fallback_plan(project)

    import anthropic
    client = anthropic.Anthropic(api_key=api_key)
    message = client.messages.create(
        model="claude-haiku-4-5-20251001",
        max_tokens=2048,
        messages=[{
            "role": "user",
            "content": PLAN_PROMPT.format(
                title=project.title,
                description=project.description[:500],
                skills=project.skills,
                budget=project.budget_display,
            ),
        }],
    )
    return message.content[0].text


def generate_claude_code_prompts(project: Project) -> str:
    api_key = _get_api_key()
    if not api_key:
        return _fallback_code_prompts(project)

    import anthropic
    client = anthropic.Anthropic(api_key=api_key)
    message = client.messages.create(
        model="claude-haiku-4-5-20251001",
        max_tokens=2048,
        messages=[{
            "role": "user",
            "content": CODE_PROMPT.format(
                title=project.title,
                description=project.description[:400],
                skills=project.skills,
            ),
        }],
    )
    return message.content[0].text


def _fallback_plan(p: Project) -> str:
    return f"""## 📋 タスク分解

1. **要件確認** — クライアントに不明点を確認し、仕様を確定する
2. **環境準備** — 必要なライブラリをインストールする（pip install ...）
3. **プロトタイプ作成** — 小さな動作確認コードを書く
4. **本実装** — Claude Codeに依頼して主要機能を実装する
5. **テスト** — サンプルデータで動作確認・エラー修正
6. **ドキュメント作成** — 使い方・READMEを作成する
7. **納品** — 成果物をまとめてクライアントに送付する

## 🤖 Claude Codeへの指示例

```
{p.title}のPythonスクリプトを作成してください。
要件: {p.description[:200]}
必要な技術: {p.skills}
初心者でも理解できるようにコメントを詳しく入れてください。
```

## ✅ 納品物チェックリスト

- [ ] 要件をすべて満たしているか確認
- [ ] エラーが出ずに動作するか確認
- [ ] 使い方の説明（README）を作成
- [ ] サンプルデータやサンプル出力を用意
- [ ] 納品メッセージを作成

## 📝 クライアントへの中間報告テンプレート

お世話になっております。{p.title}の進捗をご報告いたします。
現在、主要機能の実装が完了し、動作確認を進めております。
予定通り納品できる見込みです。不明点がございましたらお気軽にご連絡ください。

## 📬 納品時のメッセージテンプレート

お世話になっております。{p.title}の成果物をお送りします。
ご要件の通りに実装いたしました。ご不明点やご要望がございましたら、
遠慮なくお申し付けください。引き続きよろしくお願いいたします。"""


def _fallback_code_prompts(p: Project) -> str:
    return f"""## Step 1: 要件確認・設計

```
以下の案件を実装します。まず要件を整理して、実装計画を教えてください。

案件: {p.title}
説明: {p.description[:300]}
使用技術: {p.skills}

どのようなファイル構成・関数構成にするべきか、
初心者向けにわかりやすく教えてください。
```

## Step 2: 実装依頼

```
先ほどの設計に基づいて、{p.title}のPythonスクリプトを実装してください。
- コメントを詳しく入れてください
- エラーハンドリングも含めてください
- 実行方法も教えてください
```

## Step 3: テスト・修正依頼

```
このコードをテストしたところ、以下のエラーが出ました:
[エラー内容をここに貼り付け]

原因と修正方法を教えてください。
```"""
