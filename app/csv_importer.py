import csv
import io
from datetime import datetime
from app.models import Project
from app import database as db
from app.scorer import score_project


COLUMN_MAP = {
    "タイトル": "title",
    "title": "title",
    "案件名": "title",
    "説明": "description",
    "description": "description",
    "詳細": "description",
    "最低予算": "budget_min",
    "budget_min": "budget_min",
    "最高予算": "budget_max",
    "budget_max": "budget_max",
    "予算": "budget_min",
    "budget": "budget_min",
    "予算タイプ": "budget_type",
    "budget_type": "budget_type",
    "クライアント評価": "client_rating",
    "client_rating": "client_rating",
    "評価": "client_rating",
    "レビュー数": "client_reviews",
    "client_reviews": "client_reviews",
    "応募数": "proposals_count",
    "proposals_count": "proposals_count",
    "カテゴリ": "category",
    "category": "category",
    "スキル": "skills",
    "skills": "skills",
    "技術": "skills",
    "締め切り": "deadline",
    "deadline": "deadline",
    "掲載日": "posted_at",
    "posted_at": "posted_at",
    "URL": "url",
    "url": "url",
    "リンク": "url",
}


def import_csv(content: str | bytes) -> tuple[int, int, list[str]]:
    """Returns (imported_count, skipped_count, errors)"""
    if isinstance(content, bytes):
        content = content.decode("utf-8-sig")

    reader = csv.DictReader(io.StringIO(content))
    imported = 0
    skipped = 0
    errors = []

    for i, row in enumerate(reader, start=2):
        try:
            p = _row_to_project(row)
            if not p.title:
                skipped += 1
                continue
            score_project(p)
            db.upsert_project(p)
            imported += 1
        except Exception as e:
            errors.append(f"行{i}: {e}")
            skipped += 1

    return imported, skipped, errors


def _row_to_project(row: dict) -> Project:
    mapped = {}
    for col, val in row.items():
        key = COLUMN_MAP.get(col.strip(), None)
        if key:
            mapped[key] = val.strip() if val else ""

    p = Project()
    p.title = mapped.get("title", "")
    p.description = mapped.get("description", "")
    p.budget_min = _to_int(mapped.get("budget_min", 0))
    p.budget_max = _to_int(mapped.get("budget_max", 0))
    p.budget_type = mapped.get("budget_type", "fixed") or "fixed"
    p.client_rating = _to_float(mapped.get("client_rating", 0))
    p.client_reviews = _to_int(mapped.get("client_reviews", 0))
    p.proposals_count = _to_int(mapped.get("proposals_count", 0))
    p.category = mapped.get("category", "")
    p.skills = mapped.get("skills", "")
    p.deadline = mapped.get("deadline") or None
    p.posted_at = mapped.get("posted_at") or None
    p.url = mapped.get("url", "")
    p.created_at = datetime.now().isoformat()
    return p


def _to_int(val) -> int:
    try:
        return int(str(val).replace(",", "").replace("円", "").strip())
    except (ValueError, TypeError):
        return 0


def _to_float(val) -> float:
    try:
        return float(str(val).strip())
    except (ValueError, TypeError):
        return 0.0


def generate_sample_csv() -> str:
    rows = [
        ["タイトル", "説明", "最低予算", "最高予算", "予算タイプ", "クライアント評価", "レビュー数", "応募数", "カテゴリ", "スキル", "締め切り", "URL"],
        ["PythonでWebスクレイピング開発", "ECサイトの商品情報を自動収集するスクリプト作成", "50000", "100000", "fixed", "4.8", "23", "5", "システム開発", "Python,スクレイピング,BeautifulSoup", "2026-06-10", "https://crowdworks.jp/public/jobs/1001"],
        ["FastAPI + React フルスタック開発", "社内向け管理ツールのAPI設計と実装", "200000", "400000", "fixed", "4.5", "12", "8", "システム開発", "Python,FastAPI,React,TypeScript", "2026-06-20", "https://crowdworks.jp/public/jobs/1002"],
        ["データ分析ダッシュボード作成", "売上データをBIツールで可視化", "80000", "150000", "fixed", "4.2", "8", "15", "データ分析", "Python,pandas,Streamlit,データ分析", "2026-07-01", "https://crowdworks.jp/public/jobs/1003"],
        ["機械学習モデル構築", "需要予測モデルの設計・実装・評価", "300000", "500000", "fixed", "0.0", "0", "3", "機械学習", "Python,機械学習,scikit-learn,TensorFlow", "2026-06-15", "https://crowdworks.jp/public/jobs/1004"],
        ["WordPress保守・運用", "既存サイトのプラグイン更新と軽微な修正", "10000", "30000", "fixed", "3.8", "45", "25", "Web制作", "WordPress,PHP", "2026-06-30", "https://crowdworks.jp/public/jobs/1005"],
        ["AWS環境構築・インフラ設計", "EC2/RDS/S3を使ったシステム構築", "150000", "300000", "fixed", "4.9", "67", "2", "インフラ", "AWS,Docker,Terraform,Linux", "2026-06-05", "https://crowdworks.jp/public/jobs/1006"],
        ["Python時給案件・データ処理", "CSVデータの変換・クレンジング作業（継続）", "3500", "4500", "hourly", "4.6", "30", "7", "データ処理", "Python,SQL,pandas", "", "https://crowdworks.jp/public/jobs/1007"],
        ["Djangoアプリ開発", "既存DjangoアプリへのAPI機能追加", "100000", "200000", "fixed", "4.1", "5", "12", "システム開発", "Python,Django,REST API,SQL", "2026-06-25", "https://crowdworks.jp/public/jobs/1008"],
    ]
    output = io.StringIO()
    writer = csv.writer(output)
    writer.writerows(rows)
    return output.getvalue()
