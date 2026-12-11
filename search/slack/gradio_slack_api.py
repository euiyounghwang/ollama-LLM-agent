import os
import json
import time
import uuid
import threading
from datetime import datetime
from typing import Dict, List, Any, Optional

import gradio as gr
from fastapi import FastAPI, HTTPException
from pydantic import BaseModel
import uvicorn

# ==========================================
# 1. 인메모리 데이터 저장소 (Thread-Safe)
# ==========================================
STATUS_BADGE_MAP = {
    "normal": "✅ [NORMAL]",
    "ok": "✅ [NORMAL]",
    "info": "ℹ️ [INFO]",
    "warning": "⚠️ [WARNING]",
    "warn": "⚠️ [WARNING]",
    "error": "🚨 [ERROR]",
    "critical": "🔥 [CRITICAL]",
}

class ChatStore:
    def __init__(self):
        self.lock = threading.Lock()
        self.channels: Dict[str, List[Dict[str, Any]]] = {
            "general": [
                {
                    "id": str(uuid.uuid4()),
                    "sender": "System",
                    "text": "Welcome! You have joined the #general public channel.",
                    "timestamp": datetime.now().strftime("%H:%M:%S"),
                    "level": None,
                    "reactions": {"👍": 1}
                }
            ],
            "announcements": [
                {
                    "id": str(uuid.uuid4()),
                    "sender": "Admin",
                    "text": "External systems can send messages with status levels (normal, warning, error) via Webhook API (/api/webhook/message).",
                    "timestamp": datetime.now().strftime("%H:%M:%S"),
                    "level": "normal",
                    "reactions": {}
                }
            ],
            "dev-alerts": [
                {
                    "id": str(uuid.uuid4()),
                    "sender": "Monitoring-Bot",
                    "text": "All microservices health checks passed.",
                    "timestamp": datetime.now().strftime("%H:%M:%S"),
                    "level": "normal",
                    "reactions": {}
                }
            ],
            "random": []
        }
        # 사용자 세션별 상태 관리:
        # {session_id: {"nickname": str, "last_read": {channel: int}, "last_seen": float}}
        self.users: Dict[str, Dict[str, Any]] = {}

    def register_or_update_user(self, session_id: str, nickname: str) -> str:
        clean_nick = nickname.strip() or f"Guest_{session_id[:4]}"
        now = time.time()
        with self.lock:
            if session_id not in self.users:
                self.users[session_id] = {
                    "nickname": clean_nick,
                    "last_read": {ch: len(msgs) for ch, msgs in self.channels.items()},
                    "last_seen": now
                }
            else:
                self.users[session_id]["nickname"] = clean_nick
                self.users[session_id]["last_seen"] = now
        return clean_nick

    def heartbeat(self, session_id: str):
        with self.lock:
            if session_id in self.users:
                self.users[session_id]["last_seen"] = time.time()

    def get_active_users(self, timeout_sec: float = 10.0) -> List[str]:
        now = time.time()
        with self.lock:
            active = []
            for info in self.users.values():
                if now - info.get("last_seen", 0) <= timeout_sec:
                    active.append(info["nickname"])
            return sorted(list(set(active)))

    def get_nickname(self, session_id: str) -> str:
        with self.lock:
            if session_id in self.users:
                return self.users[session_id]["nickname"]
            return ""

    def create_channel(self, channel_name: str) -> tuple[bool, str]:
        ch = channel_name.strip().lstrip("#").lower().replace(" ", "-")
        if not ch:
            return False, "Please enter a channel name."
        with self.lock:
            if ch in self.channels:
                return False, f"Channel already exists: #{ch}"
            self.channels[ch] = [
                {
                    "id": str(uuid.uuid4()),
                    "sender": "System",
                    "text": f"Channel #{ch} has been created.",
                    "timestamp": datetime.now().strftime("%H:%M:%S"),
                    "level": None,
                    "reactions": {}
                }
            ]
            for u in self.users.values():
                u["last_read"][ch] = 0
        return True, ch

    def add_message(self, channel: str, sender: str, text: str, level: Optional[str] = None) -> bool:
        if not text.strip():
            return False
        normalized_level = level.strip().lower() if level else None
        with self.lock:
            if channel not in self.channels:
                return False
            msg = {
                "id": str(uuid.uuid4()),
                "sender": sender,
                "text": text.strip(),
                "timestamp": datetime.now().strftime("%H:%M:%S"),
                "level": normalized_level,
                "reactions": {}
            }
            self.channels[channel].append(msg)
        return True

    def mark_channel_read(self, session_id: str, channel: str):
        with self.lock:
            if session_id in self.users and channel in self.channels:
                self.users[session_id]["last_read"][channel] = len(self.channels[channel])

    def get_unread_summary(self, session_id: str) -> Dict[str, int]:
        with self.lock:
            user_info = self.users.get(session_id)
            summary: Dict[str, int] = {}
            for ch, msgs in self.channels.items():
                total = len(msgs)
                last_read = user_info["last_read"].get(ch, total) if user_info else total
                unread = max(0, total - last_read)
                if unread > 0:
                    summary[ch] = unread
            return summary

    def get_channel_list_with_unread(self, session_id: str) -> List[str]:
        with self.lock:
            user_info = self.users.get(session_id)
            result = []
            for ch, msgs in self.channels.items():
                total = len(msgs)
                last_read = user_info["last_read"].get(ch, total) if user_info else total
                unread = max(0, total - last_read)
                if unread > 0:
                    result.append(f"# {ch}  🔔 NEW ({unread})")
                else:
                    result.append(f"# {ch}")
            return result

    def get_messages(self, channel: str) -> List[Dict[str, Any]]:
        with self.lock:
            return list(self.channels.get(channel, []))


