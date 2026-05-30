from datetime import datetime
from app.models import Project
from config import SCORING_WEIGHTS, PRIORITY_THRESHOLDS

# AIを使えば対応しやすい案件キーワード（高評価）
AI_HIGH_KEYWORDS = [
    # AI・自動化
    "python", "スクレイピング", "scraping", "csv", "excel", "自動化", "automation",
    "streamlit", "chatgpt", "claude", "gpt", "openai", "ai活用", "aiツール", "ai支援", "ai",
    # データ系
    "データ処理", "データ整理", "データ入力", "データ収集", "データ加工",
    "リサーチ", "調査",
    # ライティング・コンテンツ
    "ライティング", "記事作成", "記事", "コンテンツ", "文章作成", "コピーライティング",
    "seo", "ブログ執筆", "ブログ記事",
    # SNS・動画
    "sns運用", "sns", "instagram運用", "instagram", "インスタ",
    "youtube台本", "youtube", "ユーチューブ", "動画編集", "ショート動画", "リール",
    "投稿", "自動投稿",
    # その他AI対応
    "リスト作成", "rpa", "bot", "ボット", "自動集計",
    "requests", "beautifulsoup", "selenium", "pandas", "langchain",
    "継続", "長期", "定期", "毎月", "毎週",
]

# 中程度（AIで補助可能）
AI_MED_KEYWORDS = [
    "wordpress", "web制作", "ホームページ", "lp", "ランディングページ",
    "html", "css", "バナー", "ブログ", "テキスト", "翻訳", "入力",
]

# 減点対象キーワード（AI・初心者では対応困難または場違いな案件）
PENALTY_KEYWORDS = [
    # 技術系（難易度高）
    "react", "next.js", "nextjs", "vue.js", "vuejs", "angular",
    "aws", "docker", "kubernetes", "k8s", "terraform", "ansible",
    "機械学習", "deep learning", "ディープラーニング", "tensorflow", "pytorch",
    "インフラ設計", "サーバー構築", "本番運用", "ci/cd", "devops",
    "実務経験3年", "実務経験5年", "経験3年", "経験5年",
    "チーム開発", "アジャイル", "スクラム",
    # 対面・肉体労働・AI無関係
    "営業", "テレアポ", "電話営業", "訪問営業",
    "運転手", "ドライバー", "配送", "デリバリー",
    "liver", "ライバー", "モデル", "撮影モデル",
    "インタビュー出演", "出演", "覆面調査", "来店調査", "店舗調査",
    "口コミ", "アンケート", "モニター調査",
    "恋愛相談", "メンタル", "愚痴聞き",
]

# 継続性キーワード
CONTINUITY_KEYWORDS = [
    "継続", "長期", "定期", "毎月", "毎週", "週次", "月次",
    "リピート", "継続的", "継続依頼", "長期案件",
]


def score_project(p: Project) -> None:
    """プロジェクトのスコアリングフィールドをすべて更新する（in-place）"""
    ai_raw = _score_ai_usability(p)

    component_scores = {
        "win_probability": _score_win_probability(p, ai_raw),
        "ai_usability": ai_raw,
        "unit_price": _score_unit_price(p),
        "continuity": _score_continuity(p),
        "deadline_margin": _score_deadline_margin(p),
        "client_rating": _score_client_rating(p),
    }

    total = sum(
        component_scores[k] * SCORING_WEIGHTS[k] / 100
        for k in component_scores
    )
    final = round(total)

    if final >= PRIORITY_THRESHOLDS["S"]:
        priority = "S"
    elif final >= PRIORITY_THRESHOLDS["A"]:
        priority = "A"
    elif final >= PRIORITY_THRESHOLDS["B"]:
        priority = "B"
    elif final >= PRIORITY_THRESHOLDS["C"]:
        priority = "C"
    else:
        priority = "D"

    p.score = final
    p.priority = priority
    p.ai_score = ai_raw
    p.win_probability = _estimate_win_prob(p, ai_raw)
    p.estimated_hours = _estimate_hours(p)
    p.difficulty = _estimate_difficulty(p, ai_raw)


def score_all(projects: list[Project]) -> list[Project]:
    for p in projects:
        score_project(p)
    return projects


def get_score_breakdown(p: Project) -> dict:
    ai_raw = _score_ai_usability(p)
    return {
        "受注可能性": _score_win_probability(p, ai_raw),
        "AI活用可能性": ai_raw,
        "単価": _score_unit_price(p),
        "継続性": _score_continuity(p),
        "納期余裕": _score_deadline_margin(p),
        "クライアント評価": _score_client_rating(p),
    }


# ── 各スコア計算 ──────────────────────────────────────────

