import os
import json
import time
import base64
from io import BytesIO
from typing import List, Dict, Tuple, Optional, Any

import requests
import gradio as gr
from PIL import Image
import PyPDF2

# 기본 설정 및 디렉토리
OLLAMA_BASE_URL = "http://localhost:11434"
HISTORY_DIR = "./chat_histories"
MCPO_CONFIG_FILE = "./mcpo_servers.json"
os.makedirs(HISTORY_DIR, exist_ok=True)


# ==========================================
# 1. MCPO (MCP-to-OpenAPI Proxy) 다중 연결 관리
# ==========================================

def load_mcpo_servers() -> List[Dict[str, Any]]:
    """저장된 다중 MCPO 서버 설정 목록을 불러옵니다."""
    if os.path.exists(MCPO_CONFIG_FILE):
        try:
            with open(MCPO_CONFIG_FILE, "r", encoding="utf-8") as f:
                data = json.load(f)
                if isinstance(data, list):
                    return data
        except Exception as e:
            print(f"MCPO 설정 로드 오류: {e}")
    return []


def save_mcpo_servers(servers: List[Dict[str, Any]]) -> None:
    """MCPO 서버 목록을 JSON 파일에 영구 저장합니다."""
    with open(MCPO_CONFIG_FILE, "w", encoding="utf-8") as f:
        json.dump(servers, f, ensure_ascii=False, indent=2)


def discover_mcpo_tools(servers: List[Dict[str, Any]]) -> Tuple[List[Dict[str, Any]], Dict[str, Dict[str, Any]], List[str]]:
    """
    활성화된 모든 MCPO 서버의 /openapi.json 명세를 조회하여
    Ollama Function Calling(tools) 규격으로 자동 변환합니다.
    """
    ollama_tools: List[Dict[str, Any]] = []
    tool_routing_map: Dict[str, Dict[str, Any]] = {}
    status_logs: List[str] = []

    for srv in servers:
        if not srv.get("enabled", True):
            continue

        srv_name = srv.get("name", "unnamed").strip()
        base_url = srv.get("url", "").rstrip("/")
        api_key = srv.get("api_key", "").strip()

        if not base_url:
            continue

        headers = {}
        if api_key:
            headers["Authorization"] = f"Bearer {api_key}"

        try:
            spec_url = f"{base_url}/openapi.json"
            resp = requests.get(spec_url, headers=headers, timeout=5)
            resp.raise_for_status()
            spec = resp.json()

            paths = spec.get("paths", {})
            tool_count = 0

            for path, methods in paths.items():
                for http_method, op in methods.items():
                    if http_method.lower() not in ["post", "get"]:
                        continue

                    # 고유한 도구 이름 생성 (서버명__엔드포인트)
                    clean_path = path.strip("/").replace("/", "_").replace("-", "_")
                    if not clean_path:
                        clean_path = "root"
                    unique_tool_name = f"{srv_name}__{clean_path}"

                    description = op.get("summary") or op.get("description") or f"{srv_name}의 {path} 도구 실행"

                    # OpenAPI requestBody 또는 query parameters에서 JSON Schema 추출
                    parameters_schema: Dict[str, Any] = {
                        "type": "object",
                        "properties": {},
                        "required": [],
                    }

                    if http_method.lower() == "post":
                        req_body = op.get("requestBody", {})
                        content = req_body.get("content", {})
                        json_media = content.get("application/json", {})
                        schema = json_media.get("schema", {})

                        # $ref 참조 해석 (components/schemas)
                        if "$ref" in schema:
                            ref_path = schema["$ref"].replace("#/", "").split("/")
                            resolved = spec
                            for part in ref_path:
                                resolved = resolved.get(part, {})
                            schema = resolved

                        if schema.get("type") == "object":
                            parameters_schema["properties"] = schema.get("properties", {})
                            parameters_schema["required"] = schema.get("required", [])
                    else:
                        # GET 쿼리 파라미터 처리
                        for param in op.get("parameters", []):
                            if param.get("in") == "query":
                                p_name = param.get("name")
                                p_schema = param.get("schema", {"type": "string"})
                                parameters_schema["properties"][p_name] = {
                                    "type": p_schema.get("type", "string"),
                                    "description": param.get("description", ""),
                                }
                                if param.get("required", False):
                                    parameters_schema["required"].append(p_name)

                    ollama_tools.append({
                        "type": "function",
                        "function": {
                            "name": unique_tool_name,
                            "description": f"[{srv_name}] {description}",
                            "parameters": parameters_schema,
                        },
                    })

                    tool_routing_map[unique_tool_name] = {
                        "server_name": srv_name,
                        "base_url": base_url,
                        "path": path,
                        "method": http_method.lower(),
                        "api_key": api_key,
                    }
                    tool_count += 1

            status_logs.append(f"✅ [{srv_name}] ({base_url}) - 도구 {tool_count}개 연결됨")

        except Exception as e:
            status_logs.append(f"❌ [{srv_name}] ({base_url}) - 연결 실패: {str(e)}")

    return ollama_tools, tool_routing_map, status_logs


