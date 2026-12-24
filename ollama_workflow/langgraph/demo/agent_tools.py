from langchain_core.tools import tool
# from langchain_openai import ChatOpenAI
from langchain_ollama import ChatOllama
from langgraph.graph import END, START, MessagesState, StateGraph
from langgraph.prebuilt import ToolNode, tools_condition


@tool
def get_weather(city: str) -> str:
    """도시의 현재 날씨를 조회합니다."""
    data = {"Seoul": "맑음, 18℃", "Austin": "구름 조금, 22℃"}
    return data.get(city, f"{city}: 정보 없음")


@tool
def convert_krw_to_usd(krw: float) -> str:
    """원화(KRW)를 달러(USD)로 환산합니다."""
    rate = 1400.0
    return f"{krw:,.0f}원 ≈ ${krw / rate:,.2f}"


@tool
def search_docs(query: str) -> str:
    """내부 문서나 검색 결과를 요약해 반환합니다."""
    return f"'{query}' 관련 핵심 요약입니다."


tools = [get_weather, convert_krw_to_usd, search_docs]

# llm = ChatOpenAI(model="gpt-4o-mini", temperature=0).bind_tools(tools)
llm = ChatOllama(model="llama3.2", temperature=0).bind_tools(tools)


def assistant(state: MessagesState):
    response = llm.invoke(state["messages"])
    return {"messages": [response]}


builder = StateGraph(MessagesState)
builder.add_node("assistant", assistant)
builder.add_node("tools", ToolNode(tools))

builder.add_edge(START, "assistant")
builder.add_conditional_edges("assistant", tools_condition)
builder.add_edge("tools", "assistant")

graph = builder.compile()

result = graph.invoke(
    {
        "messages": [
            {
                "role": "user",
                "content": "Austin 날씨 알려주고, 140000원이 몇 달러인지도 계산해줘.",
            }
        ]
    }
)
print(result["messages"][-1].content)
