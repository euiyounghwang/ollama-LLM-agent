import gradio as gr
import time
from elasticsearch import Elasticsearch

# ==========================================
# 1. Elasticsearch 연결 설정
# ==========================================
USE_MOCK = True  # 실제 ES 서버 연결 시 False로 변경하세요.

if not USE_MOCK:
    es = Elasticsearch(
        "http://localhost:9200",
        # basic_auth=("elastic", "your_password")
    )

# 인덱스 목록 정의 (실제 환경에서는 es.cat.indices() 등으로 동적 조회 가능)
INDEX_CHOICES = [
    "전체 인덱스 (*)",
    "tech-docs-2026",
    "dev-guides-2026",
    "business-reports-2026",
    "security-logs-2026"
]

# 테스트용 샘플 데이터 (다양한 인덱스 및 카테고리 포함)
MOCK_DATA = [
    {"_index": "tech-docs-2026", "id": "1", "title": "Elasticsearch 기초 가이드", "content": "엘라스틱서치의 기본 개념과 역인덱스 구조를 설명합니다.", "category": "기술", "author": "김철수", "date": "2026-01-15", "score": 9.5},
    {"_index": "dev-guides-2026", "id": "2", "title": "Gradio로 빠른 AI 데모 만들기", "content": "파이썬만으로 웹 UI를 손쉽게 구축하는 방법입니다.", "category": "개발", "author": "이영희", "date": "2026-02-20", "score": 8.8},
    {"_index": "business-reports-2026", "id": "3", "title": "2026년 IT 트렌드 보고서", "content": "생성형 AI와 벡터 검색 엔진의 결합이 가속화되고 있습니다.", "category": "비즈니스", "author": "박민수", "date": "2026-03-10", "score": 7.2},
    {"_index": "tech-docs-2026", "id": "4", "title": "파이썬 데이터 분석 실무", "content": "Pandas와 Elasticsearch를 연동하여 대용량 로그를 분석합니다.", "category": "기술", "author": "김철수", "date": "2026-04-05", "score": 9.1},
    {"_index": "dev-guides-2026", "id": "5", "title": "효과적인 검색 쿼리 튜닝", "content": "Bool 쿼리와 Must, Filter 절의 차이를 이해하고 성능을 최적화합니다.", "category": "개발", "author": "정수진", "date": "2026-05-12", "score": 8.4},
    {"_index": "tech-docs-2026", "id": "6", "title": "벡터 데이터베이스와 하이브리드 검색", "content": "KNN 알고리즘과 BM25 키워드 검색을 결합한 RAG 아키텍처 구현 사례입니다.", "category": "AI/데이터", "author": "최지훈", "date": "2026-06-18", "score": 9.3},
    {"_index": "security-logs-2026", "id": "7", "title": "클라우드 보안 및 접근 제어 전략", "content": "Zero Trust 기반 API 게이트웨이와 RBAC 권한 관리 방안을 다룹니다.", "category": "보안", "author": "강현우", "date": "2026-07-22", "score": 8.6},
    {"_index": "dev-guides-2026", "id": "8", "title": "컨테이너 오케스트레이션 운영 노하우", "content": "Kubernetes 환경에서 검색 클러스터의 무중단 배포와 샤드 분배를 최적화합니다.", "category": "인프라", "author": "윤서연", "date": "2026-08-30", "score": 8.9},
]

MAX_DYNAMIC_SLOTS = 12

