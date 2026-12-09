import gradio as gr
import pandas as pd
import plotly.express as px
import plotly.graph_objects as go
import random
import json
from datetime import datetime, timedelta

# 1. 현실적인 Datadog 스타일 샘플 로그 생성
def generate_sample_logs(num_rows=800):
    now = datetime.now()
    services = ["auth-service", "payment-api", "order-worker", "user-db", "api-gateway"]
    hosts = ["ip-10-0-1-12", "ip-10-0-1-45", "ip-10-0-2-88", "k8s-node-04"]
    levels = ["INFO", "INFO", "INFO", "INFO", "WARN", "ERROR"]
    
    templates = {
        "INFO": [
            ("GET /api/v1/users/profile 200 OK", 200, (12, 85)),
            ("POST /api/v1/auth/token 200 OK", 200, (35, 120)),
            ("Order event published to Kafka topic: orders", 200, (5, 25)),
            ("Redis cache hit for session_id", 200, (1, 8))
        ],
        "WARN": [
            ("Slow SQL query detected on table 'transactions'", 200, (450, 1200)),
            ("High memory pressure: JVM heap usage at 84%", 200, (150, 300)),
            ("Upstream retry triggered (attempt 2/3)", 429, (300, 800))
        ],
        "ERROR": [
            ("DatabaseConnectionTimeout: Pool exhausted after 5000ms", 504, (5000, 5050)),
            ("PaymentGatewayException: Stripe API returned 502 Bad Gateway", 502, (800, 2100)),
            ("NullPointerException at OrderService.process(OrderService.java:142)", 500, (40, 150))
        ]
    }
    
    data = []
    for _ in range(num_rows):
        timestamp = now - timedelta(minutes=random.randint(0, 120), seconds=random.randint(0, 59))
        level = random.choice(levels)
        service = random.choice(services)
        host = random.choice(hosts)
        msg, status_code, lat_range = random.choice(templates[level])
        latency = random.randint(*lat_range)
        trace_id = f"tr-{random.randint(10000000, 99999999)}"
        
        raw_json = {
            "timestamp": timestamp.isoformat(),
            "level": level,
            "service": service,
            "host": host,
            "trace_id": trace_id,
            "http": {"status_code": status_code, "response_time_ms": latency},
            "message": msg,
            "env": "production"
        }
        
        data.append({
            "Timestamp": timestamp,
            "Level": level,
            "Service": service,
            "Latency(ms)": latency,
            "Message": msg,
            "RawJSON": json.dumps(raw_json, indent=2)
        })
        
    df = pd.DataFrame(data).sort_values(by="Timestamp", ascending=False).reset_index(drop=True)
    return df

DF_LOGS = generate_sample_logs(800)

# 초기 기본 시간값 계산
def get_default_time_range():
    now = datetime.now()
    start_str = (now - timedelta(hours=2)).strftime("%Y-%m-%d %H:%M:%S")
    end_str = now.strftime("%Y-%m-%d %H:%M:%S")
    return start_str, end_str

