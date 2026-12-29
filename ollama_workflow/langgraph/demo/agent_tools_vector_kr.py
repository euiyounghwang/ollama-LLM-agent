import os
from typing import Literal
from langchain_community.vectorstores import FAISS
from langchain_core.documents import Document
from langchain_core.messages import HumanMessage, SystemMessage
from langchain_core.tools import tool
from langchain_ollama import ChatOllama, OllamaEmbeddings
from langgraph.graph import END, START, MessagesState, StateGraph
from langgraph.prebuilt import ToolNode, tools_condition
from pydantic import BaseModel
import pandas as pd

# ==========================================
# 1. 모델 및 FAISS 벡터 스토어 초기화
# ==========================================
llm = ChatOllama(model="llama3.2", temperature=0)
embeddings = OllamaEmbeddings(model="nomic-embed-text")

''' with below sample docs'''
# INDEX_DIR = "./faiss_index"
INDEX_DIR = "./faiss_multi_docs_index"


def show_dataframe(vectorstore):
   # docstore에 저장된 모든 문서 추출
    docs = vectorstore.docstore._dict
  
    rows = []
    for doc_id, doc in docs.items():
        row = {
            "doc_id": doc_id,
            "content": doc.page_content,
            **doc.metadata,  # source, page 등 메타데이터를 컬럼으로 펼침
        }
        rows.append(row)
  
    df = pd.DataFrame(rows)
    print(df.head())


def init_retriever():
  if os.path.exists(INDEX_DIR):
    vectorstore = FAISS.load_local(
        INDEX_DIR, embeddings, allow_dangerous_deserialization=True
    )
  else:
    docs = [
        Document(page_content="재택근무는 매주 수요일과 금요일에 신청 가능합니다.", metadata={'source': 'docs-intro.txt', 'author': 'LangChain Team'}),
        Document(page_content="점심 식대 지원 한도는 1일 12,000원입니다.", metadata={'source': 'docs-intro.txt', 'author': 'LangChain Team'}),
        Document(page_content="법인카드 영수증은 매월 말일까지 ERP에 제출해야 합니다.", metadata={'source': 'docs-intro.txt', 'author': 'LangChain Team'})
    ]
    vectorstore = FAISS.from_documents(docs, embeddings)
    vectorstore.save_local(INDEX_DIR)

  ''' ----- raw data ---'''
  show_dataframe(vectorstore)
  ''' ----- raw data ---'''
  
  return vectorstore.as_retriever(search_kwargs={"k": 2})


retriever = init_retriever()


# ==========================================
# 2. 에이전트별 도구(Tools) 정의
# ==========================================
@tool
def search_docs(query: str) -> str:
  """사내 규정, 재택근무, 식대, 법인카드, Runbook, documents 등 문서 정보를 검색합니다."""
  results = retriever.invoke(query)
  return (
      "\n".join(doc.page_content for doc in results)
      if results
      else "관련 문서 없음"
  )


@tool
def add_numbers(a: float, b: float) -> float:
  """두 숫자 a와 b를 더한 값을 반환합니다."""
  return a + b


# ==========================================
# 3. 상태(State) 및 Supervisor 라우터 정의
# ==========================================
class MultiAgentState(MessagesState):
  next_node: str


class RouteSchema(BaseModel):
  next_node: Literal["rag_agent", "math_agent", "general_agent"]


def supervisor_node(state: MultiAgentState):
  prompt = (
      "사용자 질문을 분석해 담당 에이전트를 하나만 선택하세요.\n"
      "- rag_agent: 회사 규정, 식대, 재택근무, 영수증 등 문서 검색 질문\n"
      "- math_agent: 숫자 덧셈 계산 질문\n"
      "- general_agent: 그 외 일반 대화"
  )
  router = llm.with_structured_output(RouteSchema)
  decision = router.invoke([SystemMessage(content=prompt)] + state["messages"])
  return {"next_node": decision.next_node}


# ==========================================
# 4. 각 워커 에이전트 노드 정의
# ==========================================
rag_llm = llm.bind_tools([search_docs])
math_llm = llm.bind_tools([add_numbers])


def rag_agent_node(state: MultiAgentState):
  sys = SystemMessage(
      content="search_docs 도구를 사용해 문서(documents)를 검색한 뒤 한국어로 답변하세요."
  )
  return {"messages": [rag_llm.invoke([sys] + state["messages"])]}


def math_agent_node(state: MultiAgentState):
  sys = SystemMessage(
      content="add_numbers 도구를 사용해 정확히 덧셈한 뒤 한국어로 답변하세요."
  )
  return {"messages": [math_llm.invoke([sys] + state["messages"])]}


def general_agent_node(state: MultiAgentState):
  sys = SystemMessage(content="친절하게 한국어로 답변하세요.")
  return {"messages": [llm.invoke([sys] + state["messages"])]}


# ==========================================
# 5. LangGraph 그래프 구성 및 컴파일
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

# 내장 tools_condition을 사용해 도구 호출 여부에 따라 자동 분기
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
# 6. 실행 테스트
# ==========================================
def ask(question: str):
  print(f"\n❓ 질문: {question}")
  result = graph.invoke({"messages": [HumanMessage(content=question)]})
  print(f"🔀 선택된 에이전트: {result['next_node']}")
  print(f"💬 답변: {result['messages'][-1].content}")


if __name__ == "__main__":
  ''' 
  ollama pull llama3.2
  ollama pull nomic-embed-text
  pip install langgraph langchain-ollama langchain-community faiss-cpu
  '''
  # ask("점심 식대 지원 한도가 얼마인가요?")
  # ask("1234.5 더하기 5678.5는 얼마야?")
  # ask("안녕하세요, 오늘 기분 어때요?")
  ask("Please provide the Elasticsearch Nodes List")
