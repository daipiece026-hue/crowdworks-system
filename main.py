import streamlit as st
import pandas as pd
import plotly.express as px
from datetime import datetime

import sys
sys.path.insert(0, ".")

from app import database as db
from app.scorer import score_all

st.set_page_config(
    page_title="CrowdWorks 案件管理",
    page_icon="💼",
    layout="wide",
    initial_sidebar_state="expanded",
)

db.init_db()

PRIORITY_COLORS = {"S": "#FF4B4B", "A": "#FF8C00", "B": "#2196F3", "C": "#9E9E9E", "D": "#E0E0E0"}
DIFFICULTY_ICONS = {"易しい": "🟢", "普通": "🔵", "難しい": "🟡", "要注意": "🔴", "": "⚪"}
STATUS_LABELS = {"new": "未応募", "applied": "応募済", "won": "受注", "rejected": "落選", "skipped": "スキップ"}


def main():
    st.title("💼 CrowdWorks 案件管理")
    st.caption("AI活用で受注〜納品まで支援するシステム")

    with st.sidebar:
        st.header("メニュー")
        page = st.radio("ページ選択", [
            "📊 ダッシュボード",
            "🕷️ 自動巡回",
            "🔍 URL分析",
            "📋 案件一覧",
            "✏️ 応募文作成",
            "📦 納品支援",
            "🔔 LINE通知",
            "⚙️ 設定・CSV",
        ], label_visibility="collapsed")
        st.divider()
        stats = db.get_stats()
        st.metric("登録案件", stats["total"])
        st.metric("未応募", stats["new"])
        st.metric("受注", stats["won"])

    pages = {
        "📊 ダッシュボード": show_dashboard,
        "🕷️ 自動巡回": show_crawler,
        "🔍 URL分析": show_url_analysis,
        "📋 案件一覧": show_projects,
        "✏️ 応募文作成": show_drafts,
        "📦 納品支援": show_delivery,
        "🔔 LINE通知": show_line_settings,
        "⚙️ 設定・CSV": show_settings,
    }
    pages[page]()


# ── ダッシュボード ─────────────────────────────────────────

def show_dashboard():
    stats = db.get_stats()
    projects = db.get_all_projects()

    c1, c2, c3, c4, c5 = st.columns(5)
    c1.metric("総案件数", stats["total"])
    c2.metric("未応募", stats["new"])
    c3.metric("応募済", stats["applied"])
    c4.metric("受注", stats["won"])
    c5.metric("平均スコア", f"{stats['avg_score']:.1f}")

    if not projects:
        st.info("案件がまだありません。「🕷️ 自動巡回」で案件を自動収集してください。")
        if st.button("🕷️ 自動巡回を開始する", type="primary"):
            st.session_state["goto"] = "🕷️ 自動巡回"
            st.rerun()
        return

    st.divider()
    col_l, col_r = st.columns(2)

    with col_l:
        st.subheader("優先度分布")
        counts = {}
        for p in projects:
            k = p.priority or "未評価"
            counts[k] = counts.get(k, 0) + 1
        fig = px.pie(values=list(counts.values()), names=list(counts.keys()),
                     color=list(counts.keys()), color_discrete_map=PRIORITY_COLORS)
        st.plotly_chart(fig, use_container_width=True)

    with col_r:
        st.subheader("AI活用スコア分布")
        ai_scores = [p.ai_score for p in projects if p.ai_score > 0]
        if ai_scores:
            fig2 = px.histogram(x=ai_scores, nbins=10,
                                labels={"x": "AI活用スコア", "y": "案件数"},
                                color_discrete_sequence=["#4CAF50"])
            fig2.update_layout(showlegend=False)
            st.plotly_chart(fig2, use_container_width=True)

    st.subheader("優先度S・A 案件（今すぐ応募推奨）")
    top = [p for p in projects if p.priority in ("S", "A") and p.status == "new"]
    if top:
        for p in top[:5]:
            icon = DIFFICULTY_ICONS.get(p.difficulty, "⚪")
            with st.container(border=True):
                c1, c2, c3, c4 = st.columns([4, 1, 1, 1])
                c1.markdown(f"**{p.title}**")
                c2.markdown(f"優先度: **{p.priority}**")
                c3.markdown(f"スコア: **{p.score}**")
                c4.markdown(f"{icon} {p.difficulty}")
    else:
        st.info("優先度S/Aの未応募案件はありません。「🕷️ 自動巡回」で案件を収集してください。")