# ==========================================
# 2. 커스텀 CSS 및 테마 설정
# ==========================================
CUSTOM_CSS = """
.gradio-container {
    width: 100% !important;
    max-width: 100% !important;
    padding: 20px 32px !important;
    margin: 0 auto !important;
    box-sizing: border-box !important;
}

.header-banner {
    background: linear-gradient(135deg, #1e293b 0%, #0f172a 100%);
    color: white;
    padding: 24px 32px;
    border-radius: 16px;
    margin-bottom: 18px;
    box-shadow: 0 10px 25px -5px rgba(15, 23, 42, 0.2);
    border: 1px solid #334155;
    width: 100%;
    box-sizing: border-box;
}
.header-banner h1 {
    margin: 0 0 6px 0 !important;
    font-size: 1.75rem !important;
    font-weight: 700 !important;
    color: #f8fafc !important;
    letter-spacing: -0.02em;
}
.header-banner p {
    margin: 0 !important;
    color: #94a3b8 !important;
    font-size: 0.95rem !important;
}

/* [검색 대상 | 검색어 | 검색 실행] 한 줄 강제 고정 */
.unified-search-bar {
    display: flex !important;
    flex-direction: row !important;
    flex-wrap: nowrap !important;
    align-items: center !important;
    width: 100% !important;
    background: #ffffff !important;
    border: 2px solid #cbd5e1 !important;
    border-radius: 14px !important;
    padding: 6px 8px !important;
    box-shadow: 0 4px 14px rgba(15, 23, 42, 0.05) !important;
    transition: all 0.2s ease !important;
    gap: 8px !important;
    box-sizing: border-box !important;
}
.unified-search-bar:focus-within {
    border-color: #2563eb !important;
    box-shadow: 0 0 0 4px rgba(37, 99, 235, 0.12) !important;
}
.unified-search-bar > div {
    min-width: 0 !important;
    margin: 0 !important;
}

.search-field-col {
    flex: 0 0 150px !important;
    width: 150px !important;
    min-width: 150px !important;
    max-width: 150px !important;
}
.search-field-col .wrap,
.search-field-col input {
    border: none !important;
    box-shadow: none !important;
    background: #f1f5f9 !important;
    border-radius: 10px !important;
    font-weight: 600 !important;
    color: #1e293b !important;
    height: 44px !important;
}

.search-input-col {
    flex: 1 1 auto !important;
    width: 100% !important;
    min-width: 120px !important;
}
.search-input-col textarea,
.search-input-col input {
    border: none !important;
    box-shadow: none !important;
    background: transparent !important;
    font-size: 1.02rem !important;
    height: 44px !important;
    padding: 0 12px !important;
    width: 100% !important;
}

.search-btn-col {
    flex: 0 0 140px !important;
    width: 140px !important;
    min-width: 140px !important;
    max-width: 140px !important;
    height: 44px !important;
    border-radius: 10px !important;
    font-weight: 700 !important;
    font-size: 0.98rem !important;
    margin: 0 !important;
    white-space: nowrap !important;
}

.status-bar {
    background-color: #f8fafc;
    border: 1px solid #e2e8f0;
    border-left: 4px solid #3b82f6;
    padding: 12px 18px;
    border-radius: 10px;
    margin: 12px 0;
    font-size: 0.95rem;
    color: #1e293b;
    width: 100%;
    box-sizing: border-box;
}

/* 동적 카테고리 집계 패널 및 동일 크기 버튼 규격 */
.agg-panel {
    background: #ffffff;
    border: 1px solid #e2e8f0;
    border-radius: 12px;
    padding: 16px 20px;
    margin: 8px 0 14px 0;
    box-shadow: 0 2px 8px rgba(15, 23, 42, 0.03);
    width: 100%;
    box-sizing: border-box;
}
.agg-chip-row {
    display: flex !important;
    flex-wrap: wrap !important;
    gap: 10px !important;
    align-items: center !important;
    justify-content: flex-start !important;
}
.agg-chip-btn {
    flex: 0 0 190px !important;
    width: 190px !important;
    min-width: 190px !important;
    max-width: 190px !important;
    height: 44px !important;
    border-radius: 10px !important;
    font-size: 0.9rem !important;
    font-weight: 600 !important;
    padding: 0 12px !important;
    display: inline-flex !important;
    align-items: center !important;
    justify-content: center !important;
    white-space: nowrap !important;
    overflow: hidden !important;
    text-overflow: ellipsis !important;
    box-sizing: border-box !important;
}
"""

custom_theme = gr.themes.Soft(
    primary_hue="blue",
    secondary_hue="slate",
    neutral_hue="slate",
    radius_size="lg",
    font=[gr.themes.GoogleFont("Pretendard"), "ui-sans-serif", "system-ui", "sans-serif"]
)

def get_category_icon(cat_name):
    icon_map = {
        "전체": "🌐",
        "기술": "💻",
        "개발": "⚙️",
        "비즈니스": "💼",
        "AI/데이터": "🤖",
        "보안": "🛡️",
        "인프라": "☁️"
    }
    return icon_map.get(cat_name, "🏷️")