def execute_mcpo_tool(tool_name: str, arguments: Any, routing_map: Dict[str, Dict[str, Any]]) -> str:
    """모델이 호출한 MCPO 도구를 실제 HTTP REST API 요청으로 실행하고 결과를 반환합니다."""
    if tool_name not in routing_map:
        return json.dumps({"error": f"등록되지 않은 도구입니다: {tool_name}"}, ensure_ascii=False)

    route = routing_map[tool_name]
    url = f"{route['base_url']}{route['path']}"
    headers = {"Content-Type": "application/json"}
    if route.get("api_key"):
        headers["Authorization"] = f"Bearer {route['api_key']}"

    if isinstance(arguments, str):
        try:
            arguments = json.loads(arguments)
        except Exception:
            arguments = {}

    try:
        if route["method"] == "post":
            resp = requests.post(url, json=arguments or {}, headers=headers, timeout=30)
        else:
            resp = requests.get(url, params=arguments or {}, headers=headers, timeout=30)

        resp.raise_for_status()
        try:
            return json.dumps(resp.json(), ensure_ascii=False)
        except Exception:
            return resp.text
    except Exception as e:
        return json.dumps({"error": f"MCPO 도구 실행 오류 ({tool_name}): {str(e)}"}, ensure_ascii=False)


# ==========================================
# 2. 유틸리티 및 Ollama API 보조 함수
# ==========================================

def get_ollama_models() -> List[str]:
    """로컬 Ollama에 설치된 모델 목록을 가져옵니다."""
    try:
        response = requests.get(f"{OLLAMA_BASE_URL}/api/tags", timeout=5)
        if response.status_code == 200:
            models = [m["name"] for m in response.json().get("models", [])]
            return models if models else ["모델 없음 (ollama pull 필요)"]
    except Exception as e:
        print(f"Ollama 연결 오류: {e}")
    return ["Ollama 서버 연결 실패"]


def encode_image_to_base64(image_path: str) -> str:
    """이미지 파일을 Base64 문자열로 인코딩합니다 (비전 모델용)."""
    with Image.open(image_path) as img:
        buffered = BytesIO()
        img.convert("RGB").save(buffered, format="JPEG")
        return base64.b64encode(buffered.getvalue()).decode("utf-8")


def extract_text_from_file(file_path: str) -> str:
    """업로드된 TXT, MD, PDF 파일에서 텍스트를 추출합니다 (간이 RAG용)."""
    if not file_path:
        return ""
    ext = os.path.splitext(file_path)[1].lower()
    text = ""
    try:
        if ext == ".pdf":
            with open(file_path, "rb") as f:
                reader = PyPDF2.PdfReader(f)
                for page in reader.pages:
                    page_text = page.extract_text()
                    if page_text:
                        text += page_text + "\n"
        elif ext in [".txt", ".md", ".csv", ".py", ".json"]:
            with open(file_path, "r", encoding="utf-8") as f:
                text = f.read()
    except Exception as e:
        text = f"[파일 읽기 오류: {str(e)}]"
    return text.strip()