# ── 自動巡回 ──────────────────────────────────────────────

def show_crawler():
    st.subheader("🕷️ 自動巡回")
    st.caption("CrowdWorksを自動巡回して、AIで納品できる案件を自動収集します")
    st.info("公開ページのみ取得 / 自動応募なし / 最終判断は人間が行います", icon="ℹ️")

    # APIキーの状態を事前に表示
    from app.url_scraper import _get_firecrawl_key
    has_firecrawl = bool(_get_firecrawl_key())
    if not has_firecrawl:
        st.warning(
            "**FIRECRAWL_API_KEY が未設定です。**\n\n"
            "Streamlit Cloud の場合: App Settings → Secrets に以下を追加してください:\n"
            "```\nFIRECRAWL_API_KEY = \"fc-xxxxxxxx\"\n```\n\n"
            "未設定でも requests + BeautifulSoup で簡易取得を試みます。",
            icon="⚠️",
        )
    else:
        st.success("Firecrawl API: 接続設定済み ✅")

    from config import CRAWL_KEYWORDS, CRAWL_MAX_JOBS_PER_KEYWORD, CRAWL_MIN_SCORE_TO_SAVE

    selected = st.multiselect(
        "巡回するキーワード（複数選択可）",
        CRAWL_KEYWORDS,
        default=CRAWL_KEYWORDS[:4],
    )
    custom_kw = st.text_input("カスタムキーワードを追加", placeholder="例：動画編集 自動化")
    if custom_kw:
        selected = selected + [custom_kw]

    col1, col2 = st.columns(2)
    max_per_kw = col1.slider("1キーワードあたり最大取得数", 3, 20, CRAWL_MAX_JOBS_PER_KEYWORD)
    min_score = col2.slider("保存する最低スコア", 0, 70, CRAWL_MIN_SCORE_TO_SAVE)

    if not selected:
        st.warning("キーワードを1つ以上選択してください")
        return

    est_time = len(selected) * max_per_kw * 2 + len(selected) * 3
    st.caption(f"推定所要時間: 約 {est_time // 60}分{est_time % 60}秒")

    if st.button("🚀 巡回開始", type="primary", use_container_width=True):

        # ── ボタン押下直後に必ず表示 ──
        st.info("⏳ 巡回を開始しました。しばらくお待ちください...")

        current_status = st.empty()   # 現在の処理状況（1行）
        log_placeholder = st.empty()  # 取得ログ（随時更新）
        messages: list[str] = []
        added = 0

        try:
            from app.crawler import crawl

            for event in crawl(selected, max_per_kw, min_score):
                t = event["type"]
                msg = event["message"]

                if t == "info":
                    current_status.info(f"🔍 {msg}")
                elif t == "success":
                    current_status.success(f"✅ 追加: {msg}")
                    messages.append(f"✅ {msg}")
                    added += 1
                elif t == "warning":
                    messages.append(f"⚠️ {msg}")
                    current_status.warning(f"⚠️ {msg}")
                elif t == "error":
                    messages.append(f"❌ {msg}")
                    current_status.error(f"❌ {msg}")
                elif t == "done":
                    current_status.empty()
                    break

                # ログを随時更新（最新20件）
                if messages:
                    log_placeholder.markdown(
                        "**取得ログ:**\n" + "\n".join(f"- {m}" for m in messages[-20:])
                    )

            # ── 完了メッセージ ──
            if added > 0:
                st.success(f"🎉 完了！ {added} 件の新着案件をDBに追加しました。「📋 案件一覧」で確認してください。")
            else:
                st.info("新規案件は見つかりませんでした（既に登録済みか、スコア不足の可能性があります）")

        except ImportError as e:
            st.error(
                f"**ライブラリ読み込みエラー:** {e}\n\n"
                "requirements.txt に必要なパッケージが含まれているか確認してください。"
            )
        except Exception as e:
            import traceback
            st.error(
                f"**巡回中にエラーが発生しました:**\n\n```\n{traceback.format_exc()}\n```"
            )


