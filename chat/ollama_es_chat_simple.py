import json
import requests
import gradio as gr
from openai import OpenAI

# 1. Configuration
OLLAMA_BASE_URL = "http://localhost:11434/v1"
MODEL_NAME = "llama3.2"

MCPO_BASE_URL = "http://localhost:8000"
MCPO_API_KEY = "top-secret"
CONFIG_PATH = "config.json"

client = OpenAI(base_url=OLLAMA_BASE_URL, api_key="ollama")


def load_all_mcpo_tools(config_path: str):
    """Load and merge openapi.json specs from all mcpo sub-servers defined in config.json."""
    headers = {"Authorization": f"Bearer {MCPO_API_KEY}"} if MCPO_API_KEY else {}

    try:
        with open(config_path, "r", encoding="utf-8") as f:
            config = json.load(f)
        server_names = list(config.get("mcpServers", {}).keys())
    except Exception as e:
        print(f"[Error] Failed to read {config_path}: {e}")
        return [], {}

    tools = []
    tool_routes = {}

    for server in server_names:
        openapi_url = f"{MCPO_BASE_URL}/{server}/openapi.json"
        try:
            res = requests.get(openapi_url, headers=headers, timeout=5)
            res.raise_for_status()
            spec = res.json()
        except Exception as e:
            print(f"[Warning] Failed to load schema for '{server}' ({openapi_url}): {e}")
            continue

        for path, methods in spec.get("paths", {}).items():
            if "post" not in methods:
                continue
            post_spec = methods["post"]

            clean_path = path.strip("/").replace("/", "_").replace("-", "_")
            func_name = f"{server}__{clean_path}"
            description = f"[{server}] " + (post_spec.get("summary") or post_spec.get("description") or path)

            parameters = {"type": "object", "properties": {}, "required": []}
            req_body = post_spec.get("requestBody", {}).get("content", {}).get("application/json", {})
            schema = req_body.get("schema", {})

            if "$ref" in schema:
                ref_name = schema["$ref"].split("/")[-1]
                schema = spec.get("components", {}).get("schemas", {}).get(ref_name, {})

            if schema:
                parameters = {
                    "type": "object",
                    "properties": schema.get("properties", {}),
                    "required": schema.get("required", []),
                }

            tools.append({
                "type": "function",
                "function": {
                    "name": func_name,
                    "description": description,
                    "parameters": parameters,
                },
            })
            tool_routes[func_name] = f"/{server}{path}"

    return tools, tool_routes


def execute_mcpo_tool(full_path: str, arguments: dict) -> str:
    """Send an HTTP POST request to the target mcpo endpoint and return the result."""
    headers = {"Content-Type": "application/json"}
    if MCPO_API_KEY:
        headers["Authorization"] = f"Bearer {MCPO_API_KEY}"

    try:
        res = requests.post(
            f"{MCPO_BASE_URL}{full_path}",
            headers=headers,
            json=arguments,
            timeout=15,
        )
        res.raise_for_status()
        return json.dumps(res.json(), ensure_ascii=False)
    except Exception as e:
        return json.dumps({"error": str(e)}, ensure_ascii=False)


# Load all MCP server tools on startup
TOOLS, TOOL_ROUTES = load_all_mcpo_tools(CONFIG_PATH)
print(f"Loaded tools ({len(TOOLS)}): {list(TOOL_ROUTES.keys())}")


def chat_fn(message: str, history: list):
    messages = [
        {
            "role": "system",
            "content": (
                "You are a helpful AI assistant equipped with multiple MCP tools. "
                "Use the 'time' tools to check time, 'memory' tools to store or retrieve facts, "
                "and 'filesystem' tools to read or write files. Always respond clearly in English."
            ),
        }
    ]

    # Safely convert chat history across Gradio versions
    for turn in history:
        if isinstance(turn, dict):
            content = turn.get("content", "")
            if isinstance(content, list):
                text_parts = [p.get("text", "") for p in content if isinstance(p, dict) and p.get("type") == "text"]
                content = "\n".join(text_parts)
            messages.append({"role": turn["role"], "content": str(content)})
        elif isinstance(turn, (list, tuple)) and len(turn) == 2:
            user_msg, bot_msg = turn
            if user_msg:
                messages.append({"role": "user", "content": str(user_msg)})
            if bot_msg:
                messages.append({"role": "assistant", "content": str(bot_msg)})

    messages.append({"role": "user", "content": message})

    response = client.chat.completions.create(
        model=MODEL_NAME,
        messages=messages,
        tools=TOOLS if TOOLS else None,
    )
    assistant_msg = response.choices[0].message

    if assistant_msg.tool_calls:
        messages.append(assistant_msg)

        for tool_call in assistant_msg.tool_calls:
            fn_name = tool_call.function.name
            fn_args = json.loads(tool_call.function.arguments or "{}")
            route_path = TOOL_ROUTES.get(fn_name)

            if route_path:
                tool_result = execute_mcpo_tool(route_path, fn_args)
            else:
                tool_result = json.dumps({"error": f"Unknown tool: {fn_name}"})

            messages.append({
                "role": "tool",
                "tool_call_id": tool_call.id,
                "name": fn_name,
                "content": tool_result,
            })

        final_response = client.chat.completions.create(
            model=MODEL_NAME,
            messages=messages,
        )
        return final_response.choices[0].message.content

    return assistant_msg.content


demo = gr.ChatInterface(
    fn=chat_fn,
    fn=chat_fn,
    title="Llama 3.2 + Multi-Server mcpo MCP Chat",
    description=f"Active Tools ({len(TOOLS)}): {', '.join(TOOL_ROUTES.keys()) or 'None'}",
    examples=[
        "What time is it in Seoul right now?",
        "Create a file named hello.txt in the workspace folder and write 'Hello World' inside it.",
        "Remember that my favorite color is blue.",
    ],
)

if __name__ == "__main__":
    demo.launch(server_name="0.0.0.0", server_port=7860)