store = ChatStore()

# ==========================================
# 2. 외부 메시지 수신용 FastAPI 엔드포인트
# ==========================================
app = FastAPI(title="Team Slack Messenger & Webhook API")

class WebhookMessage(BaseModel):
    channel: str
    sender: str = "ExternalBot"
    level: str = "normal"  # "normal" | "warning" | "error"
    message: str

@app.post("/api/webhook/message")
async def receive_external_message(payload: WebhookMessage):
    """
    외부 시스템에서 특정 채널로 상태(normal, warning, error) 아이콘과 함께 메시지를 전송하는 REST API
    """
    target_channel = payload.channel.strip().lstrip("#")
    level_key = payload.level.strip().lower() if payload.level else "normal"
    if level_key not in STATUS_BADGE_MAP:
        raise HTTPException(
            status_code=400,
            detail=f"Invalid level '{payload.level}'. Allowed values: normal, warning, error"
        )

    success = store.add_message(target_channel, payload.sender, payload.message, level=level_key)
    if not success:
        raise HTTPException(
            status_code=404,
            detail=f"Channel '#{target_channel}' not found or message is empty."
        )
    return {
        "status": "ok",
        "channel": target_channel,
        "sender": payload.sender,
        "level": level_key,
        "icon": STATUS_BADGE_MAP[level_key],
        "message": payload.message
    }

@app.get("/api/channels")
async def list_channels():
    with store.lock:
        return {"channels": list(store.channels.keys())}