# ── URL分析 ──────────────────────────────────────────────

def show_url_analysis():
    st.subheader("🔍 URL分析")
    st.caption("特定の案件URLを貼るだけで分析・応募文生成できます")
    st.info("公開ページのみ対応。自動応募なし。最終判断は人間が行います", icon="ℹ️")

    url = st.text_input("案件URLを貼り付け", placeholder="https://crowdworks.jp/public/jobs/XXXXXX")

    if url and "crowdworks.jp/public/" not in url:
        st.error("CrowdWorks の公開案件URL（https://crowdworks.jp/public/jobs/...）のみ対応しています")
        return

    from app.url_scraper import _get_firecrawl_key
    if not _get_firecrawl_key():
        st.warning("Firecrawl APIキー未設定のため、簡易スクレイパーで取得します", icon="⚠️")

    if url and st.button("分析する", type="primary"):
        with st.spinner("ページ取得・分析中（数秒かかります）..."):
            try:
                from app.url_scraper import scrape_url
                from app.extractor import extract_project
                from app.scorer import score_project

                content = scrape_url(url)
                if not content or len(content) < 200:
                    st.error("ページ内容を取得できませんでした。URLを確認してください。")
                    return

                p = extract_project(url, content)
                score_project(p)
                st.session_state["analyzed_project"] = p

            except ValueError as e:
                st.error(str(e))
            except Exception as e:
                st.error(f"エラー: {e}")

    if "analyzed_project" in st.session_state:
        _show_analysis_result(st.session_state["analyzed_project"])


def _show_analysis_result(p):
    icon = DIFFICULTY_ICONS.get(p.difficulty, "⚪")
    st.divider()

    c1, c2, c3, c4, c5 = st.columns(5)
    c1.metric("優先度", p.priority)
    c2.metric("総合スコア", f"{p.score}点")
    c3.metric("AI活用", f"{p.ai_score}点")
    c4.metric("難易度", f"{icon} {p.difficulty}")
    c5.metric("受注確率", f"{p.win_probability}%")

    with st.container(border=True):
        st.markdown(f"### {p.title}")
        ca, cb = st.columns(2)
        ca.markdown(f"**予算:** {p.budget_display}")
        cb.markdown(f"**作業時間目安:** {p.estimated_hours}")
        if p.skills:
            st.markdown(f"**スキル:** {p.skills}")
        if p.description:
            st.markdown(p.description[:400])
        if p.url:
            st.markdown(f"[案件ページを開く ↗]({p.url})")

    _show_priority_message(p)

    from app.scorer import get_score_breakdown
    with st.expander("スコア内訳"):
        for label, val in get_score_breakdown(p).items():
            st.progress(val / 100, text=f"{label}: {val}点")

    # AI判定パネル
    _show_ai_analysis(p, key_prefix="url")

    st.divider()
    cs, cd = st.columns(2)
    if cs.button("案件をDBに保存", type="primary", use_container_width=True):
        db.upsert_project(p)
        st.success("保存しました。「📋 案件一覧」から確認できます。")
    if cd.button("応募文を生成する", use_container_width=True):
        with st.spinner("応募文生成中..."):
            from app.draft_generator import generate_draft
            st.session_state["url_draft"] = generate_draft(p)

    if "url_draft" in st.session_state:
        text = st.text_area("応募文（編集可能）", st.session_state["url_draft"], height=300)
        st.download_button("テキストとしてDL", text, file_name="draft.txt")


