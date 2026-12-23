import ollama
from elasticsearch import Elasticsearch

# 1. Initialize clients
es = Elasticsearch("http://localhost:9200")
INDEX_NAME = "ollama_vectors"

''' Ensure the dims parameter in your Elasticsearch index mapping matches the exact output vector length of your chosen Ollama model (e.g., 768 for nomic-embed-text, 1024 for mxbai-embed-large). '''
EMBED_MODEL = "nomic-embed-text"  # 768 dimensions


def work():
    # 2. Create an index with dense_vector mapping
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

    # Helper function to generate embeddings via Ollama
    def get_embedding(text: str) -> list[float]:
        response = ollama.embed(model=EMBED_MODEL, input=text)
        return response["embeddings"][0]

    # 3. Index sample documents
    documents = [
        "Elasticsearch provides distributed, multitenant-capable full-text and vector search.",
        "Ollama allows you to run open-source large language models locally.",
        "Cluster memory pressure can cause slow garbage collection pauses in JVM."
    ]

    for idx, text in enumerate(documents):
        vector = get_embedding(text)
        es.index(
            index=INDEX_NAME,
            id=str(idx),
            document={
                "content": text,
                "embedding": vector
            },
            refresh=True  # Ensure immediate searchability for the demo
        )

    # 4. Perform k-NN vector search
    query_text = "How do I run AI models on my own machine?"
    query_vector = get_embedding(query_text)

    search_response = es.search(
        index=INDEX_NAME,
        knn={
            "field": "embedding",
            "query_vector": query_vector,
            "k": 2,
            "num_candidates": 10
        },
        _source=["content"]
    )

    # 5. Display results
    for hit in search_response["hits"]["hits"]:
        print(f"Score: {hit['_score']:.4f} | Content: {hit['_source']['content']}")


if __name__ == "__main__":
    '''
    ollama pull nomic-embed-text
    pip install ollama elasticsearch

    To use Ollama with Elasticsearch for vector search, generate dense embeddings locally via Ollama's embedding API and store them in an Elasticsearch dense_vector field for k-NN similarity search.
    '''
    work()