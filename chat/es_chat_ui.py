import gradio as gr
import requests
import json
from openai import OpenAI

# ==========================================
# 1. 기본 설정 (Ollama & MCPO 연결)
# ==========================================
OLLAMA_BASE_URL = "http://localhost:11434/v1"
OLLAMA_API_KEY = "ollama"
DEFAULT_MODEL = "llama3.2"
DEFAULT_MCPO_URL = "http://localhost:8000/my_basic_server/openapi.json"

client = OpenAI(base_url=OLLAMA_BASE_URL, api_key=OLLAMA_API_KEY)

# ==========================================
# 2. Gradio 6.x 히스토리 텍스트 안전 추출 유틸리티
# ==========================================
def extract_text_content(content):
    """Gradio 6.x의 content(str 또는 list of dicts)에서 순수 문자열만 안전하게 추출합니다."""
    if content is None:
        return ""
    if isinstance(content, str):
        return content
    if isinstance(content, list):
        texts = []
        for item in content:
            if isinstance(item, str):
                texts.append(item)
            elif isinstance(item, dict) and "text" in item:
                texts.append(str(item["text"]))
        return "".join(texts)
    return str(content)

# ==========================================
# 3. MCPO (OpenAPI) 연동 유틸리티 함수
# ==========================================
def fetch_mcpo_tools(mcpo_openapi_url):
    """MCPO 서버의 OpenAPI 스펙을 읽어와 OpenAI Tool 포맷으로 변환합니다."""
    if not mcpo_openapi_url:
        return [], {}, "⚠️ MCPO URL이 입력되지 않았습니다."
    
    try:
        resp = requests.get(mcpo_openapi_url, timeout=5)
        resp.raise_for_status()
        spec = resp.json()
        
        tools = []
        tool_routes = {}
        base_url = mcpo_openapi_url.rsplit("/", 1)[0]

        for path, methods in spec.get("paths", {}).items():
            for method, details in methods.items():
                if method.lower() == "post":
                    op_id = details.get("operationId", path.strip("/").replace("/", "_"))
                    desc = details.get("summary") or details.get("description") or f"Execute {path}"
                    
                    schema = {"type": "object", "properties": {}}
                    req_body = details.get("requestBody", {})
                    content = req_body.get("content", {}).get("application/json", {})
                    if "schema" in content:
                        raw_schema = content["schema"]
                        if "$ref" in raw_schema:
                            ref_name = raw_schema["$ref"].split("/")[-1]
                            schema = spec.get("components", {}).get("schemas", {}).get(ref_name, schema)
                        else:
                            schema = raw_schema

                    tools.append({
                        "type": "function",
                        "function": {
                            "name": op_id,
                            "description": desc,
                            "parameters": schema
                        }
                    })
                    tool_routes[op_id] = f"{base_url}{path}"
                    
        return tools, tool_routes, f"✅ {len(tools)}개의 MCP 도구를 성공적으로 불러왔습니다!"
    except Exception as e:
        return [], {}, f"❌ MCPO 연결 실패: {str(e)}"

def execute_mcpo_tool(url, args_json):
    """실제 MCPO 엔드포인트로 POST 요청을 보내 도구를 실행합니다."""
    try:
        args = json.loads(args_json) if isinstance(args_json, str) else args_json
        resp = requests.post(url, json=args, timeout=15)
        resp.raise_for_status()
        return json.dumps(resp.json(), ensure_ascii=False)
    except Exception as e:
        return json.dumps({"error": str(e)}, ensure_ascii=False)

# ==========================================
# 4. 채팅 및 즉시 취소 가능 스트리밍 로직
# ==========================================
def add_user_message(message, history):
    """사용자 메시지를 즉시 대화창에 추가하고 입력창을 비웁니다."""
    history = list(history) if history else []
    if not message or not message.strip():
        return "", history
    
    # 이전 봇 답변이 비어있는 상태(중단 직후 등)라면 정리
    if history and history[-1].get("role") == "assistant":
        prev_text = extract_text_content(history[-1].get("content"))
        if not prev_text.strip():
            history.pop()
            
    history.append({"role": "user", "content": message.strip()})
    return "", history