# ==========================================
# 3. Gradio UI 렌더링 및 이벤트 핸들러 (v4 기반 + 컬러 스크롤바 & 뷰포트 맞춤)
# ==========================================
CUSTOM_CSS = """
/* 브라우저 뷰포트 높이에 딱 맞춘 전체 레이아웃 */
html, body {
    height: 100%;
    margin: 0;
    padding: 0;
}
.gradio-container {
    max-width: 100% !important;
    min-height: 100vh !important;
    padding: 12px 18px !important;
    box-sizing: border-box !important;
}

/* 컬러 그라데이션 커스텀 스크롤바 */
* {
    scrollbar-width: thin;
    scrollbar-color: #7C3AED #F3E8FF;
}
*::-webkit-scrollbar {
    width: 9px;
    height: 9px;
}
*::-webkit-scrollbar-track {
    background: #F5F0F6;
    border-radius: 10px;
}
*::-webkit-scrollbar-thumb {
    background: linear-gradient(180deg, #611F69 0%, #9333EA 50%, #EC4899 100%);
    border-radius: 10px;
    border: 2px solid #F5F0F6;
}
*::-webkit-scrollbar-thumb:hover {
    background: linear-gradient(180deg, #4A154B 0%, #7E22CE 50%, #DB2777 100%);
}

/* 상단 헤더 */
.slack-header {
    background: #3F0E40;
    color: white;
    padding: 10px 18px;
    border-radius: 8px;
    margin-bottom: 8px;
}
.slack-header h3 {
    color: #FFFFFF !important;
    margin: 0 !important;
}

/* 좌측 사이드바: 화면 높이에 맞춰 내부 스크롤 */
.sidebar-box {
    background: #F8F5F8;
    border: 1px solid #E2D8E2;
    border-radius: 8px;
    padding: 12px;
    height: calc(100vh - 135px);
    min-height: 520px;
    overflow-y: auto;
}
.online-users-box {
    background: #FFFFFF;
    border: 1px solid #E5DCE5;
    border-radius: 6px;
    padding: 8px 10px;
    margin-top: 6px;
    margin-bottom: 6px;
    max-height: 135px;
    overflow-y: auto;
}

/* 상단 실시간 새 알림 요약 배너 */
.alert-banner-box {
    background: #FFF4E5;
    border: 1px solid #FFA726;
    color: #B25000;
    border-radius: 6px;
    padding: 7px 12px;
    margin-bottom: 8px;
    font-weight: 500;
}
.no-alert-banner-box {
    background: #F4F6F8;
    border: 1px solid #E0E4E8;
    color: #555555;
    border-radius: 6px;
    padding: 6px 12px;
    margin-bottom: 8px;
}

/* 우측 메인 채팅 영역: 화면 높이에 맞춤 */
.chat-area {
    border: 1px solid #E0E0E0;
    border-radius: 8px;
    padding: 10px 12px;
    background: #FFFFFF;
    height: calc(100vh - 135px);
    min-height: 520px;
    display: flex;
    flex-direction: column;
    justify-content: space-between;
}
.slack-chatbot {
    flex: 1 1 auto;
    height: calc(100vh - 255px) !important;
    min-height: 380px !important;
}
.slack-chatbot .message-wrap {
    scroll-behavior: smooth;
}

/* 로그인 카드 */
.login-card {
    max-width: 480px;
    margin: 12vh auto;
    padding: 30px;
    border: 1px solid #DDD;
    border-radius: 12px;
    background: #FAFAFA;
    box-shadow: 0 4px 12px rgba(0,0,0,0.06);
}
"""

WEBHOOK_CURL_EXAMPLES = {
    "normal": """curl -X POST "http://localhost:7860/api/webhook/message" \\
  -H "Content-Type: application/json" \\
  -d '{
    "channel": "dev-alerts",
    "sender": "GitHub-Actions",
    "level": "normal",
    "message": "Production deployment completed successfully!"
  }'""",
    "warning": """curl -X POST "http://localhost:7860/api/webhook/message" \\
  -H "Content-Type: application/json" \\
  -d '{
    "channel": "dev-alerts",
    "sender": "Prometheus",
    "level": "warning",
    "message": "Memory usage exceeded 80% on worker-node-02."
  }'""",
    "error": """curl -X POST "http://localhost:7860/api/webhook/message" \\
  -H "Content-Type: application/json" \\
  -d '{
    "channel": "dev-alerts",
    "sender": "Sentry-Alert",
    "level": "error",
    "message": "Database connection timeout (ORA-12170) detected!"
  }'"""
}

def get_webhook_example_by_level(level_choice: str) -> str:
    return WEBHOOK_CURL_EXAMPLES.get(level_choice, WEBHOOK_CURL_EXAMPLES["normal"])

def parse_channel_label(label: Optional[str]) -> str:
    if not label:
        return "general"
    cleaned = label.lstrip("#").strip()
    if "🔔" in cleaned:
        cleaned = cleaned.split("🔔")[0].strip()
    return cleaned

