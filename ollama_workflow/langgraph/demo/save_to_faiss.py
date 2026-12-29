import os
from langchain_community.document_loaders import (
    DirectoryLoader,
    PyPDFLoader,
    TextLoader,
    CSVLoader,
    Docx2txtLoader,
)
from langchain_text_splitters import RecursiveCharacterTextSplitter
from langchain_ollama import OllamaEmbeddings
from langchain_community.vectorstores import FAISS
from langchain_core.documents import Document
from typing import List
import pandas as pd
import re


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
    print(df.head(100))


def process_pages(pages: List[Document]) -> List[Document]:
    def transform_trim_string(to_replace): 
        """remove unnecessary characters"""
        if isinstance(to_replace, (str)):
            to_replace = to_replace.strip()
            to_replace = re.sub(r'(?<!\.)(\n|\r\n)', ' ', to_replace)
            to_replace = re.sub(r'\t|\\t', ' ', to_replace)
            to_replace = re.sub(r' +', ' ', to_replace)

        return to_replace
         
    return [Document(page_content=transform_trim_string(page.page_content), metadata=page.metadata) for page in pages]


def build_faiss_from_folder(folder_path: str, save_path: str = "./faiss_index"):
    # 1. 확장자별 로더 매핑 설정
    loaders = {
        ".pdf": (PyPDFLoader, {}),
        ".txt": (TextLoader, {"encoding": "utf-8"}),
        ".md": (TextLoader, {"encoding": "utf-8"}),
        ".csv": (CSVLoader, {"encoding": "utf-8"}),
        ".docx": (Docx2txtLoader, {}),
    }

    all_documents = []

    # 2. 확장자별로 순회하며 문서 로드
    for ext, (loader_cls, loader_kwargs) in loaders.items():
        print(f"[{ext}] 확장자 파일 로드 중...")
        loader = DirectoryLoader(
            path=folder_path,
            glob=f"**/*{ext}",          # 하위 폴더 포함 해당 확장자 모두 탐색
            loader_cls=loader_cls,
            loader_kwargs=loader_kwargs,
            silent_errors=True,         # 일부 파일 손상/인코딩 오류 시 건너뜀
            show_progress=True
        )
        docs = loader.load()
        # docs = process_pages(docs)
        all_documents.extend(docs)
        print(f" -> {len(docs)}개의 문서(페이지) 로드 완료")

    if not all_documents:
        print("로드된 문서가 없습니다. 폴더 경로와 파일 확장자를 확인하세요.")
        return

    # 3. 텍스트 분할 (Chunking)
    text_splitter = RecursiveCharacterTextSplitter(
        chunk_size=300,
        chunk_overlap=50,
    )
    splits = text_splitter.split_documents(all_documents)
    print(f"총 {len(splits)}개의 텍스트 청크로 분할 완료")

    # 4. 임베딩 모델 초기화 (Ollama 로컬 모델 예시: nomic-embed-text)
    embeddings = OllamaEmbeddings(model="nomic-embed-text")

    # 5. FAISS 벡터스토어 생성 및 로컬 저장
    print("FAISS 인덱스 생성 및 저장 중...")
    # 빈 FAISS 생성을 위한 더미 초기화 후 삭제
    vectorstore = FAISS.from_texts(["init"], embeddings)
    vectorstore.delete(list(vectorstore.index_to_docstore_id.values()))
    
    vectorstore = FAISS.from_documents(documents=splits, embedding=embeddings)
    vectorstore.save_local(save_path)
    print(f"저장 완료: {os.path.abspath(save_path)}")

    ''' ----- raw data ---'''
    show_dataframe(vectorstore)
    ''' ----- raw data ---'''


if __name__ == "__main__":
    '''
    pip install langgraph langchain langchain-community langchain-ollama faiss-cpu pypdf python-docx unstructured
    '''
    TARGET_FOLDER = "C:\\Users\\euiyoung.hwang\\Desktop\\multi_faiss_documents"  # 문서들이 들어있는 폴더 경로
    FAISS_SAVE_DIR = "./faiss_multi_docs_index"  # FAISS DB가 저장될 폴더 경로
    
    build_faiss_from_folder(TARGET_FOLDER, FAISS_SAVE_DIR)