def _show_priority_message(p):
    msgs = {
        "S": ("success", "✅ **応募推奨（S）** — AIを使えば十分納品できる案件です。早めに応募しましょう。"),
        "A": ("info",    "👍 **応募を検討（A）** — 多少の調査が必要ですが、対応可能な案件です。"),
        "B": ("warning", "⚠️ **慎重に検討（B）** — 受注できますが難易度・リスクを確認してください。"),
    }
    if p.priority in msgs:
        fn, msg = msgs[p.priority]
        getattr(st, fn)(msg)
    else:
        st.error(f"🚫 **見送り推奨（{p.priority}）** — 現時点では難易度が高い可能性があります。")


# ── 案件一覧 ──────────────────────────────────────────────

def show_projects():
    st.subheader("📋 案件一覧")

    c1, c2, c3 = st.columns(3)
    status_filter = c1.selectbox("ステータス", ["全て"] + list(STATUS_LABELS.values()))
    priority_filter = c2.multiselect("優先度", ["S", "A", "B", "C", "D"], default=["S", "A"])
    search = c3.text_input("キーワード検索")

    projects = db.get_all_projects()

    if status_filter != "全て":
        sk = next((k for k, v in STATUS_LABELS.items() if v == status_filter), None)
        projects = [p for p in projects if p.status == sk]
    if priority_filter:
        projects = [p for p in projects if p.priority in priority_filter]
    if search:
        q = search.lower()
        projects = [p for p in projects if q in p.title.lower() or q in p.description.lower()]

    st.caption(f"{len(projects)} 件表示中")

    if not projects:
        st.info("条件に合う案件がありません。「🕷️ 自動巡回」で案件を収集してください。")
        return

    for p in projects:
        icon = DIFFICULTY_ICONS.get(p.difficulty, "⚪")
        label = f"{icon} [{p.priority or '-'}] {p.title}  |  スコア:{p.score}  |  {p.budget_display}"
        with st.expander(label):
            m1, m2, m3, m4, m5 = st.columns(5)
            m1.metric("総合スコア", f"{p.score}点")
            m2.metric("AI活用", f"{p.ai_score}点")
            m3.metric("作業時間", p.estimated_hours or "不明")
            m4.metric("難易度", f"{icon} {p.difficulty or '不明'}")
            m5.metric("受注確率", f"{p.win_probability}%")

            st.divider()
            ca, cb = st.columns([3, 1])
            with ca:
                st.markdown(p.description[:400] + ("..." if len(p.description) > 400 else ""))
                st.caption(f"スキル: {p.skills} | 応募数: {p.proposals_count}件 | クライアント評価: {p.client_rating}")
                if p.url:
                    st.markdown(f"[案件ページを開く ↗]({p.url})")
            with cb:
                new_status = st.selectbox(
                    "ステータス", list(STATUS_LABELS.keys()),
                    index=list(STATUS_LABELS.keys()).index(p.status) if p.status in STATUS_LABELS else 0,
                    format_func=lambda x: STATUS_LABELS[x],
                    key=f"status_{p.id}",
                )
                if new_status != p.status:
                    db.update_project_status(p.id, new_status)
                    st.rerun()
                notes = st.text_area("メモ", value=p.notes, key=f"notes_{p.id}", height=80)
                if st.button("メモ保存", key=f"save_{p.id}"):
                    db.update_project_notes(p.id, notes)
                    st.success("保存")
                if st.button("削除", key=f"del_{p.id}", type="secondary"):
                    db.delete_project(p.id)
                    st.rerun()

            # AI判定パネル（案件一覧用）
            _show_ai_analysis(p, key_prefix=f"list_{p.id}")


# ── 応募文作成 ─────────────────────────────────────────────

