from typing import TypedDict
from langgraph.graph import StateGraph, END
# from mcp.server.fastmcp import FastMCP
from mcp.server.mcpserver import MCPServer


# 1. 기존 LangGraph 정의
class GraphState(TypedDict):
    query: str
    answer: str


def research_node(state: GraphState) -> dict:
    return {"answer": f"결과: {state['query']}"}


builder = StateGraph(GraphState)
builder.add_node("research", research_node)
builder.set_entry_point("research")
builder.add_edge("research", END)
graph_app = builder.compile()


# 2. FastMCP 서버로 노출
# mcp = FastMCP("langgraph-agent")
mcp = MCPServer("langgraph-agent")


@mcp.tool()
async def run_agent(query: str, thread_id: str = "default") -> str:
    """LangGraph 에이전트를 실행해 답변을 반환합니다."""
    config = {"configurable": {"thread_id": thread_id}}
    result = await graph_app.ainvoke({"query": query}, config=config)
    return result.get("answer", "")


if __name__ == "__main__":
    # 로컬 클라이언트(Claude Desktop, Cursor 등) 연동 시 stdio 권장
    ''' pip install langgraph'''
    ''' uv run mcp dev ./ollama_workflow/langgraph/demo/agent_tool_mcp.py '''
    ''' uvx --system-certs mcpo --port 8000 -- python ./ollama_workflow/langgraph/demo/agent_tool_mcp.py'''
    mcp.run()