def get_saved_sessions() -> List[str]:
    """저장된 대화 세션 파일 목록을 반환합니다."""
    files = [f for f in os.listdir(HISTORY_DIR) if f.endswith(".json")]
    files.sort(reverse=True)
    return files


def normalize_history_to_messages(raw_history: Any) -> List[Dict[str, str]]:
    """구버전 튜플 형식이나 비표준 데이터를 Gradio messages 포맷으로 안전하게 변환합니다."""
    if not raw_history:
        return []
    normalized: List[Dict[str, str]] = []
    for item in raw_history:
        if isinstance(item, dict) and "role" in item and "content" in item:
            normalized.append({"role": str(item["role"]), "content": str(item["content"])})
        elif isinstance(item, (list, tuple)) and len(item) == 2:
            user_msg, bot_msg = item
            if user_msg:
                normalized.append({"role": "user", "content": str(user_msg)})
            if bot_msg:
                normalized.append({"role": "assistant", "content": str(bot_msg)})
    return normalized


# ==========================================
# 3. 채팅, 스트리밍 및 다중 MCPO 에이전트 루프
# ==========================================

def chat_stream(
    user_message: str,
    image_path: Optional[str],
    doc_path: Optional[str],
    history: List[Dict[str, str]],
    model_name: str,
    system_prompt: str,
    temperature: float,
    top_p: float,
    max_tokens: int,
    use_mcpo: bool,
    mcpo_servers: List[Dict[str, Any]],
):
    """Ollama API로 요청을 보내며, 활성화된 여러 MCPO 서버의 도구를 자동 호출(Tool Calling)합니다."""
    history = normalize_history_to_messages(history)

    if not user_message and not image_path:
        yield history, ""
        return

    if "연결 실패" in model_name or "모델 없음" in model_name:
        history.append({"role": "user", "content": user_message or "[이미지]"})
        history.append({
            "role": "assistant",
            "content": "⚠️ Ollama 서버가 실행 중인지, 모델이 설치되어 있는지 확인해주세요."
        })
        yield history, ""
        return

    # 1) 문서(RAG) 컨텍스트 결합
    doc_context = extract_text_from_file(doc_path) if doc_path else ""
    final_prompt = user_message or "이 이미지를 분석해주세요."
    if doc_context:
        final_prompt = (
            f"다음 참고 문서의 내용을 바탕으로 사용자의 질문에 답변하세요.\n\n"
            f"--- [참고 문서 시작] ---\n{doc_context[:8000]}\n--- [참고 문서 끝] ---\n\n"
            f"질문: {final_prompt}"
        )

    # 2) Ollama API 메시지 구성
    api_messages: List[Dict[str, Any]] = []
    if system_prompt.strip():
        api_messages.append({"role": "system", "content": system_prompt.strip()})

    for msg in history:
        if msg.get("role") in ["user", "assistant"] and msg.get("content"):
            api_messages.append({"role": msg["role"], "content": msg["content"]})

    current_user_obj: Dict[str, Any] = {"role": "user", "content": final_prompt}
    if image_path:
        current_user_obj["images"] = [encode_image_to_base64(image_path)]
    api_messages.append(current_user_obj)

    # 3) 화면 표시용 메시지 추가
    display_user_msg = user_message or ""
    if image_path:
        display_user_msg = f"🖼️ [이미지 첨부됨]\n{display_user_msg}".strip()
    if doc_path:
        display_user_msg = f"📄 [{os.path.basename(doc_path)}]\n{display_user_msg}".strip()

    history.append({"role": "user", "content": display_user_msg})
    history.append({"role": "assistant", "content": ""})
    yield history, ""

    # 4) 다중 MCPO 도구 탐색
    ollama_tools: List[Dict[str, Any]] = []
    routing_map: Dict[str, Dict[str, Any]] = {}
    if use_mcpo and mcpo_servers:
        ollama_tools, routing_map, _ = discover_mcpo_tools(mcpo_servers)

    # 5) Ollama 스트리밍 및 다중 도구 호출(Agent Loop)
    max_tool_turns = 5
    tool_trace_log = ""

    try:
        for _ in range(max_tool_turns):
            payload: Dict[str, Any] = {
                "model": model_name,
                "messages": api_messages,
                "stream": True,
                "options": {
                    "temperature": temperature,
                    "top_p": top_p,
                    "num_predict": max_tokens,
                },
            }
            if ollama_tools:
                payload["tools"] = ollama_tools

            response = requests.post(
                f"{OLLAMA_BASE_URL}/api/chat", json=payload, stream=True, timeout=120
            )
            response.raise_for_status()

            partial_text = ""
            collected_tool_calls: List[Dict[str, Any]] = []

            for line in response.iter_lines():
                if not line:
                    continue
                chunk = json.loads(line.decode("utf-8"))
                msg_chunk = chunk.get("message", {})

                # 텍스트 토큰 스트리밍
                token = msg_chunk.get("content", "")
                if token:
                    partial_text += token
                    history[-1]["content"] = tool_trace_log + partial_text
                    yield history, ""

                # 도구 호출(tool_calls) 감지
                if msg_chunk.get("tool_calls"):
                    collected_tool_calls.extend(msg_chunk["tool_calls"])

                if chunk.get("done", False):
                    break

            # 도구 호출이 없으면 최종 답변 완료
            if not collected_tool_calls:
                break

            # 도구 호출이 발생한 경우: assistant 메시지와 tool 실행 결과를 대화 컨텍스트에 추가 후 재질의
            api_messages.append({
                "role": "assistant",
                "content": partial_text,
                "tool_calls": collected_tool_calls,
            })

            for tc in collected_tool_calls:
                fn_info = tc.get("function", {})
                t_name = fn_info.get("name", "")
                t_args = fn_info.get("arguments", {})

                tool_trace_log += f"\n> 🛠️ **MCPO 도구 실행:** `{t_name}`\n"
                history[-1]["content"] = tool_trace_log + "_결과를 가져오는 중..._"
                yield history, ""

                tool_result = execute_mcpo_tool(t_name, t_args, routing_map)
                preview = tool_result[:200] + ("..." if len(tool_result) > 200 else "")
                tool_trace_log += f"> 📦 **응답 요약:** `{preview}`\n\n"
                history[-1]["content"] = tool_trace_log
                yield history, ""

                api_messages.append({
                    "role": "tool",
                    "content": tool_result,
                })

    except Exception as e:
        error_msg = str(e)
        if "does not support tools" in error_msg:
            history[-1]["content"] = (
                f"❌ 선택한 모델(`{model_name}`)은 Tool Calling(MCPO)을 지원하지 않습니다.\n"
                f"`llama3.1`, `llama3.2`, `qwen2.5`, `mistral` 등 도구 호출 지원 모델을 선택하거나 MCPO 스위치를 꺼주세요."
            )
        else:
            history[-1]["content"] = f"❌ API 요청 중 오류 발생: {error_msg}"
        yield history, ""


