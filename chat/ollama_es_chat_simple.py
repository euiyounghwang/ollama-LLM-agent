import re
import json
import requests
import ollama
import gradio as gr

MCPO_BASE_URL = "http://localhost:8000"
CONFIG_PATH = "./chat/config.json"
MODEL_NAME = "llama3.2"

def load_mcpo_tools(config_path: str, base_url: str):
    """config.json을 읽어 mcpo의 각 서버 openapi.json에서 도구 목록과 실행 엔드포인트를 추출합니다."""
    with open(config_path, "r", encoding="utf-8") as f:
        config = json.load(f)

    ollama_tools = []
    tool_routes = {}

    for server_name in config.get("mcpServers", {}).keys():
        openapi_url = f"{base_url}/{server_name}/openapi.json"
        try:
            resp = requests.get(openapi_url, timeout=5)
            resp.raise_for_status()
            spec = resp.json()
        except Exception as e:
            print(f"[경고] '{server_name}' 스키마 로드 실패 ({openapi_url}): {e}")
            continue

        schemas = spec.get("components", {}).get("schemas", {})

        for path, methods in spec.get("paths", {}).items():
            if "post" not in methods:
                continue

            post_info = methods["post"]
            raw_func_name = path.strip("/").replace("/", "_")
            full_tool_name = f"{server_name}__{raw_func_name}"
            description = post_info.get("summary") or post_info.get("description") or raw_func_name

            parameters = {"type": "object", "properties": {}, "required": []}
            req_body = post_info.get("requestBody", {}).get("content", {}).get("application/json", {})
            schema_ref = req_body.get("schema", {})

            if "$ref" in schema_ref:
                ref_name = schema_ref["$ref"].split("/")[-1]
                resolved = schemas.get(ref_name, {})
                parameters = {
                    "type": "object",
                    "properties": resolved.get("properties", {}),
                    "required": resolved.get("required", []),
                }
            elif "properties" in schema_ref:
                parameters = schema_ref

            ollama_tools.append({
                "type": "function",
                "function": {
                    "name": full_tool_name,
                    "description": description,
                    "parameters": parameters,
                },
            })
            tool_routes[full_tool_name] = f"{base_url}/{server_name}{path}"

    return ollama_tools, tool_routes

OLLAMA_TOOLS, TOOL_ROUTES = load_mcpo_tools(CONFIG_PATH, MCPO_BASE_URL)
print(f"로드된 도구 목록: {list(TOOL_ROUTES.keys())}")

def execute_mcpo_tool(tool_name: str, arguments: dict) -> str:
    """mcpo REST API 엔드포인트를 호출하여 보기 좋게 정렬된 JSON 문자열로 반환합니다."""
    url = TOOL_ROUTES.get(tool_name)
    if not url:
        return json.dumps({"error": f"Unknown tool: {tool_name}"}, ensure_ascii=False)

    try:
        response = requests.post(url, json=arguments, timeout=15)
        response.raise_for_status()
        return json.dumps(response.json(), ensure_ascii=False, indent=2)
    except Exception as e:
        return json.dumps({"error": str(e)}, ensure_ascii=False, indent=2)

def is_korean(text: str) -> bool:
    """텍스트에 한글이 포함되어 있는지 확인합니다."""
    return bool(re.search(r"[가-힣]", text))

def extract_text(content) -> str:
    """Gradio history 데이터에서 순수 텍스트만 추출하고 도구 결과 블록을 제거합니다."""
    text = ""
    if isinstance(content, str):
        text = content
    elif isinstance(content, list):
        parts = []
        for item in content:
            if isinstance(item, str):
                parts.append(item)
            elif isinstance(item, dict) and "text" in item:
                parts.append(item["text"])
        text = "\n".join(parts)
    elif isinstance(content, dict) and "text" in content:
        text = content["text"]
    elif content is not None:
        text = str(content)

    for marker in ["\n\n---\n### 🛠️ MCP 도구 실행 결과", "\n\n---\n### 🛠️ MCP Tool Execution Results"]:
        if marker in text:
            text = text.split(marker)[0]

    return text

