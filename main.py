import streamlit as st
import pandas as pd
import plotly.express as px
from datetime import datetime

import sys
sys.path.insert(0, ".")

from app import database as db
from app.csv_importer import import_csv
from app.scorer import score_all

st.set_page_config(
    page_title="CrowdWorks 案件管理",
    page_icon="💼",
    layout="wide",
    initial_sidebar_state="expanded",
)

db.init_db()

PRIORITY_COLORS = {
    "S": "#FF4B4B",
    "A": "#FF8C00",
    "B": "#2196F3",
    "C": "#9E9E9E",
    "D": "#E0E0E0",
}

PRIORITY_DESC = {
    "S": "今すぐ応募",
    "A": "応募推奨",
    "B": "要検討",
    "C": "見送り推奨",
    "D": "スキップ",
}

DIFFICULTY_COLORS = {
    "易しい": "🟢",
    "普通": "🔵",
    "難しい": "🟡",
    "要注意": "🔴",
    "": "⚪",
}

STATUS_LABELS = {
    "new": "未応募",
    "applied": "応募済",
    "won": "受注",
    "rejected": "落選",
    "skipped": "スキップ",
}


def main():
    st.title("💼 CrowdWorks 案件管理システム")
    st.caption("AI活用で納品できる案件を優先的に探すツール")

    with st.sidebar:
        st.header("メニュー")
        page = st.radio(
            "ページ",
            ["ダッシュボード", "🔍 URL分析", "案件一覧", "応募文作成", "スコアリング設定", "CSVインポート"],
        )
        st.divider()
        stats = db.get_stats()
        st.metric("登録案件", stats["total"])
        st.metric("未応募", stats["new"])
        st.metric("受注", stats["won"])

    if page == "ダッシュボード":
        show_dashboard()
    elif page == "🔍 URL分析":
        show_url_analysis()
    elif page == "案件一覧":
        show_projects()
    elif page == "応募文作成":
        show_drafts()
    elif page == "スコアリング設定":
        show_scoring()
    elif page == "CSVインポート":
        show_import()


# ── URL分析 ──────────────────────────────────────────────

def show_url_analysis():
    st.subheader("🔍 案件URL分析")
    st.caption("CrowdWorks の公開案件URLを貼るだけで、スコアリングと応募文生成ができます")

    st.info(
        "**ルール:** 公開ページのみ対応 / 自動応募なし / 最終判断は必ず人間が行う",
        icon="ℹ️",
    )

    url = st.text_input(
        "案件URLを貼り付け",
        placeholder="https://crowdworks.jp/public/jobs/XXXXXX",
    )

    if url and "crowdworks.jp/public/" not in url:
        st.error("CrowdWorks の公開案件URL（https://crowdworks.jp/public/jobs/...）のみ対応しています")
        return

    from app.url_scraper import _get_firecrawl_key
    if not _get_firecrawl_key():
        st.warning(
            "Firecrawl APIキー未設定のため、簡易スクレイパーで取得します。"
            "精度を上げたい場合は .env に FIRECRAWL_API_KEY を設定してください。",
            icon="⚠️",
        )

    if url and st.button("分析する", type="primary", disabled=not url):
        with st.spinner("ページ取得中（2〜5秒）..."):
            try:
                from app.url_scraper import scrape_url
                from app.extractor import extract_project
                from app.scorer import score_project

                content = scrape_url(url)
                if not content:
                    st.error("ページ内容を取得できませんでした。URLを確認してください。")
                    return

                project = extract_project(url, content)
                score_project(project)
                st.session_state["analyzed_project"] = project

            except ValueError as e:
                st.error(str(e))
            except Exception as e:
                st.error(f"取得エラー: {e}")

    if "analyzed_project" in st.session_state:
        _show_analysis_result(st.session_state["analyzed_project"])