def show_drafts():
    from app.draft_generator import generate_draft, save_and_get_draft

    st.subheader("✏️ 応募文作成")

    projects = db.get_all_projects(status="new")
    if not projects:
        st.info("未応募の案件がありません。「🕷️ 自動巡回」で案件を収集してください。")
        return

    options = {f"[{p.priority}・AI:{p.ai_score}] {p.title}": p for p in projects}
    sel = st.selectbox("案件を選択（優先度・AIスコア順）", list(options.keys()))
    p = options[sel]

    icon = DIFFICULTY_ICONS.get(p.difficulty, "⚪")
    c1, c2, c3 = st.columns(3)
    c1.metric("AI活用可能性", f"{p.ai_score}点")
    c2.metric("難易度", f"{icon} {p.difficulty}")
    c3.metric("推定受注確率", f"{p.win_probability}%")

    with st.expander("案件詳細"):
        st.write(f"**予算:** {p.budget_display} | **作業時間:** {p.estimated_hours}")
        st.write(f"**スキル:** {p.skills}")
        st.write(p.description)

    custom = st.text_area("自己PR（空欄でデフォルト使用）", height=100,
                          placeholder="例：AIツールを使って効率的に作業します。Python・スクレイピング経験あり...")

    from app.draft_generator import _get_api_key
    if not _get_api_key():
        st.warning("APIキー未設定のためテンプレート生成を使用します", icon="⚠️")

    if st.button("応募文を生成", type="primary"):
        with st.spinner("Claude AIで生成中..."):
            content = generate_draft(p, custom)
            draft = save_and_get_draft(p.id, content)
            st.session_state[f"draft_{p.id}"] = content
            st.success(f"バージョン {draft.version} を生成しました")

    dk = f"draft_{p.id}"
    if dk in st.session_state:
        text = st.text_area("応募文（編集可能）", st.session_state[dk], height=320)
        ca, cb = st.columns(2)
        ca.download_button("テキストとしてDL", text, file_name=f"draft_{p.id}.txt")
        if cb.button("コードブロックで表示（コピー用）"):
            st.code(text)

    existing = db.get_drafts(p.id)
    if existing:
        st.divider()
        st.subheader("過去の応募文")
        for d in existing:
            with st.expander(f"バージョン {d.version}（{d.created_at[:16]}）"):
                st.text(d.content)


# ── 納品支援 ──────────────────────────────────────────────

