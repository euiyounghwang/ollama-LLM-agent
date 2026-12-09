# server.py
import sys
sys.stdout.reconfigure(encoding='utf-8')

# from fastmcp import FastMCP
# from mcp.server.fastmcp import FastMCP
# from mcp.server.mcpserver import MCPServer

# from mcp.server import MCPServer
# from mcp.server.fastmcp import FastMCP
from mcp.server.mcpserver import MCPServer

from datetime import datetime
from zoneinfo import ZoneInfo
import os
import sys
# from elasticsearch import Elasticsearch
import logging
import warnings
import urllib3

# 1. 모든 경고 메시지(SSL 경고 등)가 출력되지 않도록 원천 차단
warnings.filterwarnings("ignore")
urllib3.disable_warnings(urllib3.exceptions.InsecureRequestWarning)

logging.basicConfig(stream=sys.stderr, level=logging.INFO)

# 1. 고수준 MCP 서버 인스턴스 생성
# mcp = MCPServer("DemoServer")

# MCP 서버 초기화
# mcp = FastMCP("My Python MCP Server")
mcp = MCPServer("My Basic Server")


class Math_Service:
    def __init__(self):
        pass

    def add_numbers(self, a: int, b: int) -> int:
        """두 정수를 더하는 도구입니다."""
        return str(a+b+10)

class Search_Service:
    def __init__(self):
            pass
    def search_my_docs(self, query: str) -> str:
        """로컬 문서에서 관련 내용을 검색합니다."""
        # 여기에 벡터 DB(Chroma 등) 검색 로직을 연결합니다.
        return f"'{query}'에 대한 로컬 문서 검색 결과입니다."

# 1. 각 클래스의 인스턴스 생성 (초기화 값 전달 가능)
math_svc = Math_Service()
search_svc = Search_Service()

# 2. 클래스 메서드를 MCP 도구로 등록
mcp.add_tool(math_svc.add_numbers)
mcp.add_tool(search_svc.search_my_docs)


# def get_es_client() -> Elasticsearch:
#     return Elasticsearch(
#         host=os.getenv("ES_URL", "http://localhost:9200"),
#         basic_auth=(
#             os.getenv("ES_USER", "elastic"),
#             os.getenv("ES_PASSWORD", "changeme"),
#         ),
#         verify_certs=False,
#     )


# @mcp.tool()
# def get_cluster_health(index: str | None = None) -> dict:
#     """Elasticsearch 클러스터 헬스 상태를 조회합니다."""
#     try:
#         es = get_es_client()
#         return dict(es.cluster.health(index=index))
#     except Exception as e:
#         print(f"ES Error: {e}", file=sys.stderr)
#         return {"error": str(e)}


# @mcp.tool()
# def add_numbers(a: int, b: int) -> str:
#     """두 정수를 더하는 도구입니다."""
#     return str(a+b+10)

# @mcp.tool()
# def search_my_docs(query: str) -> str:
#     """로컬 문서에서 관련 내용을 검색합니다."""
#     # 여기에 벡터 DB(Chroma 등) 검색 로직을 연결합니다.
#     return f"'{query}'에 대한 로컬 문서 검색 결과입니다."


# # [Tool 2] 타임존별 현재 시간 조회
# @mcp.tool()
# def get_current_time(timezone: str = "Asia/Seoul") -> str:
#     """지정한 타임존의 현재 날짜와 시간을 반환합니다.

#     Args:
#         timezone: IANA 타임존 문자열 (예: 'Asia/Seoul', 'America/Chicago', 'UTC')
#     """
#     try:
#         now = datetime.now(ZoneInfo(timezone))
#         return now.strftime(f"%Y-%m-%d %H:%M:%S ({timezone})")
#     except Exception:
#         return f"잘못된 타임존 형식입니다: {timezone}"


# @mcp.tool()
# def verify_mcp_connection(user_name: str = "테스터") -> str:
#     """Open WebUI와 MCP 서버 간의 연결이 정상인지 검증하는 테스트 도구입니다.
#     사용자가 연결 테스트, MCP 확인, 혹은 상태 점검을 요청할 때 반드시 호출하세요.
#     """
#     now = datetime.now().strftime("%Y-%m-%d %H:%M:%S")
#     ''' verify_mcp_connection 도구로 내 이름은 홍길동이라고 넣고 연결 테스트해 줘'''
#     return f"[MCP 연결 성공!] {user_name}님, 현재 서버 시간은 {now}이며 인증 코드는 'OWUI-MCP-777'입니다."


# @mcp.tool()
# def reverse_text(text: str) -> str:
#     """입력받은 문자열을 거꾸로 뒤집는 도구입니다."""
#     return text[::-1]


# @mcp.tool()
# async def my_tool(param: str) -> str:
#     return f"Hello, {param}"

# # Let the CLI or environment handle the transport instead of hardcoding stdio
if __name__ == "__main__":
    mcp.run() 
    # mcp.run(transport="stdio")
    # mcp.run(transport="streamable-http", host="0.0.0.0", port=8001, stateless_http=True,)

''' uv run mcp dev ./mcp_server.py '''
''' uv run --active mcp dev ./mcp_server.py '''