def _show_analysis_result(p):
    diff_icon = DIFFICULTY_COLORS.get(p.difficulty, "⚪")

    st.divider()

    # スコアサマリー
    c1, c2, c3, c4, c5 = st.columns(5)
    c1.metric("優先度", p.priority)
    c2.metric("総合スコア", f"{p.score}点")
    c3.metric("AI活用可能性", f"{p.ai_score}点")
    c4.metric("難易度", f"{diff_icon} {p.difficulty}")
    c5.metric("推定受注確率", f"{p.win_probability}%")

    # 案件カード
    with st.container(border=True):
        st.markdown(f"### {p.title}")
        col_a, col_b = st.columns(2)
        col_a.markdown(f"**予算:** {p.budget_display}")
        col_b.markdown(f"**推定作業時間:** {p.estimated_hours}")
        if p.skills:
            st.markdown(f"**スキル:** {p.skills}")
        if p.description:
            st.markdown(p.description)
        if p.url:
            st.markdown(f"[案件ページを開く ↗]({p.url})")

    # 応募判定コメント
    if p.priority == "S":
        st.success("✅ **応募推奨（S）** — AIを使えば十分納品できる案件です。早めに応募しましょう。")
    elif p.priority == "A":
        st.info("👍 **応募を検討（A）** — 多少の調査が必要ですが、対応可能な案件です。")
    elif p.priority == "B":
        st.warning("⚠️ **慎重に検討（B）** — 受注できる可能性はありますが、難易度・リスクを確認してください。")
    else:
        st.error(f"🚫 **見送り推奨（{p.priority}）** — 現時点では難易度が高い可能性があります。")

    # スコア内訳
    from app.scorer import get_score_breakdown
    with st.expander("スコア内訳を見る"):
        for label, val in get_score_breakdown(p).items():
            st.progress(val / 100, text=f"{label}: {val}点")

    st.divider()

    col_save, col_draft = st.columns(2)

    if col_save.button("案件をDBに保存", type="primary", use_container_width=True):
        from app import database as db
        db.upsert_project(p)
        st.success("保存しました。「案件一覧」から確認できます。")

    if col_draft.button("応募文を生成する", use_container_width=True):
        with st.spinner("Claude AI で応募文を生成中..."):
            from app.draft_generator import generate_draft
            draft = generate_draft(p)
            st.session_state["url_draft"] = draft

    if "url_draft" in st.session_state:
        text = st.text_area("応募文（編集可能）", st.session_state["url_draft"], height=320)
        st.download_button("テキストとしてDL", text, file_name="draft.txt")


# ── ダッシュボード ────────────────────────────────────────

def show_dashboard():
    stats = db.get_stats()
    projects = db.get_all_projects()

    col1, col2, col3, col4, col5 = st.columns(5)
    col1.metric("総案件数", stats["total"])
    col2.metric("未応募", stats["new"])
    col3.metric("応募済", stats["applied"])
    col4.metric("受注", stats["won"])
    col5.metric("平均スコア", f"{stats['avg_score']:.1f}")

    if not projects:
        st.info("案件がまだありません。「CSVインポート」からサンプルデータを読み込んでください。")
        return

    st.divider()
    col_l, col_r = st.columns(2)

    with col_l:
        st.subheader("優先度分布")
        counts = {}
        for p in projects:
            k = p.priority or "未評価"
            counts[k] = counts.get(k, 0) + 1
        fig = px.pie(
            values=list(counts.values()),
            names=list(counts.keys()),
            color=list(counts.keys()),
            color_discrete_map=PRIORITY_COLORS,
        )
        st.plotly_chart(fig, use_container_width=True)

    with col_r:
        st.subheader("AI活用可能性スコア分布")
        ai_scores = [p.ai_score for p in projects if p.ai_score > 0]
        if ai_scores:
            fig2 = px.histogram(
                x=ai_scores,
                nbins=10,
                labels={"x": "AI活用スコア", "y": "案件数"},
                color_discrete_sequence=["#4CAF50"],
            )
            fig2.update_layout(showlegend=False)
            st.plotly_chart(fig2, use_container_width=True)

    st.subheader("優先度 S・A 案件（今すぐ応募を検討）")
    top = [p for p in projects if p.priority in ("S", "A") and p.status == "new"]
    if top:
        for p in top[:6]:
            _render_top_card(p)
    else:
        st.info("優先度S/Aの未応募案件はありません")


def _render_top_card(p):
    color = PRIORITY_COLORS.get(p.priority, "#999")
    diff_icon = DIFFICULTY_COLORS.get(p.difficulty, "⚪")
    with st.container(border=True):
        c1, c2, c3, c4, c5 = st.columns([4, 1, 1, 1, 1])
        c1.markdown(f"**{p.title}**")
        c2.markdown(f"優先度: **{p.priority}**")
        c3.markdown(f"スコア: **{p.score}**")
        c4.markdown(f"AI: **{p.ai_score}**")
        c5.markdown(f"{diff_icon} {p.difficulty}")


# ── 案件一覧 ─────────────────────────────────────────────