def bot_response(
    history, 
    model_name, 
    system_prompt, 
    temperature, 
    top_p, 
    max_tokens, 
    use_mcpo, 
    tools_state, 
    routes_state
):
    """이전 스트리밍이 취소되면 즉시 종료되고 최신 질문에 대한 답변만 스트리밍합니다."""
    if not history:
        yield history
        return

    # 마지막 메시지가 user가 아니면 생성하지 않음 (중복 호출 방지)
    if history[-1].get("role") != "user":
        yield history
        return

    # 대화 내역 구성 (직전까지 완료된 대화)
    messages = [{"role": "system", "content": system_prompt}]
    for msg in history[:-1]:
        role = msg.get("role", "user")
        text = extract_text_content(msg.get("content"))
        if role == "assistant":
            clean_bot = text.split("---\n**🤖 답변:**\n")[-1].strip()
            if clean_bot:
                messages.append({"role": "assistant", "content": clean_bot})
        elif role == "user" and text.strip():
            messages.append({"role": "user", "content": text})

    latest_user_text = extract_text_content(history[-1].get("content"))
    messages.append({"role": "user", "content": latest_user_text})

    # 새로운 봇 응답 슬롯 추가
    current_history = [dict(m) for m in history] + [{"role": "assistant", "content": ""}]
    active_tools = tools_state if (use_mcpo and tools_state) else None
    stream = None

    try:
        # 1차 호출 (도구 사용 여부 확인)
        if active_tools:
            response = client.chat.completions.create(
                model=model_name,
                messages=messages,
                tools=active_tools,
                temperature=temperature,
                top_p=top_p,
                max_tokens=max_tokens,
            )
            resp_msg = response.choices[0].message

            if resp_msg.tool_calls:
                messages.append(resp_msg)
                tool_logs = "🛠️ **MCP 도구 실행 중...**\n"
                current_history[-1]["content"] = tool_logs
                yield current_history

                for tool_call in resp_msg.tool_calls:
                    fn_name = tool_call.function.name
                    fn_args = tool_call.function.arguments
                    target_url = routes_state.get(fn_name)

                    tool_logs += f"- `{fn_name}` 호출 (인자: `{fn_args}`)\n"
                    current_history[-1]["content"] = tool_logs
                    yield current_history

                    tool_result = execute_mcpo_tool(target_url, fn_args)
                    messages.append({
                        "role": "tool",
                        "tool_call_id": tool_call.id,
                        "name": fn_name,
                        "content": tool_result
                    })

                tool_logs += "\n---\n**🤖 답변:**\n"
                current_history[-1]["content"] = tool_logs
                yield current_history

                stream = client.chat.completions.create(
                    model=model_name,
                    messages=messages,
                    temperature=temperature,
                    top_p=top_p,
                    max_tokens=max_tokens,
                    stream=True
                )
                accumulated_text = tool_logs
                for chunk in stream:
                    content = chunk.choices[0].delta.content or ""
                    if content:
                        accumulated_text += content
                        current_history[-1]["content"] = accumulated_text
                        yield current_history
                return

        # 일반 스트리밍 응답 (문자열 누적을 로컬 변수로 안전하게 관리)
        stream = client.chat.completions.create(
            model=model_name,
            messages=messages,
            temperature=temperature,
            top_p=top_p,
            max_tokens=max_tokens,
            stream=True
        )
        accumulated_text = ""
        for chunk in stream:
            content = chunk.choices[0].delta.content or ""
            if content:
                accumulated_text += content
                current_history[-1]["content"] = accumulated_text
                yield current_history

    except GeneratorExit:
        # 새로운 질문이 전송되어 기존 제너레이터가 취소될 때 HTTP 스트림 즉시 종료
        if stream is not None and hasattr(stream, "close"):
            try:
                stream.close()
            except Exception:
                pass
        return

    except Exception as e:
        current_history[-1]["content"] = (
            f"❌ **오류 발생:** `{str(e)}`\n\n"
            f"Ollama가 실행 중인지, 모델명(`{model_name}`)이 정확한지 확인해주세요."
        )
        yield current_history

# ==========================================
# 5. 커스텀 CSS 및 Gradio UI 구성
# ==========================================
custom_css = """
.gradio-container {
    font-family: 'Pretendard', -apple-system, BlinkMacSystemFont, system-ui, Roboto, sans-serif !important;
    max-width: 1400px !important;
    margin: auto !important;
}
#header-banner {
    background: linear-gradient(135deg, #1e293b 0%, #0f172a 100%);
    color: white;
    padding: 20px 25px;
    border-radius: 16px;
    margin-bottom: 15px;
    box-shadow: 0 4px 20px rgba(0, 0, 0, 0.15);
    border: 1px solid #334155;
}
#header-banner h1 {
    margin: 0;
    font-size: 1.6rem;
    font-weight: 700;
    background: linear-gradient(90deg, #38bdf8, #818cf8);
    -webkit-background-clip: text;
    -webkit-text-fill-color: transparent;
}
#header-banner p {
    margin: 5px 0 0 0;
    color: #94a3b8;
    font-size: 0.9rem;
}
#chatbot-box {
    border-radius: 16px !important;
    border: 1px solid #e2e8f0 !important;
    box-shadow: 0 4px 12px rgba(0,0,0,0.03) !important;
}
/* 답변 텍스트 깨짐 및 가로 스크롤 방지 */
#chatbot-box .message-wrap,
#chatbot-box .prose {
    word-break: break-word !important;
    overflow-wrap: anywhere !important;
}
#chatbot-box pre {
    white-space: pre-wrap !important;
    word-break: break-all !important;
    overflow-x: auto !important;
}
#msg-input textarea {
    border-radius: 12px !important;
    font-size: 1rem !important;
}
"""