def format_unread_banner(session_id: str):
    unread_map = store.get_unread_summary(session_id)
    if not unread_map:
        return gr.update(
            value="🔕 **새 알림 없음** (모든 공용 채널 메시지를 확인했습니다)",
            elem_classes=["no-alert-banner-box"]
        )
    total_unread = sum(unread_map.values())
    details = ", ".join([f"**#{ch}** ({cnt}건)" for ch, cnt in unread_map.items()])
    return gr.update(
        value=f"🔔 **새 알림 도착! 총 {total_unread}개의 읽지 않은 메시지:** {details}",
        elem_classes=["alert-banner-box"]
    )

def format_active_users_markdown(my_nick: str) -> str:
    active_users = store.get_active_users(timeout_sec=10.0)
    if not active_users:
        return "🟢 **Online Users (0)**\n- _No active users_"
    lines = [f"🟢 **Online Users ({len(active_users)})**"]
    for u in active_users:
        if u == my_nick:
            lines.append(f"- 🟢 **{u}** _(You)_")
        else:
            lines.append(f"- 🟢 {u}")
    return "\n".join(lines)

def format_chat_history(messages: List[Dict[str, Any]], my_nickname: str) -> List[Dict[str, str]]:
    formatted = []
    for m in messages:
        sender = m["sender"]
        ts = m["timestamp"]
        text = m["text"]
        level = m.get("level")
        is_me = (sender == my_nickname)
        role = "user" if is_me else "assistant"

        badge = STATUS_BADGE_MAP.get(level, "") if level else ""
        if badge:
            header = f"{badge} **{sender}** · `{ts}`"
        else:
            header = f"**{sender}** · `{ts}`"

        formatted.append({
            "role": role,
            "content": f"{header}\n{text}"
        })
    return formatted

def init_session():
    return str(uuid.uuid4())

def enter_workspace(nickname_input: str, session_id: str, current_channel: str):
    if not nickname_input or not nickname_input.strip():
        return (
            gr.update(visible=True),
            gr.update(visible=False),
            "⚠️ 닉네임을 입력해 주세요.",
            "",
            "",
            gr.update(),
            gr.update(),
            []
        )
    nick = store.register_or_update_user(session_id, nickname_input)
    store.mark_channel_read(session_id, current_channel)
    ch_choices = store.get_channel_list_with_unread(session_id)
    selected_label = next((c for c in ch_choices if parse_channel_label(c) == current_channel), ch_choices[0])
    msgs = format_chat_history(store.get_messages(current_channel), nick)
    online_md = format_active_users_markdown(nick)
    banner_upd = format_unread_banner(session_id)

    return (
        gr.update(visible=False),
        gr.update(visible=True),
        "",
        f"👤 내 닉네임: **{nick}**",
        online_md,
        banner_upd,
        gr.update(choices=ch_choices, value=selected_label),
        msgs
    )

def change_nickname(new_nick: str, session_id: str, current_channel: str):
    if not new_nick or not new_nick.strip():
        curr = store.get_nickname(session_id)
        return (
            f"👤 내 닉네임: **{curr}** (변경할 이름을 입력하세요)",
            format_active_users_markdown(curr),
            gr.update()
        )
    nick = store.register_or_update_user(session_id, new_nick)
    msgs = format_chat_history(store.get_messages(current_channel), nick)
    return (
        f"👤 내 닉네임: **{nick}**",
        format_active_users_markdown(nick),
        msgs
    )

def select_channel(selected_label: str, session_id: str):
    ch = parse_channel_label(selected_label)
    nick = store.get_nickname(session_id)
    store.heartbeat(session_id)
    store.mark_channel_read(session_id, ch)
    ch_choices = store.get_channel_list_with_unread(session_id)
    updated_label = next((c for c in ch_choices if parse_channel_label(c) == ch), ch_choices[0])
    msgs = format_chat_history(store.get_messages(ch), nick)
    banner_upd = format_unread_banner(session_id)
    return (
        ch,
        f"### # {ch}",
        banner_upd,
        gr.update(choices=ch_choices, value=updated_label),
        msgs
    )