def chat_with_tools(message: str, history: list):
    """입력 언어(영어/한국어)에 맞춰 도구 호출 결과와 최종 답변을 출력합니다."""
    user_text = extract_text(message)
    ko_mode = is_korean(user_text)

    if ko_mode:
        sys_prompt = (
            "당신은 유용한 AI 어시스턴트입니다. 반드시 한국어로 답변하세요. "
            "필요한 경우 제공된 도구를 사용하여 정확하게 답변하세요."
        )
        labels = {
            "calling": "답변을 생성하기 위해 도구를 호출하고 있습니다...",
            "done": "도구 실행이 완료되었습니다. 최종 답변을 작성 중입니다...",
            "header": "### 🛠️ MCP 도구 실행 결과",
            "tool_name": "도구명",
            "args": "입력 인자",
            "result": "실행 결과",
            "running": "⏳ 실행 중...",
            "empty": "응답을 생성하지 못했습니다.",
            "error": "⚠️ 오류가 발생했습니다",
        }
    else:
        sys_prompt = (
            "You are a helpful AI assistant. You MUST respond in English. "
            "Use the provided tools whenever necessary to give accurate answers."
        )
        labels = {
            "calling": "Calling tools to generate your answer...",
            "done": "Tool execution completed. Writing final response...",
            "header": "### 🛠️ MCP Tool Execution Results",
            "tool_name": "Tool Name",
            "args": "Arguments",
            "result": "Result",
            "running": "⏳ Running...",
            "empty": "Failed to generate a response.",
            "error": "⚠️ An error occurred",
        }

    messages = [{"role": "system", "content": sys_prompt}]

    for msg in history:
        if isinstance(msg, dict):
            role = msg.get("role")
            text = extract_text(msg.get("content"))
            if role in ("user", "assistant") and text.strip():
                messages.append({"role": role, "content": text})
        elif isinstance(msg, (list, tuple)) and len(msg) == 2:
            user_msg, bot_msg = msg
            if user_msg:
                messages.append({"role": "user", "content": extract_text(user_msg)})
            if bot_msg:
                messages.append({"role": "assistant", "content": extract_text(bot_msg)})

    messages.append({"role": "user", "content": user_text})

    tool_logs = []

    try:
        response = ollama.chat(
            model=MODEL_NAME,
            messages=messages,
            tools=OLLAMA_TOOLS if OLLAMA_TOOLS else None,
        )

        while getattr(response.message, "tool_calls", None):
            messages.append({
                "role": "assistant",
                "content": response.message.content or "",
                "tool_calls": [
                    {
                        "function": {
                            "name": tc.function.name,
                            "arguments": tc.function.arguments,
                        }
                    }
                    for tc in response.message.tool_calls
                ],
            })

            for tool_call in response.message.tool_calls:
                fn_name = tool_call.function.name
                fn_args = tool_call.function.arguments

                current_log = (
                    f"- **{labels['tool_name']}:** `{fn_name}`\n"
                    f"- **{labels['args']}:** `{json.dumps(fn_args, ensure_ascii=False)}`\n"
                    f"- **{labels['result']}:** {labels['running']}"
                )
                yield f"{labels['calling']}\n\n---\n{labels['header']}\n" + "\n\n".join(tool_logs + [current_log])

                tool_result = execute_mcpo_tool(fn_name, fn_args)

                completed_log = (
                    f"- **{labels['tool_name']}:** `{fn_name}`\n"
                    f"- **{labels['args']}:** `{json.dumps(fn_args, ensure_ascii=False)}`\n"
                    f"- **{labels['result']}:**\n```json\n{tool_result}\n```"
                )
                tool_logs.append(completed_log)

                yield f"{labels['done']}\n\n---\n{labels['header']}\n" + "\n\n".join(tool_logs)

                messages.append({
                    "role": "tool",
                    "content": tool_result,
                })

            response = ollama.chat(
                model=MODEL_NAME,
                messages=messages,
                tools=OLLAMA_TOOLS if OLLAMA_TOOLS else None,
            )

        final_answer = response.message.content or labels["empty"]

        if tool_logs:
            final_output = (
                f"{final_answer}\n\n"
                f"---\n"
                f"{labels['header']}\n"
                + "\n\n".join(tool_logs)
            )
        else:
            final_output = final_answer

        yield final_output

    except Exception as e:
        yield f"{labels['error']}: `{str(e)}`"

