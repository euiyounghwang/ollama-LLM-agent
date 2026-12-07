# ollama-LLM-agent
<i>ollama-LLM-agent

### Docker
- docker system prune -a --volumes

### Ollama
- Ollama lets you use open models with your coding agents so you can spend less while keeping your data private.
- Port 11434 is the default network port used by the Ollama API to run local large language models (http://localhost:11434)
- Github Download : https://github.com/ollama/ollama/releases
- Reference : https://goddaehee.tistory.com/381
- Ollama Model Path : C:\Users\<사용자명>\.ollama\models (blobs/manifests all copy to the remote server)
- __Installation__
```bash

# Installation using sh
curl -fsSL https://ollama.com/install.sh | sh

ollama list
NAME               ID              SIZE      MODIFIED
llama3.2:latest    a80c4f17acd5    2.0 GB    5 days ago

ollama run llama3.2

# Manual Installation using tar file
- RHEL7 Tar.gz : https://github.com/ollama/ollama/releases?expanded=true&page=2&q=0.5#release-v0.5.0

# --
# Windows (PowerShell)
#$env:OLLAMA_HOST="0.0.0.0:11434"  # 네트워크 접근 허용
#$env:OLLAMA_MODELS="C:\work\ollamaModel"  # 모델 저장 위치 변경

# Linux/Mac
export OLLAMA_HOST=0.0.0.0:11434
export OLLAMA_MODELS=/apps/model/ollama/download_model

./bin/ollama serve or ./ollama-linux-start.sh

# -- Test
curl http://localhost:11434
# --

# Installation OpenWebUI
# Create virtual env
python3.11 -m venv .venv
source .venv/bin/activate

uv add open-webui --system-certs
uv add fastmcp mcpo --system-certs
uv add --dev pytest pytest-cov --system-certs
```

- __Ollama API Test__
- In Ollama, prompt and role/content correspond to two different API endpoints used for text generation: Completion versus Chat.
  - The prompt parameter is used for single-turn text completion. You pass a single raw string, and the model predicts what comes next. (Simple one-off tasks like summarization, code completion, translation, or classification)
  - The role and content keys are used inside a messages array for multi-turn conversational AI. Ollama automatically applies the model's specific chat template (like <|start_header_id|>user<|end_header_id|>) behind the scenes. (Chatbots, interactive assistants, and workflows requiring system instructions or conversation history)
  - 
```bash
curl -X POST http://localhost:11434/api/generate \
  -H "Content-Type: application/json" \
  -d '{
    "model": "llama3.2",
    "prompt": "안녕하세요! 테스트 중입니다. 짧게 인사해 주세요.",
    "stream": false
  }'

curl -X POST http://localhost:11434/api/chat \
  -H "Content-Type: application/json" \
  -d '{
    "model": "llama3.2",
    "messages": [
      {
        "role": "user",
        "content": "오늘 날씨 어때?"
      }
    ],
    "stream": false
  }'

import requests

url = "http://localhost:11434/api/generate"
payload = {
    "model": "llama3.2",
    "prompt": "파이썬에서 로컬 API 호출 테스트 중입니다.",
    "stream": False
}

response = requests.post(url, json=payload)
print(response.json()["response"])

```

- __Ollama Commands__
```bash

# ollama model check
ollama list
NAME                ID              SIZE      MODIFIED
qwen2.5-coder:7b    dae161e27b0e    4.7 GB    12 minutes ago
llama3:latest       365c0bd3c000    4.7 GB    3 months ago

# You can test your local Ollama server on port 11434 by sending a basic GET request to http://localhost:11434 or a POST request to http://localhost:11434/api/generate
curl -X POST http://localhost:11434/api/generate -d '{
  "model": "llama3",
  "prompt": "Why is the sky blue?",
  "stream": false
}'
```
- ollama run llama3.2
- ollama rm llama3.2
- open-webui serve --port 3000


### MCP server
MCP (Model Context Protocol) is an open-source standard for connecting AI applications to external systems. Using MCP, AI applications like Claude or ChatGPT can connect to data sources (e.g. local files, databases), tools (e.g. search engines, calculators) and workflows (e.g. specialized prompts)—enabling them to access key information and perform tasks.

You build a custom MCP (Model Context Protocol) server to connect AI assistants (like Claude or Cursor) to your own private data, internal tools, and custom workflows that aren't supported by public, pre-built integrations.

Key Reasons to Use a Custom MCP Server
- Access Private & Proprietary Data: Official servers only cover popular tools (like GitHub, Slack, or Google Drive). __A custom server lets the AI read and query your internal databases, proprietary APIs, or local file systems__.
- Automate Custom Workflows: You can expose specific internal actions as "tools" for the AI—such as triggering a custom deployment script, generating company-specific reports, or updating an internal ticketing system.
- Create Reusable Integrations: Because MCP is an open standard, building one custom server allows you to plug your internal tools into any MCP-compatible AI client without rewriting the integration for each app.

- Install MCP Server
  - Python3.11 (python3.11 -m venv .mcp_agent)
  - pip install fastmcp mcpo
  - Run : source .mcp_agent/bin/activate
  - __Commands__
  ```bash
  uv add fastmcp mcpo --system-certs in .venv (source .venv/bin/activate)
  uvx --system-certs mcpo --host 0.0.0.0 --port 8000 --config ./mcp_config.json
  ```
  - __elasticsearch-mcp-server / FastMCP__
  ```bash
  # 1. 패키지를 전역으로 미리 설치 (다운로드 지연으로 인한 Connection closed 방지)
  uv tool install elasticsearch-mcp-server
  where.exe elasticsearch-mcp-server
  
  # PowerShell 예시 (포트 8000번 지정)
  $env:ES_URL="http://localhost:9200"
  $env:ES_API_KEY="발급받은_API_KEY"
  uvx elasticsearch-mcp-server --transport sse --port 8000
  ```

- Chatting client
  - __MCP Inspector (mcp dev): A debugging tool that developers launch temporarily to test their code.__
  - __mcpo (MCP-to-OpenAPI Proxy) is an official proxy tool that automatically exposes standard input/output (stdio)-based MCP servers as standard HTTP-based OpenAPI (REST API) servers.__
  ```bash
  {
    "mcpServers": {
      "my-basic-server": {
        "command": "uv",
        "args": [
          "--directory",
          "/프로젝트/절대/경로",
          "run",
          "--active",
          "server.py"
        ],
        "env": {
          "VIRTUAL_ENV": "/프로젝트/절대/경로/.mcp_venv"
        }
      }
    }
  }

  {
    "mcpServers": {
      "my-basic-server": {
        "command": "C:\\Users\\euiyoung.hwang\\Git_Workspace\\ollama-LLM-agent\\.venv\\Scripts\\python.exe",
        "args": [
          "C:\\Users\\euiyoung.hwang\\Git_Workspace\\ollama-LLM-agent\\mcp_server.py"
        ]
      }
    }
  }
  ```
  - __MCP Run : uvx --system-certs mcpo --host 0.0.0.0 --port 8000 --config ./mcp_config.json__
  - In the Open WebUI settings, navigate to the Tools menu (labeled as "External Tools" or "Tools / Tool Servers," depending on your version) and add the proxy address (e.g., a server-specific path such as http://localhost:8000/time).
  - In a new chat, select a model that supports tools, then enable and use the relevant MCP tool via the "Integrations / Tools" menu in the chat input area.


### whichllm
- whichllm is an open-source Python command-line tool that detects your computer's hardware and ranks local LLMs by actual benchmark performance, speed, and memory fit rather than parameter count alone
  - Detects hardware: Reads your GPU (NVIDIA, AMD, Apple Silicon, or CPU-only), system RAM, and memory bandwidth.
  - Estimates real memory & speed: Factors in weights, KV cache, overhead, and active MoE parameters to estimate VRAM fit and tokens per second.
  - Runs & plans: Outputs a command to launch a chat session, generates Python snippets, and lets you simulate other GPUs or check hardware requirements for a target model
  - __Commands.__
    - __uv add whichllm --system-certs__
    - uvx whichllm hardware
    - uvx --system-certs --with pip-system-certs whichllm --profile coding --top 6
    - uvx --system-certs --with pip-system-certs whichllm plan "llama 3.2 3b"
    - uvx --system-certs --with pip-system-certs whichllm --top 6
    ```bash
                                                      Recommended Models                                                  
    ┏━━━━━┳━━━━━━━━━━━━━━━━━━━━━━━━━━━━━┳━━━━━━━━┳━━━━━━━━━━┳━━━━━━━━━━┳━━━━━━━━━━━━━━━━┳━━━━━━━━━━━┳━━━━━━━━━━━━┳━━━━━━━┓
    ┃     ┃                             ┃        ┃          ┃  Fit /   ┃                ┃           ┃            ┃       ┃
    ┃   # ┃ Model                       ┃ Quant  ┃  Weights ┃   VRAM   ┃          Speed ┃   Context ┃ Published  ┃ Score ┃
    ┡━━━━━╇━━━━━━━━━━━━━━━━━━━━━━━━━━━━━╇━━━━━━━━╇━━━━━━━━━━╇━━━━━━━━━━╇━━━━━━━━━━━━━━━━╇━━━━━━━━━━━╇━━━━━━━━━━━━╇━━━━━━━┩
    │   1 │ Qwen/Qwen3.8-27B            │  Q6_K  │  22.2 GB │ Full GPU │    0.0 tok/s ? │      256k │ 2026-08-05 │  74.8 │
    │     │ 27.8B                       │        │          │ 23.9 GB  │                │      →49k │            │       │
    ├─────┼─────────────────────────────┼────────┼──────────┼──────────┼────────────────┼───────────┼────────────┼───────┤
    │   2 │ google/gemma-4-31B-it       │ Q5_K_M │  20.2 GB │ Full GPU │    0.0 tok/s ? │      256k │ 2026-03-11 │  61.3 │
    │     │ 31.3B                       │        │          │ 22.2 GB  │                │      →62k │            │       │
    ├─────┼─────────────────────────────┼────────┼──────────┼──────────┼────────────────┼───────────┼────────────┼───────┤
    │   3 │ Qwen/Qwen3.6-35B-A3B        │ Q4_K_M │  20.6 GB │ Full GPU │    0.0 tok/s ? │      256k │ 2026-04-15 │  60.1 │
    │     │ 36.0B (3.0Ba)               │        │          │ 21.9 GB  │                │     →233k │            │       │
    ├─────┼─────────────────────────────┼────────┼──────────┼──────────┼────────────────┼───────────┼────────────┼───────┤
    │   4 │ google/gemma-4-26B-A4B-it   │  Q6_K  │  21.6 GB │ Full GPU │    0.0 tok/s ? │      256k │ 2026-03-11 │  57.1 │
    │     │ 25.8B (3.8Ba)               │        │          │ 22.7 GB  │                │     →195k │            │       │
    ├─────┼─────────────────────────────┼────────┼──────────┼──────────┼────────────────┼───────────┼────────────┼───────┤
    │   5 │ unsloth/gemma-4-12b-it-GGUF │  BF16  │  22.2 GB │ Full GPU │    0.0 tok/s ? │      256k │ 2026-05-29 │  56.3 │
    │     │ 11.9B                       │        │          │ 23.3 GB  │                │     →204k │            │       │
    ├─────┼─────────────────────────────┼────────┼──────────┼──────────┼────────────────┼───────────┼────────────┼───────┤
    │   6 │ zai-org/GLM-4.7-Flash       │ Q5_K_M │  19.9 GB │ Full GPU │    0.0 tok/s ? │      198k │ 2026-01-19 │  55.4 │
    │     │ 31.2B (12.0Ba)              │        │          │ 21.1 GB  │                │     →112k │            │       │
    └─────┴─────────────────────────────┴────────┴──────────┴──────────┴────────────────┴───────────┴────────────┴───────┘
    ```
  


### FastAPI with Uv
- FastAPI is a modern, fast (high-performance), web framework for building APIs with Python 3.8+ based on standard Python.
- UV is an extremely fast Python package and project manager, written in Rust. UV manages project dependencies and environments, with support for lockfiles, workspaces, and more.
- A single tool to replace pip, pip-tools, pipx, poetry, pyenv, twine, virtualenv, and more
- 10-100x faster than pip.
- Installs and manages Python versions.


### Using Uv: Create the virtual environment in the same directory as the project and install the dependencies:
- uv installation : https://www.0x00.kr/development/python/python-uv-simple-usage-and-example
```bash
# On macOS and Linux.
curl -LsSf https://astral.sh/uv/install.sh | sh

# On Windows.
powershell -c "irm https://astral.sh/uv/install.ps1 | iex"

# With pip.
pip install uv

# With pipx.
pipx install uv

# With Homebrew.
brew install uv

# With Pacman.
pacman -S uv
```

- uv venv
```bash
#uv venv --python 3.11.0
#uv python list

python3.11 -m venv .venv
source .venv/bin/activate

uv add open-webui --system-certs

# --
uv cache clean
# uv sync
# uv sync시 오류발생 -> rm -rf uv.lock, 
uv sync --no-cache
```
- __Commands__
```bash
open-webui serve --port 3000

 - defaulting to ffmpeg, but may not work
  warn("Couldn't find ffmpeg or avconv - defaulting to ffmpeg, but may not work", RuntimeWarning)

 ██████╗ ██████╗ ███████╗███╗   ██╗    ██╗    ██╗███████╗██████╗ ██╗   ██╗██╗
██╔═══██╗██╔══██╗██╔════╝████╗  ██║    ██║    ██║██╔════╝██╔══██╗██║   ██║██║
██║   ██║██████╔╝█████╗  ██╔██╗ ██║    ██║ █╗ ██║█████╗  ██████╔╝██║   ██║██║
██║   ██║██╔═══╝ ██╔══╝  ██║╚██╗██║    ██║███╗██║██╔══╝  ██╔══██╗██║   ██║██║
╚██████╔╝██║     ███████╗██║ ╚████║    ╚███╔███╔╝███████╗██████╔╝╚██████╔╝██║
 ╚═════╝ ╚═╝     ╚══════╝╚═╝  ╚═══╝     ╚══╝╚══╝ ╚══════╝╚═════╝  ╚═════╝ ╚═╝


v0.11.3 - building the best AI user interface.

https://github.com/open-webui/open-webui

INFO:     Started server process [12990]
..
```

### Dify
- Dify is an open-source platform designed to help people build and run applications powered by large language models (LLMs).
- __Commands__
  - git clone https://github.com/langgenius/dify.git
  - cd dify/docker
  - cp .env.example .env
  - docker compose up -d
- __Run__ ; 주소창에 http://localhost/install (또는 포트 설정에 따라 http://localhost:3000/install)을 입력합니다, http://localhost/apps


### Create Virtural Env via uv
- __Commands__
  - uv export -o ./dev_uv_requirements.txt (uv export --format requirements-txt --no-hashes -o requirements.txt)
  - uv pip install -r ./dev_uv_requirements.txt
  - uv sync # pyproject.toml 과 uv.lock 파일을 기준으로 가상환경 재생성 및 동기화
  - uv sync --dev --active
  - uv sync --all-extras --dev # Ensures pytest is available


### Pytest via uv
- uv run pytest ./tests
- uv run pytest ./tests/test_api.py
- ./pytest.sh
```bash
$ ./pytest.sh
======================================================================= test session starts =======================================================================
platform win32 -- Python 3.11.14, pytest-9.1.1, pluggy-1.6.0 -- C:\Users\euiyoung.hwang\Git_Workspace\ollama-LLM-agent\.venv\Scripts\python.exe
cachedir: .pytest_cache
rootdir: C:\Users\euiyoung.hwang\Git_Workspace\ollama-LLM-agent\tests
configfile: pytest.ini
plugins: anyio-4.15.1, langsmith-0.12.2, cov-7.1.0
collected 1 item                                                                                                                                                   

tests\test_api.py::test_api PASSED

======================================================================== 1 passed in 0.03s ========================================================================
(.venv) 
```
