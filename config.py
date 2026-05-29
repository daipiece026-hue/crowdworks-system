import os
from pathlib import Path
from dotenv import load_dotenv

load_dotenv()

BASE_DIR = Path(__file__).parent
DATA_DIR = BASE_DIR / "data"
DB_PATH = DATA_DIR / "crowdworks.db"

DATA_DIR.mkdir(exist_ok=True)

ANTHROPIC_API_KEY = os.getenv("ANTHROPIC_API_KEY", "")
FIRECRAWL_API_KEY = os.getenv("FIRECRAWL_API_KEY", "")

# 新スコアリング配点（合計100点）
SCORING_WEIGHTS = {
    "win_probability": 35,   # 受注可能性
    "ai_usability": 25,      # AI活用可能性
    "unit_price": 15,        # 単価
    "continuity": 10,        # 継続性
    "deadline_margin": 10,   # 納期余裕
    "client_rating": 5,      # クライアント評価
}

# 優先度閾値（初心者×AI活用基準）
PRIORITY_THRESHOLDS = {
    "S": 72,   # AIを使えば十分納品可能
    "A": 58,   # 多少調査が必要だが納品可能
    "B": 44,   # 受注可能だがリスクあり
    "C": 30,   # 現状は見送り推奨
}

# 自分が使えるツール・スキル（AI活用前提）
MY_SKILLS = [
    "Python", "スクレイピング", "scraping", "CSV処理", "Excel", "自動化",
    "Streamlit", "ChatGPT", "GPT", "AI活用", "データ処理", "データ整理",
    "データ入力", "リサーチ", "コンテンツ作成", "記事作成", "ライティング",
    "SNS運用", "動画編集", "リスト作成", "コピーライティング",
    "requests", "BeautifulSoup", "pandas", "OpenAI", "LangChain",
    "WordPress", "HTML", "CSS",
]

MY_HOURLY_RATE = 2500   # 希望時給（円）
MY_MIN_BUDGET = 5000    # 受けたい最低予算（円）

# ── 自動巡回設定 ──────────────────────────────────────────
# AIを活用して対応できる案件を狙うキーワード
CRAWL_KEYWORDS = [
    "python 自動化",
    "スクレイピング",
    "ChatGPT",
    "データ収集",
    "記事作成",
    "CSV 処理",
    "Excel 自動化",
    "Streamlit",
    "データ入力",
    "SNS 運用",
    "AI活用",
    "コンテンツ作成",
]

CRAWL_MAX_JOBS_PER_KEYWORD = 10   # 1キーワードあたりの最大取得件数
CRAWL_MIN_SCORE_TO_SAVE = 40      # この点数未満はDB保存しない
