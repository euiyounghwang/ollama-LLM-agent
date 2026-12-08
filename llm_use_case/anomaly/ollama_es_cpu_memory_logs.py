import time
import requests
from elasticsearch import Elasticsearch

# 1. 설정
es = Elasticsearch("http://localhost:9200")
OLLAMA_URL = "http://localhost:11434/api/generate"
MODEL_NAME = "qwen2.5:7b"  # 한국어 요약 및 추론에 적합

CPU_THRESHOLD = 0.85  # 85%
MEM_THRESHOLD = 0.90  # 90%

def fetch_recent_metrics():
    """최근 1분간 호스트별 평균 CPU 및 메모리 사용률 조회 (Metricbeat 기준)"""
    query = {
        "size": 0,
        "query": {
            "range": {"@timestamp": {"gte": "now-1m", "lte": "now"}}
        },
        "aggs": {
            "hosts": {
                "terms": {"field": "host.name.keyword", "size": 10},
                "aggs": {
                    "avg_cpu": {"avg": {"field": "system.cpu.total.norm.pct"}},
                    "avg_mem": {"avg": {"field": "system.memory.actual.used.pct"}}
                }
            }
        }
    }
    res = es.search(index="metricbeat-*", body=query)
    return res["aggregations"]["hosts"]["buckets"]

def fetch_recent_logs(host_name):
    """이상 발생 호스트의 최근 에러/시스템 로그 10건 조회"""
    query = {
        "size": 10,
        "sort": [{"@timestamp": {"order": "desc"}}],
        "query": {
            "bool": {
                "must": [
                    {"term": {"host.name.keyword": host_name}},
                    {"range": {"@timestamp": {"gte": "now-3m"}}}
                ]
            }
        },
        "_source": ["@timestamp", "message", "process.name"]
    }
    res = es.search(index="filebeat-*", body=query)
    return [hit["_source"] for hit in res["hits"]["hits"]]

def analyze_with_ollama(host, cpu, mem, logs):
    """Ollama를 호출하여 이상 원인 분석"""
    prompt = f"""
당신은 시니어 SRE(사이트 신뢰성 엔지니어)입니다. 아래 서버의 리소스 급등 원인을 분석하고 즉시 취할 수 있는 조치 방안을 3줄 이내로 요약하세요.

- 대상 호스트: {host}
- 현재 CPU 사용률: {cpu * 100:.1f}%
- 현재 메모리 사용률: {mem * 100:.1f}%
- 최근 3분간 관련 로그:
{logs}
"""
    payload = {
        "model": MODEL_NAME,
        "prompt": prompt,
        "stream": False,
        "options": {"temperature": 0.2}  # 일관된 분석을 위해 낮게 설정
    }
    response = requests.post(OLLAMA_URL, json=payload, timeout=30)
    return response.json().get("response", "분석 실패")

# 3. 실시간 모니터링 루프
if __name__ == "__main__":
    print("실시간 이상 탐지 모니터링 시작...")
    while True:
        try:
            buckets = fetch_recent_metrics()
            for b in buckets:
                host = b["key"]
                cpu = b["avg_cpu"]["value"] or 0.0
                mem = b["avg_mem"]["value"] or 0.0

                if cpu > CPU_THRESHOLD or mem > MEM_THRESHOLD:
                    print(f"[경고] {host} 이상 감지! (CPU: {cpu*100:.1f}%, MEM: {mem*100:.1f}%)")
                    logs = fetch_recent_logs(host)
                    analysis = analyze_with_ollama(host, cpu, mem, logs)
                    print(f"--- Ollama 분석 결과 ---\n{analysis}\n------------------------")
                    # 여기에 Slack/Webhook 전송 로직 추가
        except Exception as e:
            print(f"오류 발생: {e}")
        
        time.sleep(30)  # 30초 주기로 검사
