import time
import os
from datetime import datetime, timezone

import warnings
warnings.filterwarnings("ignore")

import numpy as np
import pandas as pd
from elasticsearch import Elasticsearch
from sklearn.ensemble import IsolationForest

from dotenv import load_dotenv


# 반드시 os.getenv() 호출 전에 실행
load_dotenv() 

# 1. Elasticsearch 연결 설정 (Search Guard / SSL 환경 반영)
# es = Elasticsearch(["https://localhost:9200"], basic_auth=("test", "test"), verify_certs=False,  # 운영 환경에서는 ca_certs="/path/to/root-ca.pem" 권장request_timeout=30,)
''' Legacy versions (< 8.0). Older client releases use http_auth=("elastic", "your_password") instead of basic_auth '''
es = Elasticsearch([os.getenv("ES_URL")], http_auth=(os.getenv("ES_USER"), os.getenv("ES_PASS")), verify_certs=False, request_timeout=30,)

# 노드별 히스토리 저장소 (메모리 내 윈도우 관리)
history = {}
WINDOW_SIZE = 60  # 최근 60개 샘플 유지 (예: 10초 간격이면 최근 10분)


def fetch_node_metrics():
    """노드별 OS CPU 및 JVM Heap 사용률 수집"""
    stats = es.nodes.stats(metric=["os", "jvm"])
    timestamp = datetime.now(timezone.utc)
    metrics = []

    for node_id, node_data in stats.get("nodes", {}).items():
        node_name = node_data.get("name", node_id)

        # OS CPU 사용률 (%)
        cpu_percent = node_data.get("os", {}).get("cpu", {}).get("percent", 0)

        # JVM Heap 사용률 (%)
        jvm_mem = node_data.get("jvm", {}).get("mem", {})
        heap_used_percent = jvm_mem.get("heap_used_percent", 0)
        heap_used_bytes = jvm_mem.get("heap_used_in_bytes", 0)

        metrics.append({
            "timestamp": timestamp,
            "node_id": node_id,
            "node_name": node_name,
            "cpu_percent": float(cpu_percent),
            "heap_used_percent": float(heap_used_percent),
            "heap_used_mb": round(heap_used_bytes / (1024 * 1024), 2),
        })
    return metrics


def detect_anomalies(node_name: str, df: pd.DataFrame):
    """Z-Score(단변량 급등) + Isolation Forest(CPU-메모리 복합 이상) 탐지"""
    if len(df) < 30:  # 최소 학습 샘플 확보 전에는 스킵
        return None

    latest = df.iloc[-1]
    baseline = df.iloc[:-1]

    # 1) Rolling Z-Score 계산 (급격한 스파이크 감지)
    cpu_mean, cpu_std = baseline["cpu_percent"].mean(), baseline["cpu_percent"].std() + 1e-5
    mem_mean, mem_std = baseline["heap_used_percent"].mean(), baseline["heap_used_percent"].std() + 1e-5

    cpu_z = (latest["cpu_percent"] - cpu_mean) / cpu_std
    mem_z = (latest["heap_used_percent"] - mem_mean) / mem_std

    # 2) Isolation Forest (CPU와 메모리 간의 비정상적 상관관계 감지)
    features = df[["cpu_percent", "heap_used_percent"]]
    iso = IsolationForest(contamination=0.05, random_state=42)
    preds = iso.fit_predict(features)
    is_iso_anomaly = preds[-1] == -1

    # 이상 판정 조건 (Z-Score > 3.0 또는 절대 임계치 초과 + 복합 이상)
    is_anomaly = (cpu_z > 10.0) or (mem_z > 10.0) or (is_iso_anomaly and (latest["cpu_percent"] > 80 or latest["heap_used_percent"] > 85))

    return {
        "node_name": node_name,
        "timestamp": latest["timestamp"].isoformat(),
        "cpu_percent": latest["cpu_percent"],
        "heap_used_percent": latest["heap_used_percent"],
        "cpu_z_score": round(cpu_z, 2),
        "mem_z_score": round(mem_z, 2),
        "is_anomaly": bool(is_anomaly),
    }


def main(interval_sec=10):
    print("Starting Elasticsearch CPU/Memory Anomaly Detection...")
    while True:
        try:
            current_metrics = fetch_node_metrics()
            for item in current_metrics:
                node = item["node_name"]
                history.setdefault(node, []).append(item)

                # 윈도우 크기 유지
                if len(history[node]) > WINDOW_SIZE:
                    history[node] = history[node][-WINDOW_SIZE:]

                df = pd.DataFrame(history[node])
                result = detect_anomalies(node, df)

                if result and result["is_anomaly"]:
                    print(f"[ALERT] 이상 감지 -> {result}")
                    # 필요 시 결과를 ES 전용 인덱스에 적재
                    # es.index(index="es-node-anomalies", document=result)
                elif result:
                    print(f"[✅ OK] {node} | CPU: {result['cpu_percent']}% (Z={result['cpu_z_score']}) | Heap: {result['heap_used_percent']}% (Z={result['mem_z_score']})")

        except Exception as e:
            print(f"[ERROR] 수집 중 오류 발생: {e}")

        time.sleep(interval_sec)


if __name__ == "__main__":
    ''' pip install elasticsearch pandas numpy scikit-learn pip install python-dotenv'''
    ''' pip install "numpy<2.0" "pandas<3.0" '''
    main(interval_sec=10)
