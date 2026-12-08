import re
import json
import requests

OLLAMA_URL = "http://localhost:11434/api/generate"
MODEL = "qwen2.5-coder:7b"

def extract_anomalous_lines(log_path, context_lines=3):
    """Extracts WARN/ERROR lines and surrounding stack trace context."""
    with open(log_path, "r", encoding="utf-8", errors="ignore") as f:
        lines = f.readlines()

    flagged_blocks = []
    pattern = re.compile(r"\b(WARN|ERROR|Exception|OutOfMemoryError|ExecutorLostFailure|FetchFailedException)\b")

    for i, line in enumerate(lines):
        if pattern.search(line):
            start = max(0, i - 1)
            end = min(len(lines), i + context_lines + 1)
            flagged_blocks.append("".join(lines[start:end]))

    # Deduplicate similar blocks to save tokens
    unique_blocks = list(dict.fromkeys(flagged_blocks))
    return "\n---\n".join(unique_blocks[:15])  # Cap to fit context window

def analyze_with_ollama(log_snippet):
    prompt = f"""
    You are an Apache Spark performance and reliability engineer.
    Analyze the following Spark job log snippets for anomalies.
    Return a JSON object with keys:
    - "anomaly_detected": boolean
    - "category": string (e.g., "OOM", "Data Skew", "Shuffle Failure", "Network/Timeout", "None")
    - "root_cause": string (plain language explanation)
    - "spark_config_fix": string (specific spark.conf recommendation)

    Logs:
    {log_snippet}
    """

    payload = {
        "model": MODEL,
        "prompt": prompt,
        "format": "json",
        "stream": False,
        "options": {"temperature": 0.1}
    }

    response = requests.post(OLLAMA_URL, json=payload)
    response.raise_for_status()
    return json.loads(response.json()["response"])

if __name__ == "__main__":
    snippets = extract_anomalous_lines("spark-driver.log")
    if snippets:
        result = analyze_with_ollama(snippets)
        print(json.dumps(result, indent=2))
    else:
        print("No warning or error patterns found.")