def resolve_target_index(selected_index):
    if not selected_index or selected_index == "전체 인덱스 (*)":
        return "*"
    return selected_index.strip()

# ==========================================
# 3. Elasticsearch 쿼리 생성 및 검색 함수
# ==========================================
def execute_es_search(keyword, search_field, target_index, category, author, start_date, end_date, min_score, page_size):
    start_time = time.time()
    must_clauses = []
    base_filter_clauses = []

    es_index_param = resolve_target_index(target_index)

    if keyword and keyword.strip():
        if search_field == "전체":
            must_clauses.append({
                "multi_match": {
                    "query": keyword,
                    "fields": ["_id", "title^2", "content"]
                }
            })
        else:
            field_map = {"제목": "title", "본문": "content"}
            must_clauses.append({
                "match": {field_map[search_field]: keyword}
            })
    else:
        must_clauses.append({"match_all": {}})

    if author and author.strip():
        base_filter_clauses.append({"match": {"author": author}})

    date_range = {}
    if start_date and start_date.strip():
        date_range["gte"] = start_date.strip()
    if end_date and end_date.strip():
        date_range["lte"] = end_date.strip()
    if date_range:
        base_filter_clauses.append({"range": {"date": date_range}})

    post_filter = {"term": {"category.keyword": category}} if (category and category != "전체") else None

    es_query = {
        "_target_index": es_index_param,
        "query": {
            "bool": {
                "must": must_clauses,
                "filter": base_filter_clauses
            }
        },
        "aggs": {
            "category_counts": {
                "terms": {
                    "field": "category.keyword",
                    "size": MAX_DYNAMIC_SLOTS,
                    "order": {"_count": "desc"}
                }
            }
        },
        "size": int(page_size)
    }
    if post_filter:
        es_query["post_filter"] = post_filter
    if min_score and min_score > 0:
        es_query["min_score"] = min_score

    hits_list = []
    total_filtered_count = 0
    total_unfiltered_count = 0
    buckets = []

    if USE_MOCK:
        base_matched_docs = []
        for doc in MOCK_DATA:
            # 1) 인덱스 필터링
            if es_index_param != "*" and doc["_index"] != es_index_param:
                continue

            # 2) 검색어 필터링
            if keyword and keyword.strip():
                kw = keyword.lower()
                if search_field == "제목" and kw not in doc["title"].lower():
                    continue
                elif search_field == "본문" and kw not in doc["content"].lower():
                    continue
                elif search_field == "전체" and (kw not in doc["id"].lower() and kw not in doc["title"].lower() and kw not in doc["content"].lower()):
                    continue

            # 3) 작성자, 날짜, 점수 필터링
            if author and author.strip() and author.lower() not in doc["author"].lower():
                continue
            if start_date and doc["date"] < start_date.strip():
                continue
            if end_date and doc["date"] > end_date.strip():
                continue
            if doc["score"] < min_score:
                continue

            base_matched_docs.append(doc)

        total_unfiltered_count = len(base_matched_docs)

        cat_counter = {}
        for doc in base_matched_docs:
            c = doc["category"]
            cat_counter[c] = cat_counter.get(c, 0) + 1

        sorted_cats = sorted(cat_counter.items(), key=lambda x: (-x[1], x[0]))[:MAX_DYNAMIC_SLOTS]
        buckets = [{"key": k, "doc_count": v} for k, v in sorted_cats]

        for doc in base_matched_docs:
            if category and category != "전체" and doc["category"] != category:
                continue
            hits_list.append({
                "_index": doc["_index"],
                "_id": doc["id"],
                "_score": doc["score"],
                "_source": {
                    "title": doc["title"],
                    "content": doc["content"],
                    "category": doc["category"],
                    "author": doc["author"],
                    "date": doc["date"]
                }
            })

        total_filtered_count = len(hits_list)
        hits_list = hits_list[:int(page_size)]
        took_ms = round((time.time() - start_time) * 1000, 2)
    else:
        try:
            dsl_body = {k: v for k, v in es_query.items() if k != "_target_index"}
            response = es.search(index=es_index_param, body=dsl_body)
            total_filtered_count = response["hits"]["total"]["value"]
            took_ms = response["took"]
            buckets = response.get("aggregations", {}).get("category_counts", {}).get("buckets", [])
            total_unfiltered_count = sum(b["doc_count"] for b in buckets) if buckets else total_filtered_count

            for hit in response["hits"]["hits"]:
                hits_list.append({
                    "_index": hit.get("_index", es_index_param),
                    "_id": hit["_id"],
                    "_score": round(hit["_score"], 4) if hit.get("_score") else None,
                    "_source": hit["_source"]
                })
        except Exception as e:
            error_json = {"status": "error", "message": str(e)}
            error_html = f"""
            <div class="status-bar" style="border-left-color: #ef4444; background-color: #fef2f2;">
                ❌ <b>검색 오류 발생:</b> {str(e)}
            </div>
            """
            empty_updates = [gr.update(visible=False, value="") for _ in range(MAX_DYNAMIC_SLOTS)]
            return (
                error_json,
                {"error": str(e)},
                error_html,
                es_query,
                gr.update(choices=["전체"], value="전체"),
                gr.update(visible=False),
                gr.update(value="🌐 전체 (0)", variant="primary"),
                *empty_updates
            )

    active_category = category if (category == "전체" or any(b["key"] == category for b in buckets)) else "전체"
    dynamic_choices = ["전체"] + [b["key"] for b in buckets]

    btn_updates = []
    all_btn_update = gr.update(
        value=f"🌐 전체 ({total_unfiltered_count})",
        variant="primary" if active_category == "전체" else "secondary"
    )

    for i in range(MAX_DYNAMIC_SLOTS):
        if i < len(buckets):
            b = buckets[i]
            cat_key = b["key"]
            cnt = b["doc_count"]
            pct = round((cnt / total_unfiltered_count * 100), 1) if total_unfiltered_count > 0 else 0.0
            icon = get_category_icon(cat_key)
            btn_updates.append(
                gr.update(
                    visible=True,
                    value=f"{icon} {cat_key} ({cnt} · {pct}%)",
                    variant="primary" if active_category == cat_key else "secondary"
                )
            )
        else:
            btn_updates.append(gr.update(visible=False, value=""))

    agg_json_output = {
        "index": es_index_param,
        "aggregation_name": "category_counts",
        "field": "category.keyword",
        "total_matched_before_category_filter": total_unfiltered_count,
        "active_category_filter": active_category,
        "buckets": [
            {
                "key": b["key"],
                "doc_count": b["doc_count"],
                "ratio_percent": round((b["doc_count"] / total_unfiltered_count * 100), 1) if total_unfiltered_count > 0 else 0.0
            }
            for b in buckets
        ]
    }

    result_json = {
        "status": "success",
        "index": es_index_param,
        "took_ms": took_ms,
        "active_category": active_category,
        "total_hits": total_filtered_count,
        "returned_count": len(hits_list),
        # "aggregations": {
        #     "category_counts": agg_json_output["buckets"]
        # },
        "hits": hits_list
    }

    mode_badge = "🧪 Mock 모드" if USE_MOCK else "🟢 Live 클러스터"
    index_badge = f"🗂️ 인덱스: {es_index_param}"
    filter_badge = f" | 🏷️ 필터: <b>{active_category}</b>" if active_category != "전체" else ""
    status_html = f"""
    <div class="status-bar">
        <span style="background:#dbeafe; color:#1e40af; padding:3px 8px; border-radius:6px; font-weight:600; font-size:0.85rem; margin-right:6px;">{mode_badge}</span>
        <span style="background:#e0e7ff; color:#3730a3; padding:3px 8px; border-radius:6px; font-weight:600; font-size:0.85rem; margin-right:8px;">{index_badge}</span>
        ✅ 총 <b>{total_filtered_count}건</b> 중 <b>{len(hits_list)}건</b>의 JSON 문서를 불러왔습니다.{filter_badge}
        <span style="color:#64748b; font-size:0.85rem; margin-left:6px;">(소요 시간: {took_ms}ms)</span>
    </div>
    """

    panel_visible = len(buckets) > 0

    return (
        result_json,
        agg_json_output,
        status_html,
        es_query,
        gr.update(choices=dynamic_choices, value=active_category),
        gr.update(visible=panel_visible),
        all_btn_update,
        *btn_updates
    )