def show_delivery():
    from app.delivery import generate_delivery_plan, generate_claude_code_prompts

    st.subheader("📦 納品支援")
    st.caption("受注した案件の実装・納品をAIがサポートします")

    tab1, tab2 = st.tabs(["📋 納品計画・Claude Codeプロンプト", "📬 報告・納品メッセージ"])

    with tab1:
        won_projects = db.get_all_projects(status="won")
        all_projects = db.get_all_projects()

        st.markdown("**対象案件を選択**")
        use_won = won_projects and st.checkbox("受注済み案件のみ表示", value=bool(won_projects))
        pool = won_projects if use_won else all_projects

        if not pool:
            st.info("案件が登録されていません。「🕷️ 自動巡回」で案件を収集してください。")
            return

        options = {f"[{p.priority}] {p.title}": p for p in pool}
        sel = st.selectbox("案件を選択", list(options.keys()))
        p = options[sel]

        with st.expander("案件詳細"):
            st.write(f"**予算:** {p.budget_display} | **スキル:** {p.skills}")
            st.write(p.description[:300])

        col_plan, col_code = st.columns(2)

        if col_plan.button("📋 納品計画を生成", type="primary", use_container_width=True):
            with st.spinner("Claude AIで納品計画を生成中..."):
                plan = generate_delivery_plan(p)
                st.session_state[f"plan_{p.id}"] = plan

        if col_code.button("🤖 Claude Codeプロンプトを生成", use_container_width=True):
            with st.spinner("Claude Code用プロンプトを生成中..."):
                prompts = generate_claude_code_prompts(p)
                st.session_state[f"prompts_{p.id}"] = prompts

        if f"plan_{p.id}" in st.session_state:
            st.divider()
            st.markdown(st.session_state[f"plan_{p.id}"])
            st.download_button("計画をDL", st.session_state[f"plan_{p.id}"], file_name="delivery_plan.md")

        if f"prompts_{p.id}" in st.session_state:
            st.divider()
            st.markdown(st.session_state[f"prompts_{p.id}"])

    with tab2:
        st.markdown("**報告・納品メッセージテンプレート**")

        all_projects = db.get_all_projects()
        if not all_projects:
            st.info("案件が登録されていません。")
            return

        options2 = {f"[{p.priority}] {p.title}": p for p in all_projects}
        sel2 = st.selectbox("案件を選択", list(options2.keys()), key="delivery_msg_sel")
        p2 = options2[sel2]

        msg_type = st.radio("メッセージの種類", ["中間報告", "完了・納品", "修正対応"], horizontal=True)

        templates = {
            "中間報告": f"""お世話になっております。
「{p2.title}」の進捗をご報告いたします。
現在、主要機能の実装が完了し、動作確認を進めております。
予定通り納品できる見込みです。
ご不明点がございましたらお気軽にご連絡ください。
引き続きよろしくお願いいたします。""",
            "完了・納品": f"""お世話になっております。
「{p2.title}」の成果物が完成しましたのでお送りします。
ご要件の通りに実装いたしました。
ご不明点やご要望がございましたら、遠慮なくお申し付けください。
どうぞよろしくお願いいたします。""",
            "修正対応": f"""お世話になっております。
ご指摘いただいた点について修正いたしました。
修正内容: （ここに修正内容を記載）
再度ご確認をお願いいたします。
引き続きよろしくお願いいたします。""",
        }

        text = st.text_area("メッセージ（編集可能）", templates[msg_type], height=200)
        st.download_button("メッセージをDL", text, file_name=f"{msg_type}.txt")


# ── LINE通知設定 ──────────────────────────────────────────

def show_line_settings():
    from app.line_notifier import is_configured, test_connection, load_notified_urls, save_notified_urls

    st.subheader("🔔 LINE通知設定")
    st.caption("新着Sランク案件をLINEに通知します（LINE Messaging API 使用）")

    configured = is_configured()
    notified_count = len(load_notified_urls())

    c1, c2, c3 = st.columns(3)
    c1.metric("API設定", "設定済み ✅" if configured else "未設定 ❌")
    c2.metric("自動通知", "未接続（承認待ち）")
    c3.metric("通知済みURL数", f"{notified_count}件")

    st.divider()

    tab1, tab2 = st.tabs(["設定方法", "通知ルール・テスト"])

    with tab1:
        st.markdown("**Streamlit Secrets に以下の2つを設定してください**")
        st.info("Streamlit Cloud: App Settings → Secrets に追加", icon="ℹ️")
        st.code(
            'LINE_CHANNEL_ACCESS_TOKEN = "your_channel_access_token"\n'
            'LINE_USER_ID = "Uxxxxxxxxxxxxxxxxxx"',
            language="toml",
        )
        st.markdown("**取得方法**")
        st.markdown(
            "1. [LINE Developers Console](https://developers.line.biz/) でチャンネルを作成\n"
            "2. `Messaging API` チャンネルを選択\n"
            "3. `Channel access token` を発行 → `LINE_CHANNEL_ACCESS_TOKEN`\n"
            "4. LINEアプリの「設定 → プロフィール」でユーザーID確認 → `LINE_USER_ID`\n"
            "   （または Webhook で受信した `source.userId` を使用）"
        )
        if not configured:
            st.warning(
                "LINE_CHANNEL_ACCESS_TOKEN と LINE_USER_ID が未設定です。"
                "Streamlit Secrets に追加してください。",
                icon="⚠️",
            )
        else:
            st.success("APIキーが設定されています。テスト送信で動作確認してください。")

    with tab2:
        st.markdown("**通知ルール**")
        st.markdown(
            "- 対象: **Sランク案件のみ**\n"
            "- 上限: **1回の巡回で最大5件**\n"
            "- 二重通知防止: **同じURLは1回のみ通知**\n"
            "- 自動送信: **現在未接続（承認後に有効化）**"
        )

        st.divider()
        st.markdown("**通知内容プレビュー**")
        st.code(
            "【新着Sランク案件】\n"
            "Python自動化ツール開発\n\n"
            "スコア: 85点\n"
            "予算: 50,000〜80,000円\n"
            "競合: 2件\n"
            "https://crowdworks.jp/public/jobs/XXXXX",
            language=None,
        )

        st.divider()
        st.markdown("**接続テスト**")
        if not configured:
            st.warning("テスト送信にはStreamlit SecretsへのAPIキー設定が必要です", icon="⚠️")
        if st.button("テスト送信", type="primary", disabled=not configured):
            with st.spinner("LINEに送信中..."):
                ok, msg = test_connection()
            if ok:
                st.success(f"✅ {msg} — LINEにテストメッセージを送信しました")
            else:
                st.error(f"❌ {msg}")

        st.divider()
        st.markdown("**通知済みURLリスト**")
        if notified_count > 0:
            st.caption(f"{notified_count}件の案件に通知済み（同じURLへの二重通知を防止）")
            if st.button("通知済みリストをクリア", type="secondary"):
                save_notified_urls(set())
                st.success("クリアしました")
                st.rerun()
        else:
            st.caption("まだ通知した案件はありません")


