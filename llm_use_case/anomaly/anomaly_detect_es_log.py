import re
import json
import requests
from datetime import datetime, timezone
from elasticsearch import Elasticsearch

# 설정
ES_HOST = "http://localhost:9200"
OLLAMA_URL = "http://localhost:11434"
INDEX_NAME = "log-vectors"
SIMILARITY_THRESHOLD = 0.82  # 이 점수보다 유사도가 낮으면 이상 로그로 판단

es = Elasticsearch(ES_HOST)

def mask_log(log_line: str) -> str:
    """IP, UUID, 숫자 등 동적 변수를 치환하여 로그 템플릿 추출"""
    log_line = re.sub(r'\b\d{1,3}(?:\.\d{1,3}){3}\b', '<IP>', log_line)
    log_line = re.sub(r'\b\d+\b', '<NUM>', log_line)
    return log_line.strip()

def get_embedding(text: str) -> list:
    """Ollama를 사용해 텍스트를 768차원 벡터로 변환"""
    res = requests.post(
        f"{OLLAMA_URL}/api/embeddings",
        json={"model": "nomic-embed-text", "prompt": text}
    )
    res.raise_for_status()
    return res.json()["embedding"]

def analyze_with_ollama(raw_log: str) -> dict:
    """이상 로그로 판별된 경우 Ollama LLM에게 원인 분석 요청 (JSON 강제)"""
    prompt = f"""
    다음 시스템 로그에서 이상 징후가 감지되었습니다. 원인과 조치 방법을 분석하여 반드시 아래 JSON 형식으로만 응답하세요.
    {{
        "severity": "HIGH | MEDIUM | LOW",
        "root_cause": "원인 요약 (1문장)",
        "action": "권장 조치 사항 (1문장)"
    }}
    
    로그: {raw_log}
    """
    res = requests.post(
        f"{OLLAMA_URL}/api/generate",
        json={
            "model": "llama3.2",
            "prompt": prompt,
            "format": "json",
            "stream": False,
            "options": {"temperature": 0}
        }
    )
    res.raise_for_status()
    return json.loads(res.json()["response"])

def process_log(raw_log: str):
    template = mask_log(raw_log)
    vector = get_embedding(template)

    # 1. Elasticsearch kNN 검색으로 기존 정상 로그와 유사도 비교
    knn_query = {
        "field": "log_vector",
        "query_vector": vector,
        "k": 1,
        "num_candidates": 10
    }
    search_res = es.search(index=INDEX_NAME, knn=knn_query, size=1)
    hits = search_res["hits"]["hits"]

    is_anomaly = False
    ai_analysis = {}

    if hits:
        top_score = hits[0]["_score"]
        print(f"[유사도: {top_score:.4f}] {raw_log}")
        if top_score < SIMILARITY_THRESHOLD:
            is_anomaly = True
    else:
        # 인덱스가 비어있는 초기 학습 상태일 경우 정상 기준 데이터로 적재
        print(f"[기준 데이터 등록] {raw_log}")

    # 2. 이상 로그일 경우 Ollama로 상세 분석 수행
    if is_anomaly:
        print(" -> ⚠️ 이상 로그 탐지됨! Ollama 분석 중...")
        ai_analysis = analyze_with_ollama(raw_log)
        print(f" -> 분석 결과: {json.dumps(ai_analysis, ensure_ascii=False)}")

    # 3. Elasticsearch에 결과 적재 (Kibana 대시보드 시각화용)
    doc = {
        "@timestamp": datetime.now(timezone.utc).isoformat(),
        "raw_log": raw_log,
        "template": template,
        "log_vector": vector,
        "is_anomaly": is_anomaly,
        "ai_analysis": ai_analysis
    }
    es.index(index=INDEX_NAME, document=doc)
    es.indices.refresh(index=INDEX_NAME)

# --- 실행 테스트 ---
if __name__ == "__main__":
    ''' • Ollama 동시성 설정: 기본적으로 Ollama는 한 번에 하나의 요청만 처리합니다. 실시간성을 높이려면 Ollama 서버 실행 시 환경 변수 OLLAMA_NUM_PARALLEL=4를 설정해 병렬 추론을 활성화하세요. '''
    # 1단계: 정상 로그 학습 (기준 벡터 생성)
    normal_logs = [
        "INFO 10.0.0.1 User 1024 logged in successfully",
        "INFO 10.0.0.5 User 8821 logged in successfully",
        "INFO 10.0.0.2 Health check passed in 12ms"
    ]
    for log in normal_logs:
        process_log(log)

    print("-" * 50)

    # 2단계: 신규 로그 유입 테스트
    incoming_logs = [
        "INFO 10.0.0.9 User 4410 logged in successfully",  # 정상 패턴 (유사도 높음)
        "FATAL 192.168.1.99 OutOfMemoryError: Java heap space exceeded during transaction 9912"  # 이상 패턴 (유사도 낮음 -> LLM 분석 실행)
    ]
    for log in incoming_logs:
        process_log(log)