def add_new_channel(new_ch_name: str, session_id: str, current_channel: str):
    ok, res = store.create_channel(new_ch_name)
    if not ok:
        ch_choices = store.get_channel_list_with_unread(session_id)
        selected_label = next((c for c in ch_choices if parse_channel_label(c) == current_channel), ch_choices[0])
        return "", current_channel, f"### # {current_channel}", format_unread_banner(session_id), gr.update(choices=ch_choices, value=selected_label), gr.update()

    new_ch = res
    nick = store.get_nickname(session_id)
    store.heartbeat(session_id)
    store.mark_channel_read(session_id, new_ch)
    ch_choices = store.get_channel_list_with_unread(session_id)
    selected_label = next((c for c in ch_choices if parse_channel_label(c) == new_ch), ch_choices[0])
    msgs = format_chat_history(store.get_messages(new_ch), nick)
    banner_upd = format_unread_banner(session_id)
    return "", new_ch, f"### # {new_ch}", banner_upd, gr.update(choices=ch_choices, value=selected_label), msgs

def send_chat_message(msg_text: str, session_id: str, current_channel: str):
    nick = store.get_nickname(session_id)
    if not nick:
        return "", gr.update(), gr.update(), gr.update()
    store.heartbeat(session_id)
    if msg_text and msg_text.strip():
        store.add_message(current_channel, nick, msg_text, level=None)
        store.mark_channel_read(session_id, current_channel)
    ch_choices = store.get_channel_list_with_unread(session_id)
    selected_label = next((c for c in ch_choices if parse_channel_label(c) == current_channel), ch_choices[0])
    msgs = format_chat_history(store.get_messages(current_channel), nick)
    banner_upd = format_unread_banner(session_id)
    return "", banner_upd, gr.update(choices=ch_choices, value=selected_label), msgs

def periodic_refresh(session_id: str, current_channel: str):
    nick = store.get_nickname(session_id)
    if not nick:
        return gr.update(), gr.update(), gr.update(), gr.update()
    store.heartbeat(session_id)
    store.mark_channel_read(session_id, current_channel)
    ch_choices = store.get_channel_list_with_unread(session_id)
    selected_label = next((c for c in ch_choices if parse_channel_label(c) == current_channel), ch_choices[0])
    msgs = format_chat_history(store.get_messages(current_channel), nick)
    online_md = format_active_users_markdown(nick)
    banner_upd = format_unread_banner(session_id)
    return online_md, banner_upd, gr.update(choices=ch_choices, value=selected_label), msgs