def _score_win_probability(p: Project, ai_raw: int) -> int:
    """競合数・減点キーワードから受注可能性を算出"""
    text = f"{p.title} {p.description} {p.skills}".lower()

    # 減点キーワードがあれば即低スコア
    penalty = sum(20 for kw in PENALTY_KEYWORDS if kw in text)

    n = p.proposals_count
    if n == 0:
        base = 100
    elif n <= 3:
        base = 85
    elif n <= 8:
        base = 70
    elif n <= 15:
        base = 50
    elif n <= 25:
        base = 30
    else:
        base = 15

    # AI活用度が高い案件は納品自信があるので加点
    if ai_raw >= 80:
        base = min(100, base + 10)

    return max(0, base - penalty)


def _score_ai_usability(p: Project) -> int:
    """AI（ChatGPT/Claude等）を活用して納品できる可能性"""
    text = f"{p.title} {p.description} {p.skills}".lower()

    # 減点対象が含まれていれば低スコア
    has_penalty = any(kw in text for kw in PENALTY_KEYWORDS)
    if has_penalty:
        return 10

    high = sum(1 for kw in AI_HIGH_KEYWORDS if kw in text)
    med = sum(1 for kw in AI_MED_KEYWORDS if kw in text)

    if high >= 4:
        return 100
    if high >= 3:
        return 90
    if high >= 2:
        return 80
    if high >= 1:
        return 65
    if med >= 2:
        return 55
    if med >= 1:
        return 45
    return 25


def _score_unit_price(p: Project) -> int:
    """初心者基準の単価評価"""
    if p.budget_type == "hourly":
        hourly = p.budget_max if p.budget_max > 0 else p.budget_min
        if hourly >= 3000:
            return 100
        if hourly >= 2000:
            return 80
        if hourly >= 1500:
            return 60
        if hourly >= 1000:
            return 40
        return 20

    budget = p.budget_max if p.budget_max > 0 else p.budget_min
    if budget <= 0:
        return 20
    if budget < 10000:
        return 20
    if budget < 30000:
        return 45
    if budget < 80000:
        return 65
    if budget < 200000:
        return 80
    return 100


def _score_continuity(p: Project) -> int:
    """継続案件かどうかを評価"""
    text = f"{p.title} {p.description}".lower()
    if p.budget_type == "hourly":
        return 95  # 時給案件はほぼ継続
    if any(kw in text for kw in CONTINUITY_KEYWORDS):
        return 90
    return 35


def _score_deadline_margin(p: Project) -> int:
    """納期余裕を評価（タイト過ぎても低評価）"""
    if not p.deadline:
        return 55
    try:
        deadline = datetime.fromisoformat(p.deadline)
        days = (deadline - datetime.now()).days
        if days < 0:
            return 0
        if days <= 2:
            return 15   # タイト過ぎて危険
        if days <= 5:
            return 50
        if days <= 14:
            return 90
        if days <= 30:
            return 80
        return 60
    except ValueError:
        return 55


def _score_client_rating(p: Project) -> int:
    """クライアント評価"""
    if p.client_reviews == 0:
        return 45  # 新規クライアントは中程度
    if p.client_rating >= 4.8:
        return 100
    if p.client_rating >= 4.5:
        return 85
    if p.client_rating >= 4.0:
        return 65
    if p.client_rating >= 3.5:
        return 45
    return 20


# ── 表示用の推定値 ─────────────────────────────────────────

def _estimate_win_prob(p: Project, ai_raw: int) -> int:
    """受注確率を%で推定"""
    n = p.proposals_count
    if n == 0:
        base = 65
    elif n <= 3:
        base = 50
    elif n <= 8:
        base = 35
    elif n <= 15:
        base = 22
    elif n <= 25:
        base = 12
    else:
        base = 6

    if ai_raw >= 80:
        base = min(85, base + 15)
    elif ai_raw < 30:
        base = max(3, base - 15)

    return base


def _estimate_hours(p: Project) -> str:
    """予算から作業時間を推定"""
    if p.budget_type == "hourly":
        return "継続的"
    budget = p.budget_max if p.budget_max > 0 else p.budget_min
    if budget <= 0:
        return "不明"
    if budget < 20000:
        return "〜3時間"
    if budget < 50000:
        return "3〜10時間"
    if budget < 120000:
        return "10〜30時間"
    if budget < 300000:
        return "30〜80時間"
    return "80時間以上"


def _estimate_difficulty(p: Project, ai_raw: int) -> str:
    """納品難易度を推定"""
    text = f"{p.title} {p.description} {p.skills}".lower()
    has_penalty = any(kw in text for kw in PENALTY_KEYWORDS)
    if has_penalty:
        return "要注意"
    if ai_raw >= 80:
        return "易しい"
    if ai_raw >= 60:
        return "普通"
    if ai_raw >= 35:
        return "難しい"
    return "要注意"