# 2. 대시보드 데이터 필터링 및 시각화 생성 (*args 추가로 가변 인자/이벤트 충돌 방지)
def update_dashboard(search_query, time_preset, start_time_str, end_time_str, selected_levels, selected_services, time_bucket, *args):
    df = DF_LOGS.copy()
    now = datetime.now()

    # Timestamp 필터링 처리
    if time_preset != "Custom Range":
        preset_map = {
            "Last 15m": timedelta(minutes=15),
            "Last 30m": timedelta(minutes=30),
            "Last 1h": timedelta(hours=1),
            "Last 2h": timedelta(hours=2),
            "All": None
        }
        delta = preset_map.get(time_preset)
        if delta is not None:
            df = df[df["Timestamp"] >= (now - delta)]
    else:
        if start_time_str and str(start_time_str).strip():
            parsed_start = pd.to_datetime(str(start_time_str).strip(), errors="coerce")
            if pd.notna(parsed_start):
                df = df[df["Timestamp"] >= parsed_start]
        if end_time_str and str(end_time_str).strip():
            parsed_end = pd.to_datetime(str(end_time_str).strip(), errors="coerce")
            if pd.notna(parsed_end):
                df = df[df["Timestamp"] <= parsed_end]

    if selected_levels:
        df = df[df["Level"].isin(selected_levels)]
    if selected_services:
        df = df[df["Service"].isin(selected_services)]
    if search_query:
        q = str(search_query)
        df = df[
            df["Message"].str.contains(q, case=False, na=False) |
            df["Service"].str.contains(q, case=False, na=False) |
            df["Timestamp"].dt.strftime("%Y-%m-%d %H:%M:%S").str.contains(q, case=False, na=False)
        ]

    # KPI 수치 계산
    total_cnt = len(df)
    error_cnt = len(df[df["Level"] == "ERROR"])
    warn_cnt = len(df[df["Level"] == "WARN"])
    error_rate = (error_cnt / total_cnt * 100) if total_cnt > 0 else 0
    avg_latency = int(df["Latency(ms)"].mean()) if total_cnt > 0 else 0

    # 상단 KPI 카드 HTML (화이트 라이트 테마)
    kpi_html = f"""
    <div style="display: grid; grid-template-columns: repeat(4, 1fr); gap: 16px; margin-bottom: 10px;">
        <div style="background: #ffffff; border: 1px solid #e2e8f0; border-left: 5px solid #632ca6; border-radius: 8px; padding: 16px 20px; box-shadow: 0 1px 3px rgba(0,0,0,0.04);">
            <div style="color: #64748b; font-size: 12px; font-weight: 700; text-transform: uppercase;">Total Events</div>
            <div style="color: #0f172a; font-size: 28px; font-weight: 800; margin-top: 4px;">{total_cnt:,}</div>
        </div>
        <div style="background: #ffffff; border: 1px solid #e2e8f0; border-left: 5px solid #ef4444; border-radius: 8px; padding: 16px 20px; box-shadow: 0 1px 3px rgba(0,0,0,0.04);">
            <div style="color: #64748b; font-size: 12px; font-weight: 700; text-transform: uppercase;">Errors ({error_rate:.1f}%)</div>
            <div style="color: #dc2626; font-size: 28px; font-weight: 800; margin-top: 4px;">{error_cnt:,}</div>
        </div>
        <div style="background: #ffffff; border: 1px solid #e2e8f0; border-left: 5px solid #f59e0b; border-radius: 8px; padding: 16px 20px; box-shadow: 0 1px 3px rgba(0,0,0,0.04);">
            <div style="color: #64748b; font-size: 12px; font-weight: 700; text-transform: uppercase;">Warnings</div>
            <div style="color: #d97706; font-size: 28px; font-weight: 800; margin-top: 4px;">{warn_cnt:,}</div>
        </div>
        <div style="background: #ffffff; border: 1px solid #e2e8f0; border-left: 5px solid #0ea5e9; border-radius: 8px; padding: 16px 20px; box-shadow: 0 1px 3px rgba(0,0,0,0.04);">
            <div style="color: #64748b; font-size: 12px; font-weight: 700; text-transform: uppercase;">Avg Latency</div>
            <div style="color: #0284c7; font-size: 28px; font-weight: 800; margin-top: 4px;">{avg_latency} <span style="font-size:14px; color:#64748b;">ms</span></div>
        </div>
    </div>
    """

    # 시계열 막대 차트 (화이트 배경 & 선명한 컬러)
    color_map = {"INFO": "#10b981", "WARN": "#f59e0b", "ERROR": "#ef4444"}
    bucket_val = time_bucket if time_bucket else "5min"
    
    if not df.empty:
        df["TimeBucket"] = df["Timestamp"].dt.floor(bucket_val)
        agg_df = df.groupby(["TimeBucket", "Level"]).size().reset_index(name="Count")
        
        fig_time = px.bar(
            agg_df, x="TimeBucket", y="Count", color="Level",
            color_discrete_map=color_map,
            labels={"TimeBucket": "Timestamp", "Count": "Log Count", "Level": "Status"}
        )
        fig_time.update_layout(
            title=dict(text="📈 Log Volume Over Time", font=dict(size=16, color="#0f172a")),
            barmode="stack",
            bargap=0.22,
            plot_bgcolor="#ffffff",
            paper_bgcolor="#ffffff",
            font=dict(color="#334155", size=12),
            margin=dict(l=20, r=20, t=48, b=25),
            height=380,
            legend=dict(orientation="h", yanchor="bottom", y=1.02, xanchor="right", x=1),
            xaxis=dict(showgrid=False, linecolor="#cbd5e1", tickfont=dict(color="#475569")),
            yaxis=dict(gridcolor="#f1f5f9", zeroline=False, tickfont=dict(color="#475569"))
        )

        # 서비스별 집계 가로 막대 그래프
        svc_df = df.groupby(["Service", "Level"]).size().reset_index(name="Count")
        fig_svc = px.bar(
            svc_df, y="Service", x="Count", color="Level",
            orientation="h",
            color_discrete_map=color_map,
            labels={"Service": "", "Count": "Events", "Level": ""}
        )
        fig_svc.update_layout(
            title=dict(text="🧩 Logs by Service", font=dict(size=16, color="#0f172a")),
            barmode="stack",
            plot_bgcolor="#ffffff",
            paper_bgcolor="#ffffff",
            font=dict(color="#334155", size=12),
            margin=dict(l=15, r=20, t=48, b=25),
            height=380,
            showlegend=False,
            xaxis=dict(gridcolor="#f1f5f9", zeroline=False, tickfont=dict(color="#475569")),
            yaxis=dict(showgrid=False, categoryorder="total ascending", tickfont=dict(color="#334155", size=12))
        )
    else:
        fig_time = go.Figure().update_layout(title="No Data", paper_bgcolor="#ffffff", plot_bgcolor="#ffffff", height=380)
        fig_svc = go.Figure().update_layout(title="No Data", paper_bgcolor="#ffffff", plot_bgcolor="#ffffff", height=380)

    # 테이블 표시용 데이터 가공 (날짜 포함 Timestamp 표시)
    badge_map = {"INFO": "🟢 INFO", "WARN": "🟡 WARN", "ERROR": "🔴 ERROR"}
    display_df = df[["Timestamp", "Level", "Service", "Latency(ms)", "Message"]].copy()
    display_df["Timestamp"] = display_df["Timestamp"].dt.strftime("%Y-%m-%d %H:%M:%S.%f").str[:-3]
    display_df["Level"] = display_df["Level"].map(badge_map)

    default_json = df.iloc[0]["RawJSON"] if not df.empty else "{}"

    return kpi_html, fig_time, fig_svc, display_df, df, default_json