def on_dynamic_category_click(btn_label, keyword, search_field, target_index, author, start_date, end_date, min_score, page_size):
    clean_text = btn_label
    for prefix in ["🌐 ", "💻 ", "⚙️ ", "💼 ", "🤖 ", "🛡️ ", "☁️ ", "🏷️ "]:
        if clean_text.startswith(prefix):
            clean_text = clean_text[len(prefix):]
            break
    selected_cat = clean_text.rsplit(" (", 1)[0].strip() if " (" in clean_text else clean_text.strip()
    return execute_es_search(keyword, search_field, target_index, selected_cat, author, start_date, end_date, min_score, page_size)

def reset_filters():
    default_html = """
    <div class="status-bar" style="border-left-color: #94a3b8;">
        💡 필터가 초기화되었습니다. 검색어를 입력하고 <b>검색 실행</b> 버튼을 눌러주세요.
    </div>
    """
    empty_updates = [gr.update(visible=False, value="") for _ in range(MAX_DYNAMIC_SLOTS)]
    return (
        "",                                                                 # keyword_input
        "전체",                                                             # search_field
        "전체 인덱스 (*)",                                                  # index_input
        gr.update(choices=["전체"], value="전체"),                          # category_input
        "",                                                                 # author_input
        "",                                                                 # start_date_input
        "",                                                                 # end_date_input
        0.0,                                                                # min_score_input
        10,                                                                 # page_size_input
        {"status": "ready", "message": "검색을 실행하면 펼쳐진 JSON 결과가 여기에 표시됩니다."},
        {"message": "검색 실행 후 카테고리 집계 결과가 표시됩니다."},
        default_html,
        {"query": {"match_all": {}}},
        gr.update(visible=False),                                           # agg_panel_group
        gr.update(value="🌐 전체 (0)", variant="primary"),                  # btn_cat_all
        *empty_updates
    )