CUSTOM_CSS = """
/* 페이지 전체 부드러운 스크롤 및 커스텀 슬림 스크롤바 */
html {
    scroll-behavior: smooth !important;
}
* {
    scrollbar-width: thin !important;
    scrollbar-color: rgba(139, 92, 246, 0.45) transparent !important;
}
::-webkit-scrollbar {
    width: 7px !important;
    height: 7px !important;
}
::-webkit-scrollbar-track {
    background: transparent !important;
    border-radius: 9999px !important;
}
::-webkit-scrollbar-thumb {
    background: linear-gradient(180deg, rgba(99, 102, 241, 0.45), rgba(168, 85, 247, 0.55)) !important;
    border-radius: 9999px !important;
    border: 1px solid rgba(255, 255, 255, 0.15) !important;
    transition: background 0.2s ease !important;
}
::-webkit-scrollbar-thumb:hover {
    background: linear-gradient(180deg, rgba(79, 70, 229, 0.75), rgba(147, 51, 234, 0.85)) !important;
}

/* 커스텀 헤더 디자인 */
.custom-header {
    text-align: center;
    padding: 24px 16px 18px 16px;
    margin-bottom: 10px;
    border-radius: 16px;
    background: linear-gradient(135deg, rgba(99, 102, 241, 0.10) 0%, rgba(168, 85, 247, 0.10) 50%, rgba(236, 72, 153, 0.08) 100%);
    border: 1px solid rgba(139, 92, 246, 0.25);
    box-shadow: 0 4px 20px rgba(0, 0, 0, 0.04);
}
.custom-title {
    margin: 0;
    font-size: 1.85rem;
    font-weight: 800;
    letter-spacing: -0.02em;
    background: linear-gradient(90deg, #4f46e5, #9333ea, #db2777);
    -webkit-background-clip: text;
    -webkit-text-fill-color: transparent;
    display: inline-block;
}
.custom-subtitle {
    margin: 6px 0 14px 0;
    font-size: 0.92rem;
    color: #6b7280;
    font-weight: 500;
}
.tool-badges {
    display: flex;
    flex-wrap: wrap;
    justify-content: center;
    gap: 8px;
}
.tool-badge {
    display: inline-flex;
    align-items: center;
    gap: 5px;
    padding: 4px 12px;
    font-size: 0.80rem;
    font-weight: 600;
    color: #4f46e5;
    background-color: rgba(79, 70, 229, 0.08);
    border: 1px solid rgba(79, 70, 229, 0.25);
    border-radius: 9999px;
}
.tool-badge.offline {
    color: #dc2626;
    background-color: rgba(220, 38, 38, 0.08);
    border-color: rgba(220, 38, 38, 0.25);
}

/* 채팅 영역 내부 이중 스크롤 제거 및 세로 확장 */
#smart-chatbot,
#smart-chatbot > div,
#smart-chatbot .wrapper,
#smart-chatbot .bubble-wrap,
#smart-chatbot .message-wrap {
    height: auto !important;
    min-height: 560px !important;
    max-height: none !important;
    overflow: visible !important;
    overflow-y: visible !important;
}

/* 응답 말풍선 가로 크기 고정 및 내부 코드 블록 스크롤 제거 */
.message-wrap .message.bot,
.message-row.bot-row .message {
    width: 100% !important;
    max-width: 100% !important;
    box-sizing: border-box !important;
    overflow: visible !important;
}
.message-wrap .message.bot pre,
.message-row.bot-row .message pre,
.message-wrap .message.bot code,
.message-row.bot-row .message code {
    max-width: 100% !important;
    max-height: none !important;
    overflow: visible !important;
    overflow-x: visible !important;
    overflow-y: visible !important;
    white-space: pre-wrap !important;
    word-break: break-word !important;
    overflow-wrap: anywhere !important;
}
"""

if TOOL_ROUTES:
    badges_html = "".join(
        f'<span class="tool-badge">⚡ {tool_name}</span>' for tool_name in TOOL_ROUTES.keys()
    )
else:
    badges_html = '<span class="tool-badge offline">⚠️ 연결된 MCP 도구 없음 (mcpo 서버 확인 필요)</span>'

HEADER_HTML = f"""
<div class="custom-header">
    <h1 class="custom-title">✨ Llama 3.2 × MCP Smart Agent</h1>
    <p class="custom-subtitle">Ollama 로컬 AI와 MCPO 실시간 도구 호출이 결합된 지능형 어시스턴트</p>
    <div class="tool-badges">
        {badges_html}
    </div>
</div>
"""

with gr.Blocks(title="Llama 3.2 × MCP Smart Agent") as demo:
    gr.HTML(HEADER_HTML)
    chatbot = gr.Chatbot(
        elem_id="smart-chatbot",
        show_label=False,
        render_markdown=True,
    )
    gr.ChatInterface(
        fn=chat_with_tools,
        chatbot=chatbot,
        fill_height=False,
    )

if __name__ == "__main__":
    demo.launch(css=CUSTOM_CSS)