# ==========================================
# 4. 세션 및 MCPO UI 핸들러 함수
# ==========================================

def save_chat_session(history: List[Dict[str, str]], model_name: str):
    history = normalize_history_to_messages(history)
    if not history:
        return gr.update(), "저장할 대화 내용이 없습니다."
    timestamp = time.strftime("%Y%m%d_%H%M%S")
    safe_model = model_name.replace(":", "_").replace("/", "_")
    filename = f"chat_{timestamp}_{safe_model}.json"
    filepath = os.path.join(HISTORY_DIR, filename)
    with open(filepath, "w", encoding="utf-8") as f:
        json.dump(history, f, ensure_ascii=False, indent=2)
    return gr.update(choices=get_saved_sessions(), value=filename), f"✅ 저장 완료: {filename}"


def load_chat_session(filename: str):
    if not filename:
        return [], "불러올 파일을 선택하세요."
    filepath = os.path.join(HISTORY_DIR, filename)
    if os.path.exists(filepath):
        with open(filepath, "r", encoding="utf-8") as f:
            raw_data = json.load(f)
        history = normalize_history_to_messages(raw_data)
        return history, f"📂 불러오기 완료: {filename}"
    return [], "파일을 찾을 수 없습니다."


def regenerate_last(
    history: List[Dict[str, str]],
    model_name: str,
    system_prompt: str,
    temperature: float,
    top_p: float,
    max_tokens: int,
    use_mcpo: bool,
    mcpo_servers: List[Dict[str, Any]],
):
    history = normalize_history_to_messages(history)
    if not history:
        yield history
        return

    if history[-1]["role"] == "assistant":
        history.pop()
    if not history or history[-1]["role"] != "user":
        yield history
        return

    last_user_msg = history.pop()["content"]
    for updated_hist, _ in chat_stream(
        last_user_msg, None, None, history, model_name, system_prompt,
        temperature, top_p, max_tokens, use_mcpo, mcpo_servers
    ):
        yield updated_hist


