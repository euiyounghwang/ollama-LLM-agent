import os
from langchain_community.vectorstores import FAISS
from langchain_core.documents import Document
from langchain_core.messages import HumanMessage, SystemMessage
from langchain_core.tools import tool
from langchain_ollama import ChatOllama, OllamaEmbeddings
from langgraph.graph import END, START, MessagesState, StateGraph
from langgraph.prebuilt import ToolNode, tools_condition

# ==========================================
# 1. Initialize Local Ollama & FAISS Vector Store
# ==========================================
llm = ChatOllama(model="llama3.2", temperature=0)
embeddings = OllamaEmbeddings(model="nomic-embed-text")
INDEX_DIR = "./faiss_index_en"


def init_retriever():
  if os.path.exists(INDEX_DIR):
    vectorstore = FAISS.load_local(
        INDEX_DIR, embeddings, allow_dangerous_deserialization=True
    )
  else:
    docs = [
        Document(
            page_content=(
                "Remote work is permitted every Wednesday and Friday."
            )
        ),
        Document(
            page_content="The daily lunch meal allowance limit is $15 per day."
        ),
        Document(
            page_content=(
                "Corporate credit card receipts must be submitted to the ERP"
                "system by the end of each month."
            )
        ),
    ]
    vectorstore = FAISS.from_documents(docs, embeddings)
    vectorstore.save_local(INDEX_DIR)
  return vectorstore.as_retriever(search_kwargs={"k": 2})


retriever = init_retriever()


# ==========================================
# 2. Define Execution Tools for Worker Agents
# ==========================================
@tool
def search_docs(query: str) -> str:
  """Search company policies, remote work, lunch meal allowance, limits, and corporate card guidelines."""
  results = retriever.invoke(query)
  return (
      "\n".join(doc.page_content for doc in results)
      if results
      else "No relevant documents found."
  )


@tool
def add_numbers(a: float, b: float) -> float:
  """Add two numbers a and b together and return the sum."""
  return a + b


# ==========================================
# 3. Define State and Supervisor Router (Tool-Based)
# ==========================================
@tool
def route_to_rag():
  """Call this tool when the user asks about company policies, lunch allowance, limits, remote work, or receipts."""
  pass


@tool
def route_to_math():
  """Call this tool when the user asks to perform addition or math calculations."""
  pass


class MultiAgentState(MessagesState):
  next_node: str


supervisor_llm = llm.bind_tools([route_to_rag, route_to_math])


def supervisor_node(state: MultiAgentState):
  prompt = (
      "Analyze the user's question and call the single most appropriate routing tool:\n"
      "- Call `route_to_rag` for company policies, meal allowance, limits, remote work, or receipt questions.\n"
      "- Call `route_to_math` for number addition or math calculation questions.\n"
      "- Do not call any tool only for general greetings or casual conversation."
  )
  response = supervisor_llm.invoke(
      [SystemMessage(content=prompt)] + state["messages"]
  )

  if response.tool_calls:
    tool_name = response.tool_calls[0]["name"]
    if tool_name == "route_to_rag":
      return {"next_node": "rag_agent"}
    elif tool_name == "route_to_math":
      return {"next_node": "math_agent"}

  return {"next_node": "general_agent"}


# ==========================================
# 4. Define Worker Agent Nodes
# ==========================================
rag_llm = llm.bind_tools([search_docs])
math_llm = llm.bind_tools([add_numbers])


def rag_agent_node(state: MultiAgentState):
  sys = SystemMessage(
      content=(
          "Use the `search_docs` tool to search company policies and answer"
          " clearly in English."
      )
  )
  return {"messages": [rag_llm.invoke([sys] + state["messages"])]}


def math_agent_node(state: MultiAgentState):
  sys = SystemMessage(
      content=(
          "Use the `add_numbers` tool to calculate accurately and answer"
          " clearly in English."
      )
  )
  return {"messages": [math_llm.invoke([sys] + state["messages"])]}


def general_agent_node(state: MultiAgentState):
  sys = SystemMessage(
      content="Respond politely and helpfully in English."
  )
  return {"messages": [llm.invoke([sys] + state["messages"])]}


# ==========================================
# 5. Build and Compile LangGraph Workflow
# ==========================================
builder = StateGraph(MultiAgentState)

builder.add_node("supervisor", supervisor_node)
builder.add_node("rag_agent", rag_agent_node)
builder.add_node("rag_tools", ToolNode([search_docs]))
builder.add_node("math_agent", math_agent_node)
builder.add_node("math_tools", ToolNode([add_numbers]))
builder.add_node("general_agent", general_agent_node)

builder.add_edge(START, "supervisor")

builder.add_conditional_edges(
    "supervisor",
    lambda state: state["next_node"],
    {
        "rag_agent": "rag_agent",
        "math_agent": "math_agent",
        "general_agent": "general_agent",
    },
)

builder.add_conditional_edges(
    "rag_agent", tools_condition, {"tools": "rag_tools", END: END}
)
builder.add_edge("rag_tools", "rag_agent")

builder.add_conditional_edges(
    "math_agent", tools_condition, {"tools": "math_tools", END: END}
)
builder.add_edge("math_tools", "math_agent")

builder.add_edge("general_agent", END)

graph = builder.compile()


# ==========================================
# 6. Execution Test
# ==========================================
def ask(question: str):
  print(f"\n❓ Question: {question}")
  result = graph.invoke({"messages": [HumanMessage(content=question)]})
  print(f"🔀 Selected Agent: {result['next_node']}")
  print(f"💬 Answer: {result['messages'][-1].content}")


if __name__ == "__main__":
  ''' 
  ollama pull llama3.2
  ollama pull nomic-embed-text
  pip install langgraph langchain-ollama langchain-community faiss-cpu
  '''
  ask("What is the daily lunch meal allowance limit?")
  ask("What is 1234.5 plus 5678.5?")
  ask("Hello, how are you today?")
