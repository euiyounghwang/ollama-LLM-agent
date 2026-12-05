import json
import requests
from elasticsearch import Elasticsearch

# 1. Elasticsearch 및 Ollama 설정
es = Elasticsearch("http://localhost:9200")
OLLAMA_URL = "http://localhost:11434/api/generate"
MODEL_NAME = "llama3.2"

def fetch_recent_error_logs(index_name="system-logs-*", size=5):
    """Elasticsearch에서 최근 오류 또는 보안 관련 로그 조회"""
    query = {
        "size": size,
        "query": {
            "bool": {
                "should": [
                    {"match": {"log.level": "error"}},
                    {"match": {"message": "Failed password"}},
                    {"match": {"message": "Unauthorized"}},
                    {"match": {"message": "SQL syntax"}}
                ],
                "minimum_should_match": 1
            }
        },
        "sort": [{"@timestamp": {"order": "desc"}}]
    }
    response = es.search(index=index_name, body=query)
    return [hit["_source"] for hit in response["hits"]["hits"]]

def analyze_log_with_ollama(log_data):
    """Ollama를 이용해 로그의 보안 위협 및 오류 원인 분석"""
    prompt = f"""
    당신은 10년 차 보안 관제(SOC) 전문가입니다. 
    아래의 시스템/보안 로그를 분석하여 반드시 JSON 형식으로만 응답하세요.

    [분석할 로그]
    {json.dumps(log_data, ensure_ascii=False)}

    [출력 JSON 스키마]
    {{
        "is_security_threat": true 또는 false,
        "threat_type": "정상 / 무차별 대입 공격 / SQL 인젝션 / 시스템 오류 등",
        "severity": "LOW / MEDIUM / HIGH / CRITICAL",
        "summary": "로그 발생 원인 한 줄 요약",
        "recommended_action": "관리자가 취해야 할 즉각적인 조치 방안"
    }}
    """

    payload = {
        "model": MODEL_NAME,
        "prompt": prompt,
        "format": "json",  # Ollama의 JSON 강제 출력 기능 활용
        "stream": False
    }

    res = requests.post(OLLAMA_URL, json=payload)
    res.raise_for_status()
    return json.loads(res.json()["response"])

# 4. 실행 파이프라인
if __name__ == "__main__":
    # 테스트용 가상 로그 (실제 환경에서는 fetch_recent_error_logs() 호출)
    sample_logs = [
        {
            "@timestamp": "2026-12-04T20:10:00Z",
            "host": "web-prod-01",
            "source_ip": "192.168.1.55",
            "message": "Failed password for invalid user admin from 192.168.1.55 port 54322 ssh2"
        },
        {
            "@timestamp": "2026-12-04T20:11:15Z",
            "host": "db-prod-01",
            "message": "ERROR 1064 (42000): You have an error in your SQL syntax near '' OR '1'='1'"
        }
    ]

    for log in sample_logs:
        print(f"\n[원본 로그]: {log['message']}")
        analysis = analyze_log_with_ollama(log)
        print("[Ollama 분석 결과]:")
        print(json.dumps(analysis, indent=2, ensure_ascii=False))
        
        # 분석 결과를 Elasticsearch의 알림 인덱스에 재적재
        # es.index(index="security-ai-alerts", document={**log, "ai_analysis": analysis})