def format_mcpo_table(servers: List[Dict[str, Any]]) -> List[List[Any]]:
    """Dataframe 표시용 2차원 리스트 변환"""
    rows = []
    for s in servers:
        rows.append([
            bool(s.get("enabled", True)),
            s.get("name", ""),
            s.get("url", ""),
            "****" if s.get("api_key") else "(없음)",
        ])
    return rows


def add_mcpo_server(
    name: str,
    url: str,
    api_key: str,
    servers: List[Dict[str, Any]],
):
    name = (name or "").strip()
    url = (url or "").strip().rstrip("/")
    api_key = (api_key or "").strip()

    if not name or not url:
        return servers, format_mcpo_table(servers), gr.update(), "⚠️ 서버 이름과 URL을 모두 입력하세요."

    # 동일 이름이 있으면 덮어쓰기, 없으면 추가
    updated = [s for s in servers if s.get("name") != name]
    updated.append({
        "enabled": True,
        "name": name,
        "url": url,
        "api_key": api_key,
    })
    save_mcpo_servers(updated)
    choices = [s["name"] for s in updated]
    return (
        updated,
        format_mcpo_table(updated),
        gr.update(choices=choices, value=name),
        f"✅ MCPO 서버 '{name}' 추가 완료",
    )


def remove_mcpo_server(selected_name: str, servers: List[Dict[str, Any]]):
    if not selected_name:
        return servers, format_mcpo_table(servers), gr.update(), "삭제할 서버를 선택하세요."
    updated = [s for s in servers if s.get("name") != selected_name]
    save_mcpo_servers(updated)
    choices = [s["name"] for s in updated]
    new_val = choices[0] if choices else None
    return (
        updated,
        format_mcpo_table(updated),
        gr.update(choices=choices, value=new_val),
        f"🗑️ MCPO 서버 '{selected_name}' 삭제 완료",
    )


def toggle_mcpo_server(selected_name: str, servers: List[Dict[str, Any]]):
    if not selected_name:
        return servers, format_mcpo_table(servers), "상태를 변경할 서버를 선택하세요."
    for s in servers:
        if s.get("name") == selected_name:
            s["enabled"] = not s.get("enabled", True)
            state_str = "활성화" if s["enabled"] else "비활성화"
            save_mcpo_servers(servers)
            return servers, format_mcpo_table(servers), f"🔄 '{selected_name}' 서버 {state_str}됨"
    return servers, format_mcpo_table(servers), "서버를 찾을 수 없습니다."


def test_all_mcpo_connections(servers: List[Dict[str, Any]]) -> str:
    if not servers:
        return "등록된 MCPO 서버가 없습니다."
    tools, _, logs = discover_mcpo_tools(servers)
    summary = f"총 {len(tools)}개의 MCP 도구가 활성화되었습니다.\n" + "\n".join(logs)
    return summary


# ==========================================
# 5. Gradio WebUI 레이아웃 구성 (Python 3.9 + 최신 Gradio 호환)
# ==========================================

custom_css = """
#chatbot { height: 68vh !important; overflow-y: auto; }
"""

initial_models = get_ollama_models()
initial_mcpo_servers = load_mcpo_servers()