# ==========================================
# 4. Gradio UI 레이아웃 구성
# ==========================================
with gr.Blocks(theme=custom_theme, css=CUSTOM_CSS, title="Elasticsearch 통합 검색") as demo:

    gr.HTML("""
    <div class="header-banner">
        <h1>🔍 Elasticsearch 통합 검색 시스템</h1>
        <p>인덱스 선택 · Bool 상세 필터링 · 동적 카테고리 Aggregation · 펼쳐진 JSON 응답 탐색기</p>
    </div>
    """)

    # [검색 대상 | 검색어 | 검색 실행] 한 줄 고정 검색바
    with gr.Row(elem_classes="unified-search-bar"):
        search_field = gr.Dropdown(
            choices=["전체", "제목", "본문"],
            value="전체",
            show_label=False,
            container=False,
            elem_classes="search-field-col"
        )
        keyword_input = gr.Textbox(
            placeholder="검색어를 입력하세요... (비워두면 전체 문서를 조회하고 카테고리를 동적 집계합니다)",
            show_label=False,
            container=False,
            lines=1,
            max_lines=1,
            elem_classes="search-input-col"
        )
        search_btn = gr.Button(
            "🔍 검색 실행",
            variant="primary",
            elem_classes="search-btn-col"
        )

    # 상세 검색 필터 (인덱스 선택 옵션 포함)
    with gr.Accordion("⚙️ 상세 검색 필터 옵션", open=True):
        with gr.Row():
            index_input = gr.Dropdown(
                choices=INDEX_CHOICES,
                value="전체 인덱스 (*)",
                label="🗂️ 대상 인덱스 (Index)",
                allow_custom_value=True
            )
            category_input = gr.Dropdown(
                choices=["전체"],
                value="전체",
                label="🏷️ 카테고리 (검색 결과 기반 동적 갱신)"
            )
            author_input = gr.Textbox(
                placeholder="예: 김철수",
                label="✍️ 작성자"
            )
        with gr.Row():
            start_date_input = gr.Textbox(
                placeholder="YYYY-MM-DD",
                label="📅 시작일"
            )
            end_date_input = gr.Textbox(
                placeholder="YYYY-MM-DD",
                label="📅 종료일"
            )
            min_score_input = gr.Slider(
                minimum=0.0, maximum=10.0, value=0.0, step=0.5,
                label="⭐ 최소 연관도 점수 (min_score)"
            )
            page_size_input = gr.Number(
                value=10, minimum=1, maximum=100, step=1,
                label="📄 최대 출력 개수 (size)"
            )
        with gr.Row():
            reset_btn = gr.Button("🔄 검색 조건 및 필터 초기화", variant="secondary")

    # 상태 알림 배너
    status_output = gr.HTML("""
    <div class="status-bar" style="border-left-color: #94a3b8;">
        💡 검색어를 입력하고 <b>검색 실행</b> 버튼을 누르면 검색 결과와 함께 동적 카테고리 집계가 나타납니다.
    </div>
    """)

    # 검색 이후에만 나타나는 동적 카테고리 집계 패널 (모든 버튼 동일 크기)
    with gr.Group(elem_classes="agg-panel", visible=False) as agg_panel_group:
        gr.HTML("""
        <div style="display:flex; justify-content:space-between; align-items:center; margin-bottom:12px;">
            <span style="font-weight:700; color:#1e293b; font-size:0.98rem;">
                📊 검색 결과 기반 동적 카테고리 집계 (Terms Aggregation)
            </span>
            <span style="font-size:0.82rem; color:#64748b;">
                카테고리 버튼을 클릭하면 해당 항목으로 즉시 필터링됩니다
            </span>
        </div>
        """)
        with gr.Row(elem_classes="agg-chip-row"):
            btn_cat_all = gr.Button("🌐 전체 (0)", variant="primary", elem_classes="agg-chip-btn")
            dynamic_cat_buttons = [
                gr.Button("", variant="secondary", visible=False, elem_classes="agg-chip-btn")
                for _ in range(MAX_DYNAMIC_SLOTS)
            ]

    # 결과 탭 영역
    with gr.Tabs():
        with gr.TabItem("📄 검색 결과 (JSON)"):
            result_json_output = gr.JSON(
                label="Elasticsearch Search Response",
                value={"status": "ready", "message": "검색을 실행하면 펼쳐진 JSON 결과가 여기에 표시됩니다."},
                open=True
            )
        with gr.TabItem("📊 카테고리 집계 상세 (Aggregation JSON)"):
            agg_json_viewer = gr.JSON(
                label="Elasticsearch Terms Aggregation Result",
                value={"message": "검색 실행 후 카테고리 집계 결과가 표시됩니다."},
                open=True
            )
        with gr.TabItem("🛠️ 생성된 ES DSL 쿼리"):
            query_viewer = gr.JSON(
                label="Elasticsearch Bool + Aggs Query",
                value={"query": {"match_all": {}}},
                open=True
            )

    # 이벤트 바인딩
    search_inputs = [
        keyword_input, search_field, index_input, category_input,
        author_input, start_date_input, end_date_input,
        min_score_input, page_size_input
    ]

    all_outputs = [
        result_json_output,
        agg_json_viewer,
        status_output,
        query_viewer,
        category_input,
        agg_panel_group,
        btn_cat_all,
        *dynamic_cat_buttons
    ]

    search_btn.click(fn=execute_es_search, inputs=search_inputs, outputs=all_outputs)
    keyword_input.submit(fn=execute_es_search, inputs=search_inputs, outputs=all_outputs)
    index_input.change(fn=execute_es_search, inputs=search_inputs, outputs=all_outputs)
    category_input.change(fn=execute_es_search, inputs=search_inputs, outputs=all_outputs)

    # 동적 집계 버튼 클릭 시 해당 카테고리로 즉시 재검색
    click_context_inputs = [
        keyword_input, search_field, index_input, author_input,
        start_date_input, end_date_input, min_score_input, page_size_input
    ]
    for btn in [btn_cat_all] + dynamic_cat_buttons:
        btn.click(
            fn=on_dynamic_category_click,
            inputs=[btn] + click_context_inputs,
            outputs=all_outputs
        )

    reset_outputs = [
        keyword_input, search_field, index_input, category_input,
        author_input, start_date_input, end_date_input,
        min_score_input, page_size_input,
        result_json_output, agg_json_viewer, status_output, query_viewer,
        agg_panel_group, btn_cat_all, *dynamic_cat_buttons
    ]
    reset_btn.click(fn=reset_filters, outputs=reset_outputs)

if __name__ == "__main__":
    ''' pip install gradio elasticsearch pandas'''
    demo.launch(server_name="0.0.0.0", server_port=7860)
    # demo.launch(auth = (os.getenv('GRADIO_USER'),os.getenv('GRADIO_PASSWORD')), server_name="0.0.0.0", server_port=7860)