# ── AI判定パネル ──────────────────────────────────────────

def _show_ai_analysis(p, key_prefix: str = ""):
    """案件のAI判定を表示するコンポーネント"""
    session_key = f"ai_analysis_{key_prefix}_{p.title[:20]}"

    with st.expander("🤖 AI判定（受注率・収益・納品可能性）"):
        if session_key not in st.session_state:
            if st.button("AI判定を実行", key=f"btn_{key_prefix}", type="secondary"):
                with st.spinner("Claude AIで分析中..."):
                    from app.ai_analyzer import analyze_project
                    st.session_state[session_key] = analyze_project(p)
            else:
                st.caption("ボタンを押すとClaude AIが案件を分析します（APIキー不要時はルールベース）")
                return

        if session_key not in st.session_state:
            return

        r = st.session_state[session_key]
        is_fallback = r.get("_source") == "fallback"

        # 4指標を横並びで表示
        deliverable = r.get("claude_code_deliverable", "no")
        deliverable_label = {"yes": "✅ 可能", "partial": "⚠️ 一部手作業", "no": "❌ 困難"}.get(deliverable, "不明")

        profit = r.get("expected_profit", 0)
        profit_str = f"¥{profit:,}" if profit > 0 else "不明"

        wh_min = r.get("work_hours_min", 0)
        wh_max = r.get("work_hours_max", 0)
        hours_str = f"{wh_min}〜{wh_max}時間" if wh_min or wh_max else "不明"

        m1, m2, m3, m4 = st.columns(4)
        m1.metric("予想受注率", f"{r.get('win_rate', 0)}%")
        m2.metric("予想利益", profit_str)
        m3.metric("予想作業時間", hours_str)
        m4.metric("Claude Code納品", deliverable_label)

        # 詳細
        if r.get("claude_code_reason"):
            st.caption(f"📌 {r['claude_code_reason']}")
        if r.get("advice"):
            st.info(f"💡 {r['advice']}")
        if is_fallback:
            st.caption("※ APIキー未設定のためルールベース分析")


# ── 設定・CSV ─────────────────────────────────────────────