with gr.Blocks(title="Local Ollama Open-WebUI + Multi-MCPO") as demo:
    mcpo_state = gr.State(value=initial_mcpo_servers)

    gr.Markdown("## 🦙 Local Ollama Open-WebUI (Multi-MCPO & Gradio Edition)")

    with gr.Row():
        # [왼쪽 사이드바] 모델, 다중 MCPO 설정, 파라미터, 세션 관리
        with gr.Column(scale=1, min_width=320):
            with gr.Group():
                gr.Markdown("### 🤖 모델 선택")
                with gr.Row():
                    model_dropdown = gr.Dropdown(
                        choices=initial_models,
                        value=initial_models[0] if initial_models else None,
                        label="설치된 Ollama 모델",
                        scale=4,
                    )
                    refresh_btn = gr.Button("🔄", scale=1)

            with gr.Accordion("🔌 다중 MCPO 서버 연결 (MCP Tools)", open=True):
                use_mcpo_checkbox = gr.Checkbox(
                    label="MCPO 도구 호출(Tool Calling) 활성화",
                    value=True,
                )
                mcpo_name_input = gr.Textbox(
                    label="서버 별칭 (영문/숫자 권장)",
                    placeholder="예: time_server, filesystem, search",
                )
                mcpo_url_input = gr.Textbox(
                    label="MCPO 엔드포인트 URL",
                    placeholder="예: http://localhost:8000",
                )
                mcpo_key_input = gr.Textbox(
                    label="API Key (선택사항)",
                    placeholder="mcpo --api-key 값 입력",
                    type="password",
                )
                add_mcpo_btn = gr.Button("➕ MCPO 서버 추가 / 업데이트", variant="primary")

                mcpo_table = gr.Dataframe(
                    headers=["활성", "이름", "URL", "API Key"],
                    datatype=["bool", "str", "str", "str"],
                    value=format_mcpo_table(initial_mcpo_servers),
                    interactive=False,
                    label="연결된 MCPO 서버 목록",
                )

                with gr.Row():
                    mcpo_select_dropdown = gr.Dropdown(
                        choices=[s["name"] for s in initial_mcpo_servers],
                        value=initial_mcpo_servers[0]["name"] if initial_mcpo_servers else None,
                        label="대상 서버 선택",
                        scale=2,
                    )
                    toggle_mcpo_btn = gr.Button("⏯️ 활성 전환", scale=1)
                    del_mcpo_btn = gr.Button("🗑️ 삭제", scale=1)

                test_mcpo_btn = gr.Button("🔍 전체 MCPO 연결 및 도구 스캔")
                mcpo_status_box = gr.Textbox(
                    label="MCPO 연결 및 도구 상태",
                    interactive=False,
                    lines=3,
                )

            with gr.Accordion("⚙️ 시스템 프롬프트 & 파라미터", open=False):
                system_prompt_input = gr.Textbox(
                    label="System Prompt",
                    placeholder="예: 당신은 친절하고 유능한 AI 어시스턴트입니다.",
                    lines=3,
                    value="당신은 도움이 되는 AI 어시스턴트입니다. 필요한 경우 연결된 도구를 적극 활용해 한국어로 명확하게 답변하세요.",
                )
                temperature_slider = gr.Slider(
                    minimum=0.0, maximum=2.0, value=0.7, step=0.1, label="Temperature"
                )
                top_p_slider = gr.Slider(
                    minimum=0.1, maximum=1.0, value=0.9, step=0.05, label="Top P"
                )
                max_tokens_slider = gr.Slider(
                    minimum=128, maximum=8192, value=2048, step=128, label="Max Tokens"
                )

            with gr.Accordion("💾 대화 기록 관리", open=False):
                new_chat_btn = gr.Button("➕ 새 대화 시작", variant="primary")
                save_btn = gr.Button("💾 현재 대화 저장")
                session_dropdown = gr.Dropdown(
                    choices=get_saved_sessions(), label="저장된 대화 불러오기"
                )
                load_btn = gr.Button("📂 선택한 대화 열기")
                status_text = gr.Textbox(label="세션 알림", interactive=False, lines=1)

        # [오른쪽 메인 영역] 채팅창 및 멀티모달/문서 입력
        with gr.Column(scale=3):
            chatbot = gr.Chatbot(
                elem_id="chatbot",
                label="대화창",
                value=[],
            )

            with gr.Accordion("📎 파일 및 이미지 첨부 (RAG / Vision)", open=False):
                with gr.Row():
                    image_input = gr.Image(
                        type="filepath", label="이미지 업로드 (비전 모델용)"
                    )
                    doc_input = gr.File(
                        type="filepath",
                        label="문서 업로드 (.pdf, .txt, .md, .py, .csv)",
                        file_types=[".pdf", ".txt", ".md", ".py", ".csv"],
                    )

            with gr.Row():
                msg_input = gr.Textbox(
                    placeholder="메시지를 입력하세요... (Enter로 전송, Shift+Enter로 줄바꿈)",
                    show_label=False,
                    scale=8,
                    lines=2,
                )
                send_btn = gr.Button("전송 🚀", variant="primary", scale=1)

            with gr.Row():
                regen_btn = gr.Button("🔄 마지막 답변 재생성")
                clear_attach_btn = gr.Button("🧹 첨부파일 비우기")

    # ==========================================
    # 6. 이벤트 바인딩
    # ==========================================

    refresh_btn.click(
        fn=lambda: gr.update(choices=get_ollama_models()),
        outputs=model_dropdown,
    )

    # MCPO 서버 관리 이벤트
    add_mcpo_btn.click(
        fn=add_mcpo_server,
        inputs=[mcpo_name_input, mcpo_url_input, mcpo_key_input, mcpo_state],
        outputs=[mcpo_state, mcpo_table, mcpo_select_dropdown, mcpo_status_box],
    )

    toggle_mcpo_btn.click(
        fn=toggle_mcpo_server,
        inputs=[mcpo_select_dropdown, mcpo_state],
        outputs=[mcpo_state, mcpo_table, mcpo_status_box],
    )

    del_mcpo_btn.click(
        fn=remove_mcpo_server,
        inputs=[mcpo_select_dropdown, mcpo_state],
        outputs=[mcpo_state, mcpo_table, mcpo_select_dropdown, mcpo_status_box],
    )

    test_mcpo_btn.click(
        fn=test_all_mcpo_connections,
        inputs=[mcpo_state],
        outputs=[mcpo_status_box],
    )

    # 채팅 전송 이벤트
    submit_kwargs = dict(
        fn=chat_stream,
        inputs=[
            msg_input,
            image_input,
            doc_input,
            chatbot,
            model_dropdown,
            system_prompt_input,
            temperature_slider,
            top_p_slider,
            max_tokens_slider,
            use_mcpo_checkbox,
            mcpo_state,
        ],
        outputs=[chatbot, msg_input],
    )
    send_btn.click(**submit_kwargs)
    msg_input.submit(**submit_kwargs)

    # 마지막 답변 재생성
    regen_btn.click(
        fn=regenerate_last,
        inputs=[
            chatbot,
            model_dropdown,
            system_prompt_input,
            temperature_slider,
            top_p_slider,
            max_tokens_slider,
            use_mcpo_checkbox,
            mcpo_state,
        ],
        outputs=[chatbot],
    )

    # 첨부파일 및 대화 세션 관리
    clear_attach_btn.click(fn=lambda: (None, None), outputs=[image_input, doc_input])

    new_chat_btn.click(
        fn=lambda: ([], None, None, "새 대화가 시작되었습니다."),
        outputs=[chatbot, image_input, doc_input, status_text],
    )

    save_btn.click(
        fn=save_chat_session,
        inputs=[chatbot, model_dropdown],
        outputs=[session_dropdown, status_text],
    )

    load_btn.click(
        fn=load_chat_session,
        inputs=[session_dropdown],
        outputs=[chatbot, status_text],
    )

if __name__ == "__main__":
    demo.queue().launch(
        server_name="0.0.0.0",
        server_port=7860,
        share=False,
        css=custom_css,
    )