def show_projects():
    st.subheader("案件一覧")

    col1, col2, col3 = st.columns(3)
    status_filter = col1.selectbox("ステータス", ["全て"] + list(STATUS_LABELS.values()))
    priority_filter = col2.multiselect("優先度", ["S", "A", "B", "C", "D"])
    search = col3.text_input("キーワード検索")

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
        st.info("条件に合う案件がありません")
        return

    for p in projects:
        diff_icon = DIFFICULTY_COLORS.get(p.difficulty, "⚪")
        label = f"{diff_icon} [{p.priority or '-'}] {p.title}  |  スコア:{p.score}  |  {p.budget_display}"
        with st.expander(label):
            # スコアメトリクス行
            m1, m2, m3, m4, m5 = st.columns(5)
            m1.metric("総合スコア", f"{p.score}点")
            m2.metric("AI活用可能性", f"{p.ai_score}点")
            m3.metric("推定作業時間", p.estimated_hours or "不明")
            m4.metric("納品難易度", f"{diff_icon} {p.difficulty or '不明'}")
            m5.metric("推定受注確率", f"{p.win_probability}%")

            st.divider()

            c1, c2 = st.columns([3, 1])
            with c1:
                st.markdown(p.description[:400] + ("..." if len(p.description) > 400 else ""))
                st.caption(
                    f"スキル: {p.skills}　|　応募数: {p.proposals_count}件　|"
                    f"　クライアント評価: {p.client_rating} ({p.client_reviews}件)"
                )
                if p.url:
                    st.markdown(f"[案件ページを開く ↗]({p.url})")
            with c2:
                new_status = st.selectbox(
                    "ステータス",
                    list(STATUS_LABELS.keys()),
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


# ── 応募文作成 ────────────────────────────────────────────

def show_drafts():
    from app.draft_generator import generate_draft, save_and_get_draft

    st.subheader("応募文作成")

    projects = db.get_all_projects(status="new")
    if not projects:
        st.info("未応募の案件がありません")
        return

    options = {f"[{p.priority}・AI:{p.ai_score}] {p.title}": p for p in projects}
    selected_label = st.selectbox("案件を選択（優先度・AIスコア順）", list(options.keys()))
    project = options[selected_label]

    diff_icon = DIFFICULTY_COLORS.get(project.difficulty, "⚪")
    col1, col2, col3 = st.columns(3)
    col1.metric("AI活用可能性", f"{project.ai_score}点")
    col2.metric("難易度", f"{diff_icon} {project.difficulty}")
    col3.metric("推定受注確率", f"{project.win_probability}%")

    with st.expander("案件詳細"):
        st.write(f"**予算:** {project.budget_display}")
        st.write(f"**スキル:** {project.skills}")
        st.write(f"**推定作業時間:** {project.estimated_hours}")
        st.write(f"**説明:** {project.description}")

    custom_profile = st.text_area(
        "自己PR・プロフィール（空欄でデフォルト使用）",
        height=100,
        placeholder="例：AIを活用して効率的に作業します。Python・スクレイピング経験あり...",
    )

    from app.draft_generator import _get_api_key
    if not _get_api_key():
        st.warning("ANTHROPIC_API_KEY 未設定のため、テンプレート生成を使用します。Streamlit CloudのSecretsに設定するとClaude AIで生成できます。")

    if st.button("応募文を生成", type="primary"):
        with st.spinner("Claude AIで生成中..."):
            content = generate_draft(project, custom_profile)
            draft = save_and_get_draft(project.id, content)
            st.session_state[f"draft_{project.id}"] = content
            st.success(f"バージョン {draft.version} を生成しました")

    draft_key = f"draft_{project.id}"
    if draft_key in st.session_state:
        content = st.text_area("応募文（編集可能）", st.session_state[draft_key], height=320)
        col_a, col_b = st.columns(2)
        col_a.download_button("テキストとしてDL", content, file_name=f"draft_{project.id}.txt")
        if col_b.button("コードブロックで表示（コピー用）"):
            st.code(content)

    existing = db.get_drafts(project.id)
    if existing:
        st.divider()
        st.subheader("過去の応募文")
        for d in existing:
            with st.expander(f"バージョン {d.version}  ({d.created_at[:16]})"):
                st.text(d.content)


# ── スコアリング設定 ──────────────────────────────────────

def show_scoring():
    st.subheader("スコアリング設定")

    from config import SCORING_WEIGHTS, PRIORITY_THRESHOLDS, MY_SKILLS

    col1, col2 = st.columns(2)
    with col1:
        st.markdown("**配点（合計100点）**")
        weight_data = [
            {"指標": "受注可能性", "配点": SCORING_WEIGHTS["win_probability"], "内容": "競合数・減点キーワードで判定"},
            {"指標": "AI活用可能性", "配点": SCORING_WEIGHTS["ai_usability"], "内容": "AIで納品できるか"},
            {"指標": "単価", "配点": SCORING_WEIGHTS["unit_price"], "内容": "予算額の評価"},
            {"指標": "継続性", "配点": SCORING_WEIGHTS["continuity"], "内容": "長期・継続案件か"},
            {"指標": "納期余裕", "配点": SCORING_WEIGHTS["deadline_margin"], "内容": "余裕ある納期か"},
            {"指標": "クライアント評価", "配点": SCORING_WEIGHTS["client_rating"], "内容": "依頼主の信頼性"},
        ]
        st.dataframe(pd.DataFrame(weight_data), use_container_width=True, hide_index=True)

        st.markdown("**優先度基準**")
        st.markdown(f"- **S**（{PRIORITY_THRESHOLDS['S']}点以上）: AIを使えば十分納品可能")
        st.markdown(f"- **A**（{PRIORITY_THRESHOLDS['A']}点以上）: 多少調査が必要だが納品可能")
        st.markdown(f"- **B**（{PRIORITY_THRESHOLDS['B']}点以上）: 受注可能だがリスクあり")
        st.markdown(f"- **C**（{PRIORITY_THRESHOLDS['C']}点以上）: 現状は見送り推奨")
        st.markdown(f"- **D**（{PRIORITY_THRESHOLDS['C']}点未満）: スキップ")

    with col2:
        st.markdown("**減点対象キーワード（自動検出）**")
        from app.scorer import PENALTY_KEYWORDS
        st.write(", ".join(PENALTY_KEYWORDS))

        st.markdown("**高評価キーワード（AI活用可能）**")
        from app.scorer import AI_HIGH_KEYWORDS
        st.write(", ".join(AI_HIGH_KEYWORDS[:20]) + "...")

    st.divider()
    st.subheader("全案件を再スコアリング")
    st.info("config.py の MY_SKILLS や閾値を変更した後に実行してください。")
    if st.button("再スコアリング実行", type="primary"):
        projects = db.get_all_projects()
        scored = score_all(projects)
        for p in scored:
            db.upsert_project(p)
        st.success(f"{len(scored)} 件を新しい基準で再スコアリングしました")
        st.rerun()


# ── CSVインポート ─────────────────────────────────────────

def show_import():
    st.subheader("CSVインポート")

    HEADERS = "タイトル,説明,最低予算,最高予算,予算タイプ,クライアント評価,レビュー数,応募数,カテゴリ,スキル,締め切り,URL"

    with open("data/sample_projects.csv", "r", encoding="utf-8") as f:
        sample_csv = f.read()

    col_t, col_s = st.columns(2)
    col_t.download_button(
        "📋 空テンプレートをDL（自分で入力用）",
        HEADERS + "\n",
        file_name="crowdworks_template.csv",
        mime="text/csv",
        use_container_width=True,
    )
    col_s.download_button(
        "📦 サンプル20件をDL（確認・練習用）",
        sample_csv,
        file_name="sample_projects.csv",
        mime="text/csv",
        use_container_width=True,
    )

    st.divider()
    st.markdown("**カラム名（1行目に必ず入れる）:**")
    st.code(HEADERS)

    st.divider()

    col_a, col_b = st.columns(2)
    with col_a:
        st.markdown("**サンプルデータを一括登録**")
        if st.button("サンプルデータを読み込む", type="primary"):
            imported, skipped, errors = import_csv(sample_csv)
            st.success(f"{imported} 件インポート完了（スキップ: {skipped} 件）")
            for e in errors:
                st.error(e)

    with col_b:
        st.markdown("**CSVファイルをアップロード**")
        uploaded = st.file_uploader("CSVを選択", type=["csv"])
        if uploaded:
            content = uploaded.read()
            imported, skipped, errors = import_csv(content)
            if imported > 0:
                st.success(f"{imported} 件インポートしました（スキップ: {skipped} 件）")
            for e in errors:
                st.error(e)

    st.divider()
    st.subheader("登録済みデータの管理")
    col_c, col_d = st.columns(2)
    with col_c:
        if st.button("全データを削除してリセット", type="secondary"):
            st.session_state["confirm_delete"] = True
    with col_d:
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