def show_settings():
    st.subheader("⚙️ 設定・CSV")

    tab1, tab2, tab3 = st.tabs(["スコアリング設定", "CSVインポート", "データ管理"])

    with tab1:
        from config import SCORING_WEIGHTS, PRIORITY_THRESHOLDS, CRAWL_KEYWORDS
        from app.scorer import PENALTY_KEYWORDS, AI_HIGH_KEYWORDS

        c1, c2 = st.columns(2)
        with c1:
            st.markdown("**配点（合計100点）**")
            weight_data = [
                {"指標": "受注可能性", "配点": SCORING_WEIGHTS["win_probability"], "内容": "競合数・減点キーワード"},
                {"指標": "AI活用可能性", "配点": SCORING_WEIGHTS["ai_usability"], "内容": "AIで納品できるか"},
                {"指標": "単価", "配点": SCORING_WEIGHTS["unit_price"], "内容": "予算額の評価"},
                {"指標": "継続性", "配点": SCORING_WEIGHTS["continuity"], "内容": "長期・継続案件か"},
                {"指標": "納期余裕", "配点": SCORING_WEIGHTS["deadline_margin"], "内容": "余裕ある納期か"},
                {"指標": "クライアント評価", "配点": SCORING_WEIGHTS["client_rating"], "内容": "依頼主の信頼性"},
            ]
            st.dataframe(pd.DataFrame(weight_data), use_container_width=True, hide_index=True)

            st.markdown("**優先度基準**")
            for rank, thr in PRIORITY_THRESHOLDS.items():
                st.markdown(f"- **{rank}**: {thr}点以上")

        with c2:
            st.markdown("**減点対象キーワード**")
            st.caption("これらが案件に含まれるとAI活用スコアが大幅に下がります")
            st.write(", ".join(PENALTY_KEYWORDS))
            st.markdown("**巡回キーワード**")
            st.write(", ".join(CRAWL_KEYWORDS))

        st.divider()
        if st.button("全案件を再スコアリング", type="primary"):
            projects = db.get_all_projects()
            scored = score_all(projects)
            for p in scored:
                db.upsert_project(p)
            st.success(f"{len(scored)} 件を再スコアリングしました")
            st.rerun()

    with tab2:
        HEADERS = "タイトル,説明,最低予算,最高予算,予算タイプ,クライアント評価,レビュー数,応募数,カテゴリ,スキル,締め切り,URL"
        try:
            with open("data/sample_projects.csv", encoding="utf-8") as f:
                sample_csv = f.read()
        except FileNotFoundError:
            sample_csv = HEADERS + "\n"

        ca, cb = st.columns(2)
        ca.download_button("📋 空テンプレートをDL", HEADERS + "\n",
                           file_name="crowdworks_template.csv", mime="text/csv", use_container_width=True)
        cb.download_button("📦 サンプル20件をDL", sample_csv,
                           file_name="sample_projects.csv", mime="text/csv", use_container_width=True)

        st.markdown("**カラム名（1行目に必ず入れる）:**")
        st.code(HEADERS)

        st.divider()
        if st.button("サンプル20件を読み込む", type="primary"):
            from app.csv_importer import import_csv
            imported, skipped, errors = import_csv(sample_csv)
            st.success(f"{imported} 件インポート完了（スキップ: {skipped}件）")
            for e in errors:
                st.error(e)

        uploaded = st.file_uploader("CSVをアップロード", type=["csv"])
        if uploaded:
            from app.csv_importer import import_csv
            imported, skipped, errors = import_csv(uploaded.read())
            if imported > 0:
                st.success(f"{imported} 件インポートしました（スキップ: {skipped}件）")
            for e in errors:
                st.error(e)

    with tab3:
        st.markdown("**全データ削除**")
        st.warning("この操作は取り消せません")
        if st.button("全データを削除してリセット", type="secondary"):
            st.session_state["confirm_delete"] = True
        if st.session_state.get("confirm_delete"):
            if st.button("本当に削除する（取り消し不可）", type="secondary"):
                import sqlite3
                from config import DB_PATH
                conn = sqlite3.connect(DB_PATH)
                conn.execute("DELETE FROM projects")
                conn.execute("DELETE FROM drafts")
                conn.commit()
                conn.close()
                st.session_state["confirm_delete"] = False
                st.success("全データを削除しました")
                st.rerun()


if __name__ == "__main__":
    main()
