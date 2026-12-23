import ollama
from elasticsearch import Elasticsearch

# 1. Configuration
es = Elasticsearch("http://localhost:9200")
INDEX_NAME = "ollama_rag_docs"
EMBED_MODEL = "nomic-embed-text"  # 768 dimensions
LLM_MODEL = "llama3.2"

def work():
    # 2. Setup index with dense_vector mapping
    if es.indices.exists(index=INDEX_NAME):
        es.indices.delete(index=INDEX_NAME)

    es.indices.create(
        index=INDEX_NAME,
        mappings={
            "properties": {
                "content": {"type": "text"},
                "embedding": {
                    "type": "dense_vector",
                    "dims": 768,
                    "index": True,
                    "similarity": "cosine"
                }
            }
        }
    )

    def get_embedding(text: str) -> list[float]:
        return ollama.embed(model=EMBED_MODEL, input=text)["embeddings"][0]

    # 3. Index sample knowledge base documents
    docs = [
        "Node-01 experienced high JVM heap pressure (92%) at 14:30 UTC due to a large wildcard aggregation.",
        "To resolve high JVM heap usage in Elasticsearch, enable circuit breakers and avoid fielddata on high-cardinality text fields.",
        "Ollama exposes a local REST API on port 11434 by default for both embeddings and chat completions."
    ]

    for i, doc in enumerate(docs):
        es.index(
            index=INDEX_NAME,
            id=str(i),
            document={"content": doc, "embedding": get_embedding(doc)},
            refresh=True
        )

    # 4. Retrieve relevant context via Elasticsearch k-NN search
    def retrieve_context(question: str, top_k: int = 2) -> str:
        query_vector = get_embedding(question)
        response = es.search(
            index=INDEX_NAME,
            knn={
                "field": "embedding",
                "query_vector": query_vector,
                "k": top_k,
                "num_candidates": 10
            },
            _source=["content"]
        )
        chunks = [hit["_source"]["content"] for hit in response["hits"]["hits"]]
        return "\n- ".join(chunks)

    # 5. Generate grounded answer using Ollama LLM
    def ask_llm(question: str) -> str:
        context = retrieve_context(question)
        prompt = f"""Answer the question using only the context below. If the answer is not in the context, say "I don't know."

    Context:
    - {context}

    Question: {question}"""

        response = ollama.chat(
            model=LLM_MODEL,
            messages=[{"role": "user", "content": prompt}],
            options={"temperature": 0.1}  # Low temperature reduces hallucination
        )
        return response["message"]["content"]

    # 6. Run end-to-end query
    user_question = "Why did Node-01 have high memory usage and how do I fix it?"
    print("Answer:\n", ask_llm(user_question))



if __name__ == "__main__":
    '''
    ollama pull nomic-embed-text
    ollama pull llama3.2
    pip install ollama elasticsearch

    To build a complete Retrieval-Augmented Generation (RAG) pipeline combining Ollama embeddings, Elasticsearch vector search, and an Ollama LLM, retrieve the top matching documents via k-NN and pass them as context into ollama.chat().
    '''
    work()