from langchain_core.tools import tool
from langchain_ollama import ChatOllama
from langgraph.graph import END, START, MessagesState, StateGraph
from langgraph.prebuilt import ToolNode, tools_condition

@tool
def multiply_nums(x: float, y: float) -> float:
    """두 숫자를 곱합니다."""
    return x * y

llm = ChatOllama(model="llama3.2", temperature=0).bind_tools([multiply_nums])

def call_model(state: MessagesState):
    return {"messages": [llm.invoke(state["messages"])]}

builder = StateGraph(MessagesState)
builder.add_node("agent", call_model)
builder.add_node("tools", ToolNode([multiply_nums]))
builder.add_edge(START, "agent")
builder.add_conditional_edges("agent", tools_condition)
builder.add_edge("tools", "agent")
builder.add_edge("agent", END)

graph = builder.compile()
out = graph.invoke({"messages": [{"role": "user", "content": "14 * 9 계산해줘"}]})
print(out["messages"][-1].content)