def create_gradio_app() -> gr.Blocks:
    with gr.Blocks(title="Team Slack Messenger") as demo:
        session_id_state = gr.State(init_session)
        current_channel_state = gr.State("general")

        # 1) 접속 시 닉네임 입력 화면
        with gr.Column(visible=True, elem_classes=["login-card"]) as login_view:
            gr.Markdown("## 💬 Team Slack Messenger")
            gr.Markdown("워크스페이스에 참여하기 위해 사용할 **닉네임**을 입력하세요.")
            nickname_input = gr.Textbox(
                label="Nickname",
                placeholder="e.g., Alex, Backend_Kim",
                autofocus=True
            )
            login_btn = gr.Button("Join Workspace", variant="primary")
            login_error = gr.Markdown("")

        # 2) 메인 슬랙 메신저 화면
        with gr.Column(visible=False) as main_view:
            with gr.Row(elem_classes=["slack-header"]):
                gr.Markdown("### 🚀 Team Workspace Messenger")

            # 상단 실시간 새 알림 요약 배너
            unread_banner_md = gr.Markdown(
                "🔕 **새 알림 없음**",
                elem_classes=["no-alert-banner-box"]
            )

            with gr.Row():
                # 좌측 사이드바: 사용자 프로필, 실시간 접속자 목록, 영문 공용 채널 목록
                with gr.Column(scale=1, min_width=310, elem_classes=["sidebar-box"]):
                    user_badge = gr.Markdown("👤 내 닉네임: **-**")
                    with gr.Accordion("닉네임 변경 (Change Nickname)", open=False):
                        new_nick_input = gr.Textbox(placeholder="새 닉네임 입력", show_label=False)
                        change_nick_btn = gr.Button("적용", size="sm")

                    with gr.Column(elem_classes=["online-users-box"]):
                        online_users_md = gr.Markdown("🟢 **Online Users (0)**")

                    gr.Markdown("#### 📢 Public Channels")
                    channel_radio = gr.Radio(
                        choices=["# general", "# announcements", "# dev-alerts", "# random"],
                        value="# general",
                        show_label=False,
                        interactive=True
                    )

                    gr.Markdown("---")
                    with gr.Row():
                        new_channel_input = gr.Textbox(
                            placeholder="New channel (e.g., design)",
                            show_label=False,
                            scale=3
                        )
                        create_channel_btn = gr.Button("+ Add", size="sm", scale=1)

                    with gr.Accordion("🔌 External Webhook API (Click to Copy)", open=True):
                        gr.Markdown(
                            "**Endpoint:** `POST http://localhost:7860/api/webhook/message`\n"
                            "상태별 아이콘: ✅ `normal` | ⚠️ `warning` | 🚨 `error`"
                        )
                        webhook_level_selector = gr.Radio(
                            choices=["normal", "warning", "error"],
                            value="normal",
                            label="예시 상태 레벨 선택",
                            interactive=True
                        )
                        webhook_code_box = gr.Code(
                            value=WEBHOOK_CURL_EXAMPLES["normal"],
                            language="shell",
                            label="cURL Example (우측 상단 복사 아이콘 클릭 시 전체 복사)"
                        )

                # 우측 메인 채팅 영역
                with gr.Column(scale=4, elem_classes=["chat-area"]):
                    channel_title = gr.Markdown("### # general")
                    chatbot = gr.Chatbot(
                        label="Chat History",
                        show_label=False,
                        elem_classes=["slack-chatbot"]
                    )
                    with gr.Row():
                        msg_input = gr.Textbox(
                            placeholder="Message #general... (Press Enter to send)",
                            show_label=False,
                            scale=6,
                            container=False
                        )
                        send_btn = gr.Button("Send", variant="primary", scale=1)

        # 이벤트 바인딩
        login_btn.click(
            fn=enter_workspace,
            inputs=[nickname_input, session_id_state, current_channel_state],
            outputs=[login_view, main_view, login_error, user_badge, online_users_md, unread_banner_md, channel_radio, chatbot]
        )
        nickname_input.submit(
            fn=enter_workspace,
            inputs=[nickname_input, session_id_state, current_channel_state],
            outputs=[login_view, main_view, login_error, user_badge, online_users_md, unread_banner_md, channel_radio, chatbot]
        )

        change_nick_btn.click(
            fn=change_nickname,
            inputs=[new_nick_input, session_id_state, current_channel_state],
            outputs=[user_badge, online_users_md, chatbot]
        )

        channel_radio.change(
            fn=select_channel,
            inputs=[channel_radio, session_id_state],
            outputs=[current_channel_state, channel_title, unread_banner_md, channel_radio, chatbot]
        )

        create_channel_btn.click(
            fn=add_new_channel,
            inputs=[new_channel_input, session_id_state, current_channel_state],
            outputs=[new_channel_input, current_channel_state, channel_title, unread_banner_md, channel_radio, chatbot]
        )

        webhook_level_selector.change(
            fn=get_webhook_example_by_level,
            inputs=[webhook_level_selector],
            outputs=[webhook_code_box]
        )

        send_btn.click(
            fn=send_chat_message,
            inputs=[msg_input, session_id_state, current_channel_state],
            outputs=[msg_input, unread_banner_md, channel_radio, chatbot]
        )
        msg_input.submit(
            fn=send_chat_message,
            inputs=[msg_input, session_id_state, current_channel_state],
            outputs=[msg_input, unread_banner_md, channel_radio, chatbot]
        )

        # 2초마다 백그라운드 동기화 (실시간 접속자, 상단 알림 배너, 채널별 NEW 배지, 채팅 내역 갱신)
        timer = gr.Timer(2.0)
        timer.tick(
            fn=periodic_refresh,
            inputs=[session_id_state, current_channel_state],
            outputs=[online_users_md, unread_banner_md, channel_radio, chatbot]
        )

    return demo


gradio_ui = create_gradio_app()
app = gr.mount_gradio_app(app, gradio_ui, path="/", css=CUSTOM_CSS)

if __name__ == "__main__":
    uvicorn.run(app, host="0.0.0.0", port=7860)
