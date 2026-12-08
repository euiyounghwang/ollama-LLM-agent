#!/bin/sh


SCRIPTDIR="$( cd -- "$(dirname "$0")" >/dev/null 2>&1 ; pwd -P )"
cd $SCRIPTDIR

echo "Running Path .. $SCRIPTDIR"

VENV=".venv"

# Python 3.11.7 with Window
if [ -d "$VENV/bin" ]; then
    source $VENV/bin/activate
else
    source $VENV/Scripts/activate
fi

export PYTHONDONTWRITEBYTECODE=1
export PYTHONUTF8=1


# uv run mcp dev ./mcp_server.py
# uv run --active mcp dev ./mcp_server.py

# mcpo (MCP-to-OpenAPI Proxy) is an official proxy tool that automatically exposes standard input/output (stdio)-based MCP servers as standard HTTP-based OpenAPI (REST API) servers.
# http
# uvx mcpo --port 8000 -- $(which python) ./mcp_server.py
# uvx --system-certs mcpo --port 8000 -- python ./mcp_server.py
# uvx --system-certs mcpo --port 8000 --config ./mcp_config.json
# if you started mcpo with the --api-key option, you must enter that exact same key in your client.
#uvx --system-certs mcpo --host 0.0.0.0 --port 8000 --api-key "my-secret-key" --config ./mcp_config.json
# start
uvx --system-certs mcpo --host 0.0.0.0 --port 8000 --config ./mcp_config.json
# uvx --system-certs --with "opentelemetry-api<1.30.0" --with "opentelemetry-sdk<1.30.0" mcpo --host 0.0.0.0 --port 8000 --config ./mcp_config.json
# streamabale-http
# uv run --with mcp ./mcp_server.py
# stdio
# uv run mcp dev ./mcp_server.py