theme = gr.themes.Soft(
    primary_hue="indigo",
    secondary_hue="sky",
    neutral_hue="slate",
    radius_size="lg",
).set(
    body_background_fill="*neutral_50",
    block_background_fill="white",
    block_border_width="1px",
)

with gr.Blocks(title="Llama 3.2 + MCPO Pro Studio") as demo:
    tools_state = gr.State([])
    routes_state = gr.State({})

    with gr.Row(elem_id="header-banner"):
        with gr.Column():
            gr.HTML("""
                <h1>🦙 Llama 3.2 × MCPO Pro Studio</h1>
                <p>Ollama 로컬 LLM과 MCP(Model Context Protocol) 도구를 결합한 올인원 AI 워크스페이스</p>
            """)

    with gr.Row():
        # 왼쪽 사이드바
        with gr.Column(scale=3, min_width=320):
            with gr.Tabs():
                with gr.Tab("🔌 MCPO 도구"):
                    gr.Markdown("### MCP-to-OpenAPI 연동")
                    use_mcpo = gr.Checkbox(label="MCPO 도구 호출 활성화", value=True)
                    mcpo_url_input = gr.Textbox(
                        label="MCPO OpenAPI URL", 
                        value=DEFAULT_MCPO_URL,
                        placeholder="http://localhost:8000/openapi.json"
                    )
                    sync_btn = gr.Button("🔄 도구 목록 동기화", variant="primary", size="sm")
                    mcpo_status = gr.Markdown("상태: 대기 중 (동기화 버튼을 눌러주세요)")
                    
                    with gr.Accordion("로드된 도구 상세 보기 (JSON)", open=False):
                        tools_json_view = gr.JSON(label="활성화된 MCP Tools")

                with gr.Tab("⚙️ 모델 설정"):
                    model_name = gr.Dropdown(
                        choices=["llama3.2", "llama3.2:1b", "llama3.2:3b", "llama3.1", "qwen2.5"],
                        value=DEFAULT_MODEL,
                        label="Ollama 모델 선택 (직접 입력 가능)",
                        allow_custom_value=True
                    )
                    temperature = gr.Slider(0.0, 2.0, value=0.7, step=0.05, label="Temperature (창의성)")
                    top_p = gr.Slider(0.1, 1.0, value=0.9, step=0.05, label="Top-P (핵 샘플링)")
                    max_tokens = gr.Slider(256, 8192, value=2048, step=256, label="Max Tokens (최대 응답 길이)")

                with gr.Tab("🧠 페르소나"):
                    preset_dropdown = gr.Dropdown(
                        choices=[
                            "기본 어시스턴트",
                            "시니어 풀스택 개발자",
                            "데이터 분석가 & 리서처",
                            "번역가 (자연스러운 한국어)"
                        ],
                        value="기본 어시스턴트",
                        label="프롬프트 프리셋"
                    )
                    system_prompt = gr.Textbox(
                        label="System Prompt",
                        lines=8,
                        value="당신은 유능하고 친절한 AI 어시스턴트입니다. 사용자의 질문에 명확하고 체계적으로 답변하며, 필요한 경우 제공된 MCP 도구를 적극적으로 활용하세요."
                    )

            with gr.Accordion("💾 대화 관리 및 내보내기", open=False):
                export_btn = gr.Button("📥 대화 내역 JSON 다운로드", size="sm")
                export_file = gr.File(label="다운로드 파일", visible=False)

        # 오른쪽 메인 영역
        with gr.Column(scale=7):
            chatbot = gr.Chatbot(
                elem_id="chatbot-box",
                height=620,
                buttons=["copy"],
                avatar_images=(
                    "https://api.dicebear.com/7.x/notionists/svg?seed=User", 
                    "https://api.dicebear.com/7.x/bottts/svg?seed=Llama"
                ),
                placeholder="👋 안녕하세요! Llama 3.2와 MCP 도구가 준비되었습니다. 무엇을 도와드릴까요?"
            )

            with gr.Row():
                msg_input = gr.Textbox(
                    elem_id="msg-input",
                    placeholder="답변 중에도 새 메시지를 입력하면 이전 생성을 멈추고 즉시 새 답변을 시작합니다...",
                    show_label=False,
                    scale=8,
                    lines=2,
                    max_lines=6,
                    autofocus=True
                )
                with gr.Column(scale=1, min_width=120):
                    submit_btn = gr.Button("전송 🚀", variant="primary", size="sm")
                    stop_btn = gr.Button("중단 ⏹️", variant="stop", size="sm")
                    clear_btn = gr.Button("초기화 🗑️", variant="secondary", size="sm")

            gr.Examples(
                examples=[
                    "현재 연결된 MCP 도구로 어떤 작업들을 할 수 있는지 알려줘.",
                    "파이썬으로 비동기 웹 크롤러 코드를 깔끔하게 작성해줘.",
                    "오늘의 주요 IT 트렌드를 요약해줘."
                ],
                inputs=msg_input,
                label="💡 추천 질문 (클릭 시 입력창에 자동 입력)"
            )

    # ==========================================
    # 6. 이벤트 핸들러 바인딩 (즉시 취소 및 레이스 컨디션 방지)
    # ==========================================
    def on_sync_mcpo(url):
        tools, routes, status = fetch_mcpo_tools(url)
        return tools, routes, status, tools

    sync_btn.click(
        fn=on_sync_mcpo,
        inputs=[mcpo_url_input],
        outputs=[tools_state, routes_state, mcpo_status, tools_json_view]
    )

    demo.load(
        fn=on_sync_mcpo,
        inputs=[mcpo_url_input],
        outputs=[tools_state, routes_state, mcpo_status, tools_json_view]
    )

    def update_persona(preset):
        presets = {
            "기본 어시스턴트": "당신은 유능하고 친절한 AI 어시스턴트입니다. 사용자의 질문에 명확하고 체계적으로 답변하며, 필요한 경우 제공된 MCP 도구를 적극적으로 활용하세요.",
            "시니어 풀스택 개발자": "당신은 15년 차 시니어 풀스택 개발자입니다. 코드의 가독성, 성능, 보안, 최신 베스트 프랙티스를 최우선으로 고려하여 실무에 바로 적용 가능한 코드와 아키텍처를 제시하세요.",
            "데이터 분석가 & 리서처": "당신은 철저한 데이터 분석가입니다. 추측을 배제하고 사실과 데이터에 기반하여 논리적으로 추론하며, 필요시 MCP 도구를 호출해 최신 정보를 검증하세요.",
            "번역가 (자연스러운 한국어)": "당신은 전문 번역가입니다. 원문의 뉘앙스와 문맥을 완벽히 파악하여 가장 자연스럽고 세련된 한국어로 번역하세요."
        }
        return presets.get(preset, "")

    preset_dropdown.change(fn=update_persona, inputs=[preset_dropdown], outputs=[system_prompt])

    bot_inputs = [
        chatbot, model_name, system_prompt, 
        temperature, top_p, max_tokens, use_mcpo, tools_state, routes_state
    ]

    # Enter 입력 시: 1) 즉시 사용자 메시지 반영 -> 2) 기존 스트리밍 취소 후 새 스트리밍 시작
    user_enter_event = msg_input.submit(
        fn=add_user_message,
        inputs=[msg_input, chatbot],
        outputs=[msg_input, chatbot],
        queue=False
    )
    bot_enter_event = user_enter_event.then(
        fn=bot_response,
        inputs=bot_inputs,
        outputs=[chatbot],
        concurrency_limit=None
    )

    # 전송 버튼 클릭 시: 1) 즉시 사용자 메시지 반영 -> 2) 기존 스트리밍 취소 후 새 스트리밍 시작
    user_click_event = submit_btn.click(
        fn=add_user_message,
        inputs=[msg_input, chatbot],
        outputs=[msg_input, chatbot],
        queue=False
    )
    bot_click_event = user_click_event.then(
        fn=bot_response,
        inputs=bot_inputs,
        outputs=[chatbot],
        concurrency_limit=None
    )

    # 새 질문 제출 및 중단/초기화 버튼이 진행 중인 모든 봇 스트리밍을 즉시 취소하도록 연결
    active_bot_events = [bot_enter_event, bot_click_event]
    msg_input.submit(fn=None, cancels=active_bot_events, queue=False)
    submit_btn.click(fn=None, cancels=active_bot_events, queue=False)
    stop_btn.click(fn=None, cancels=active_bot_events, queue=False)

    clear_btn.click(fn=lambda: [], inputs=None, outputs=[chatbot], cancels=active_bot_events, queue=False)

    def export_chat(history):
        filepath = "chat_history.json"
        with open(filepath, "w", encoding="utf-8") as f:
            json.dump(history, f, ensure_ascii=False, indent=2)
        return gr.File(value=filepath, visible=True)

    export_btn.click(fn=export_chat, inputs=[chatbot], outputs=[export_file])

if __name__ == "__main__":
    demo.queue(default_concurrency_limit=None).launch(
        server_name="0.0.0.0", 
        server_port=7860, 
        share=False,
        theme=theme,
        css=custom_css
    )
