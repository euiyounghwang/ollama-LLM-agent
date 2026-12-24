# Langgraph
<i>LangGraph, created by LangChain, is an open source AI agent framework designed to build, deploy and manage complex generative AI agent workflows. It provides a set of tools and libraries that enable users to create, run and optimize large language models (LLMs) in a scalable and efficient manner.

- __Installation__
    - Install libraries
    ```bash
    pip install -U langgraph langchain-ollama python-dotenv "langgraph-cli[inmem]" colorama
    ```
    - ollama pull llama3.2
    - LangSmith .env
    ```bash
    LANGSMITH_TRACING=true
    LANGSMITH_ENDPOINT=https://api.smith.langchain.com
    LANGSMITH_API_KEY=your_langsmith_api_key_here
    LANGSMITH_PROJECT=ollama-langgraph-dev
    OLLAMA_BASE_URL=http://localhost:11434
    ```
- __Run__
    - langgraph dev (uvx --system-certs --with "langgraph-cli[inmem]" --with "langgraph_api" --with "colorama" --with "langchain_ollama" langgraph dev)
    - Once execution is complete, you will be connected to the Studio UI in your browser (https://smith.langchain.com/studio/?baseUrl=http://127.0.0.1:2024), which interfaces with a local API (http://127.0.0.1:2024). By sending messages in the Chat tab, you can view both the node status and the corresponding LangSmith traces.
    


# Langsmith
- LangSmith is LangChain’s framework-agnostic platform for tracing, evaluating, deploying, and monitoring LLM apps and AI agents.
- LangSmith Studio is tudio is a specialized agent IDE that enables visualization, interaction, and debugging of agentic systems that implement the Agent Server API protocol. Studio also integrates with tracing, evaluation, and prompt engineering. (https://docs.langchain.com/langsmith/studio)