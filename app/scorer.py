from datetime import datetime
from app.models import Project
from config import SCORING_WEIGHTS, PRIORITY_THRESHOLDS

# 超加点キーワード（AI受託案件向け：+20相当の高スコア）
AI_SUPER_HIGH_KEYWORDS = [
    # AI・ツール
    "ai", "chatgpt", "claude", "gemini", "gpt", "openai",
    # Python・自動化
    "python", "スクレイピング", "scraping", "データ収集", "自動化", "automation",
    "業務効率化", "ツール開発", "システム開発",
    # Web・API
    "api連携", "api", "webアプリ", "streamlit",
    # その他AI関連
    "ai活用", "aiツール", "ai支援", "rpa", "bot", "ボット",
    "requests", "beautifulsoup", "selenium", "pandas", "langchain",
    "csv", "excel", "データ処理", "データ整理", "データ加工",
]

# 加点キーワード（関連案件：+10相当）
AI_HIGH_KEYWORDS = [
    # コンテンツ・ライティング
    "seo", "記事作成", "記事", "ライティング", "コピーライティング",
    "ブログ執筆", "ブログ記事", "ブログ", "文章作成", "コンテンツ",
    # SNS・動画
    "sns運用", "sns", "instagram運用", "instagram", "インスタ",
    "youtube台本", "youtube", "ユーチューブ", "動画編集", "ショート動画", "リール",
    "投稿", "自動投稿",
    # リサーチ・マーケティング
    "リサーチ", "調査", "マーケティング", "リスト作成",
    # Web制作
    "wordpress", "web制作", "ホームページ", "lp", "ランディングページ",
    "html", "css", "バナー",
    # その他
    "翻訳", "データ入力", "入力",
]

# 大幅減点キーワード（対応困難・場違い・AI不要）
PENALTY_KEYWORDS = [
    # 高難度技術（実務経験必須）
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

# 法人クライアント検出キーワード
CORPORATE_KEYWORDS = [
    "株式会社", "合同会社", "有限会社", "法人", "企業案件",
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
    final = round(min(100, max(0, total)))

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
        "AI・キーワード適合": ai_raw,
        "受注可能性": _score_win_probability(p, ai_raw),
        "単価": _score_unit_price(p),
        "継続性": _score_continuity(p),
        "納期余裕": _score_deadline_margin(p),
        "クライアント評価": _score_client_rating(p),
    }


# ── 各スコア計算 ──────────────────────────────────────────

def _score_ai_usability(p: Project) -> int:
    """AI受託向けキーワード適合スコア（超加点×20、加点×10）"""
    text = f"{p.title} {p.description} {p.skills}".lower()

    # 減点キーワードがあれば即低スコア
    has_penalty = any(kw in text for kw in PENALTY_KEYWORDS)
    if has_penalty:
        return 0

    super_high = sum(1 for kw in AI_SUPER_HIGH_KEYWORDS if kw in text)
    high = sum(1 for kw in AI_HIGH_KEYWORDS if kw in text)

    # 基本30点 + 超加点×20（上限70）+ 加点×10（上限20）
    score = 30 + min(super_high * 20, 70) + min(high * 10, 20)
    return min(100, score)


def _score_win_probability(p: Project, ai_raw: int) -> int:
    """競合数・法人・本人確認から受注可能性を算出"""
    text = f"{p.title} {p.description} {p.skills}".lower()

    has_penalty = any(kw in text for kw in PENALTY_KEYWORDS)
    if has_penalty:
        return 5

    n = p.proposals_count
    if n == 0:
        base = 90
    elif n <= 3:
        base = 80
    elif n <= 8:
        base = 65
    elif n <= 15:
        base = 45
    elif n <= 25:
        base = 25
    else:
        base = 10

    # AI活用度が高い案件は納品自信あり → 加点
    if ai_raw >= 80:
        base = min(100, base + 15)
    elif ai_raw >= 60:
        base = min(100, base + 5)

    # 法人案件は加点
    if any(kw in text for kw in CORPORATE_KEYWORDS):
        base = min(100, base + 10)

    # 本人確認済みクライアント（レビュー数5件以上を代用）
    if p.client_reviews >= 5:
        base = min(100, base + 5)

    return max(0, base)


def _score_unit_price(p: Project) -> int:
    """単価評価（予算3万円未満は減点）"""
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
        return 10
    if budget < 10000:
        return 10
    if budget < 30000:
        return 20   # 3万円未満は減点
    if budget < 80000:
        return 65
    if budget < 200000:
        return 80
    return 100


def _score_continuity(p: Project) -> int:
    """継続案件かどうかを評価"""
    text = f"{p.title} {p.description}".lower()
    if p.budget_type == "hourly":
        return 95   # 時給案件はほぼ継続
    if any(kw in text for kw in CONTINUITY_KEYWORDS):
        return 90
    return 50   # 単発案件の中間点


def _score_deadline_margin(p: Project) -> int:
    """納期余裕を評価"""
    if not p.deadline:
        return 55
    try:
        deadline = datetime.fromisoformat(p.deadline)
        days = (deadline - datetime.now()).days
        if days < 0:
            return 0
        if days <= 2:
            return 15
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
    """クライアント評価（レビューなしは中立）"""
    if p.client_reviews == 0:
        return 50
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