# 프리셋 선택 시 Start/End 입력란 동기화 및 활성화 제어
def on_preset_change(time_preset, *args):
    now = datetime.now()
    preset_map = {
        "Last 15m": timedelta(minutes=15),
        "Last 30m": timedelta(minutes=30),
        "Last 1h": timedelta(hours=1),
        "Last 2h": timedelta(hours=2),
        "All": timedelta(hours=2)
    }
    if time_preset in preset_map:
        start_str = (now - preset_map[time_preset]).strftime("%Y-%m-%d %H:%M:%S")
        end_str = now.strftime("%Y-%m-%d %H:%M:%S")
        return gr.update(value=start_str, interactive=False), gr.update(value=end_str, interactive=False)
    else:
        return gr.update(interactive=True), gr.update(interactive=True)

# 테이블 행 클릭 시 우측 JSON 상세 패널 업데이트
def on_select_row(df_state, evt: gr.SelectData):
    if df_state is None or df_state.empty:
        return "{}"
    row_idx = evt.index[0]
    return df_state.iloc[row_idx]["RawJSON"]

def refresh_data(search_query, time_preset, start_time_str, end_time_str, selected_levels, selected_services, time_bucket, *args):
    global DF_LOGS
    DF_LOGS = generate_sample_logs(800)
    return update_dashboard(search_query, time_preset, start_time_str, end_time_str, selected_levels, selected_services, time_bucket)

# 3. 커스텀 CSS (깔끔한 화이트 라이트 테마)
custom_css = """
body, .gradio-container {
    background-color: #f8fafc !important;
    color: #0f172a !important;
    font-family: 'Inter', -apple-system, BlinkMacSystemFont, sans-serif !important;
    max-width: 100% !important;
}
.panel-box {
    background-color: #ffffff !important;
    border: 1px solid #e2e8f0 !important;
    border-radius: 10px !important;
    padding: 16px !important;
    box-shadow: 0 1px 3px rgba(0, 0, 0, 0.04) !important;
}
.header-banner {
    background: #ffffff;
    border: 1px solid #e2e8f0;
    border-left: 6px solid #632ca6;
    border-radius: 10px;
    padding: 14px 22px;
    margin-bottom: 12px;
    display: flex;
    align-items: center;
    justify-content: space-between;
    box-shadow: 0 1px 3px rgba(0, 0, 0, 0.04);
}
"""

# 4. Gradio UI 레이아웃 (독립된 Blocks 인스턴스로 컴포넌트 충돌 방지)
def create_app():
    init_start, init_end = get_default_time_range()

    with gr.Blocks(css=custom_css, theme=gr.themes.Default(primary_hue="purple", neutral_hue="slate")) as app:
        filtered_state = gr.State()

        # 상단 헤더 배너
        gr.HTML("""
        <div class="header-banner">
            <div>
                <span style="font-size: 22px; font-weight: 800; color: #0f172a;">🐶 Log Explorer</span>
                <span style="margin-left: 10px; background: #f3e8ff; color: #632ca6; border: 1px solid #d8b4fe; font-size: 11px; padding: 3px 10px; border-radius: 12px; font-weight: 700;">LIVE TAIL</span>
            </div>
            <div style="color: #475569; font-size: 13px;">env: <b>production</b> &nbsp;|&nbsp; cluster: <b>aws-us-east-1</b></div>
        </div>
        """)

        # 1단 검색 바: 키워드 검색 + 집계 단위 + 새로고침
        with gr.Row():
            search_input = gr.Textbox(
                placeholder="🔍 Search logs by message, service, or timestamp (e.g., timeout, 502, payment-api, 15:30)...",
                show_label=False,
                scale=5,
                container=False
            )
            time_bucket_dropdown = gr.Dropdown(
                choices=["1min", "5min", "10min"],
                value="5min",
                show_label=False,
                scale=1,
                container=False
            )
            refresh_btn = gr.Button("🔄 Refresh", variant="primary", scale=1)

        # 2단 검색 바: Timestamp 범위 필터 (프리셋 + Start/End 직접 입력)
        with gr.Row(elem_classes="panel-box"):
            time_preset_dropdown = gr.Dropdown(
                choices=["Last 15m", "Last 30m", "Last 1h", "Last 2h", "All", "Custom Range"],
                value="Last 2h",
                label="🕒 Time Range",
                scale=2
            )
            start_time_input = gr.Textbox(
                value=init_start,
                label="Start Timestamp (YYYY-MM-DD HH:MM:SS)",
                placeholder="YYYY-MM-DD HH:MM:SS",
                interactive=False,
                scale=3
            )
            end_time_input = gr.Textbox(
                value=init_end,
                label="End Timestamp (YYYY-MM-DD HH:MM:SS)",
                placeholder="YYYY-MM-DD HH:MM:SS",
                interactive=False,
                scale=3
            )

        # 상단 KPI 카드 영역
        kpi_display = gr.HTML()

        # 메인 영역: 좌측 Facets + 우측 대형 차트 & 대형 Log Stream
        with gr.Row():
            # 좌측 사이드바 (Facets 필터)
            with gr.Column(scale=1, min_width=200, elem_classes="panel-box"):
                gr.Markdown("### 🎛️ Facets")
                level_filter = gr.CheckboxGroup(
                    choices=["INFO", "WARN", "ERROR"],
                    value=["INFO", "WARN", "ERROR"],
                    label="STATUS"
                )
                gr.HTML("<hr style='border-color: #e2e8f0; margin: 14px 0;'>")
                service_filter = gr.CheckboxGroup(
                    choices=["auth-service", "payment-api", "order-worker", "user-db", "api-gateway"],
                    value=["auth-service", "payment-api", "order-worker", "user-db", "api-gateway"],
                    label="SERVICE"
                )

            # 우측 메인 뷰
            with gr.Column(scale=5):
                # 대형 차트 2단 구성
                with gr.Row():
                    with gr.Column(scale=2, elem_classes="panel-box"):
                        time_chart = gr.Plot(show_label=False, container=False)
                    with gr.Column(scale=1, elem_classes="panel-box"):
                        service_chart = gr.Plot(show_label=False, container=False)

                # 하단 대형 로그 스트림 테이블 + JSON 상세 뷰어
                with gr.Row():
                    with gr.Column(scale=3, elem_classes="panel-box"):
                        gr.Markdown("### 📜 Log Stream *(행을 클릭하면 우측에 상세 JSON이 표시됩니다)*")
                        log_table = gr.Dataframe(
                            headers=["Timestamp", "Level", "Service", "Latency(ms)", "Message"],
                            datatype=["str", "str", "str", "number", "str"],
                            interactive=False,
                            wrap=True,
                            max_height=650
                        )
                    with gr.Column(scale=2, elem_classes="panel-box"):
                        gr.Markdown("### 🔎 Event Attributes (JSON)")
                        json_inspector = gr.Code(language="json", label="Payload", lines=28)

        # 이벤트 바인딩 (각 컴포넌트 리스트를 명확히 고정)
        filter_inputs = [
            search_input,
            time_preset_dropdown,
            start_time_input,
            end_time_input,
            level_filter,
            service_filter,
            time_bucket_dropdown
        ]
        dashboard_outputs = [
            kpi_display,
            time_chart,
            service_chart,
            log_table,
            filtered_state,
            json_inspector
        ]

        time_preset_dropdown.change(
            fn=on_preset_change,
            inputs=[time_preset_dropdown],
            outputs=[start_time_input, end_time_input]
        ).then(
            fn=update_dashboard,
            inputs=filter_inputs,
            outputs=dashboard_outputs
        )

        search_input.submit(fn=update_dashboard, inputs=filter_inputs, outputs=dashboard_outputs)
        search_input.change(fn=update_dashboard, inputs=filter_inputs, outputs=dashboard_outputs)
        start_time_input.change(fn=update_dashboard, inputs=filter_inputs, outputs=dashboard_outputs)
        end_time_input.change(fn=update_dashboard, inputs=filter_inputs, outputs=dashboard_outputs)
        level_filter.change(fn=update_dashboard, inputs=filter_inputs, outputs=dashboard_outputs)
        service_filter.change(fn=update_dashboard, inputs=filter_inputs, outputs=dashboard_outputs)
        time_bucket_dropdown.change(fn=update_dashboard, inputs=filter_inputs, outputs=dashboard_outputs)
        refresh_btn.click(fn=refresh_data, inputs=filter_inputs, outputs=dashboard_outputs)

        # 테이블 행 선택 이벤트
        log_table.select(fn=on_select_row, inputs=[filtered_state], outputs=[json_inspector])

        # 초기 로드 (inputs를 명시적으로 전달하여 파라미터 불일치 방지)
        app.load(fn=update_dashboard, inputs=filter_inputs, outputs=dashboard_outputs)

    return app

if __name__ == "__main__":
    ''' pip install gradio pandas plotly '''
    demo = create_app()
    demo.launch(server_name="0.0.0.0", server_port=7860)
    # demo.launch(auth = (os.getenv('GRADIO_USER'),os.getenv('GRADIO_PASSWORD')), server_name="0.0.0.0", server_port=7860)
