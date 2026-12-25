import sys
import time
import os

import warnings
warnings.filterwarnings("ignore")

from collections import deque
from datetime import datetime, timezone
import pandas as pd
from elasticsearch import Elasticsearch
from sklearn.ensemble import IsolationForest
from sklearn.pipeline import Pipeline
from sklearn.preprocessing import RobustScaler
from dotenv import load_dotenv


# 반드시 os.getenv() 호출 전에 실행
load_dotenv() 


# ==========================================
# 1. 설정 (환경에 맞게 수정)
# ==========================================
ES_URL = os.getenv("ES_URL")
ES_USER = os.getenv("ES_USER")
ES_PASS = os.getenv("ES_PASS")

POLL_INTERVAL_SEC = 5
WARMUP_SAMPLES = 18            # 톱니 패턴 반영을 위해 최소 15분(5초 * 180) 권장
WINDOW_SIZE = 1440             # 최근 2시간 정상 데이터 유지
RETRAIN_EVERY = 60             # 5분(60개)마다 모델 갱신

# [핵심 튜닝] 강제 비율(contamination) 대신 실제 이상 점수 임계치 사용
# decision_function() 점수가 음수일수록 이상치이며, -0.10 ~ -0.15 정도로 설정하면 오탐이 크게 줄어듭니다.
ANOMALY_SCORE_THRESHOLD = -0.12

# [핵심 튜닝] 평균과 차이가 나더라도 아래 수치 미만이면 장애가 아니므로 정상 처리 (오탐 방지)
MIN_ALERT_CPU = 50.0            # CPU 50% 미만은 평균보다 높아도 정상 간주
MIN_ALERT_JVM_HEAP = 75.0       # JVM Heap 75% 미만(정상 톱니 구간)은 정상 간주

ALERT_INDEX = "es-node-anomalies"
SAVE_TO_ES = False

# es = Elasticsearch(
#     ES_URL,
#     basic_auth=(ES_USER, ES_PASS),
#     verify_certs=False,
# )
''' Legacy versions (< 8.0). Older client releases use http_auth=("elastic", "your_password") instead of basic_auth '''
es = Elasticsearch([ES_URL], http_auth=(ES_USER, ES_PASS), verify_certs=False, request_timeout=30,)

# ==========================================
# 2. _nodes/stats API 직접 조회 함수
# ==========================================
def fetch_node_stats() -> list[dict]:
    res = es.nodes.stats(metric=["os", "jvm"])
    now_iso = datetime.now(timezone.utc).isoformat()
    records = []

    for node_id, node_info in res.get("nodes", {}).items():
        node_name = node_info.get("name", node_id)
        os_stats = node_info.get("os", {})
        jvm_stats = node_info.get("jvm", {})

        cpu_pct = os_stats.get("cpu", {}).get("percent")
        os_mem_pct = os_stats.get("mem", {}).get("used_percent")
        jvm_heap_pct = jvm_stats.get("mem", {}).get("heap_used_percent")

        if cpu_pct is not None and os_mem_pct is not None and jvm_heap_pct is not None:
            records.append({
                "timestamp": now_iso,
                "node": node_name,
                "cpu": float(cpu_pct),
                "os_mem": float(os_mem_pct),
                "jvm_heap": float(jvm_heap_pct),
            })
    return records


# ==========================================
# 3. 정규화 및 오탐 방지 로직이 적용된 탐지 엔진
# ==========================================
class NodeAnomalyDetector:
    def __init__(self, node_name: str, window_size: int = 1440):
        self.node_name = node_name
        self.buffer = deque(maxlen=window_size)
        self.pipeline: Pipeline | None = None
        # OS_MEM은 페이지 캐시로 항상 95% 내외 고정이라 오탐 유발이 잦으므로 핵심 지표 위주로 학습
        self.features = ["cpu", "jvm_heap"]
        self.since_last_train = 0
        self.baseline_mean = {}

    def train(self):
        df = pd.DataFrame(list(self.buffer))
        self.baseline_mean = df[self.features].mean().to_dict()

        # RobustScaler로 지표 간 평균/변동폭 차이를 정규화한 뒤 IsolationForest 학습
        self.pipeline = Pipeline([
            ("scaler", RobustScaler()),
            ("model", IsolationForest(
                n_estimators=200,
                contamination="auto",  # 강제 비율(%) 판정 해제
                random_state=42,
                n_jobs=-1,
            )),
        ])
        self.pipeline.fit(df[self.features])
        self.since_last_train = 0

    def _explain_anomaly(self, sample: dict) -> str:
        diffs = []
        for col in self.features:
            base = self.baseline_mean.get(col, 0)
            curr = sample[col]
            if curr > base + 10.0:
                diffs.append(f"{col.upper()} {curr:.1f}%(평균 {base:.1f}%)")
        return ", ".join(diffs) if diffs else "복합 패턴 급변"

    def process(self, sample: dict) -> dict:
        feature_row = {k: sample[k] for k in self.features}

        if self.pipeline is None:
            self.buffer.append(feature_row)
            if len(self.buffer) >= WARMUP_SAMPLES:
                self.train()
                return {"is_anomaly": False, "status": "TRAINED", "score": 0.0, "reason": ""}
            return {
                "is_anomaly": False,
                "status": f"WARMUP ({len(self.buffer)}/{WARMUP_SAMPLES})",
                "score": 0.0,
                "reason": "",
            }

        X = pd.DataFrame([feature_row])
        # decision_function: 양수면 정상, 음수이고 작을수록 강한 이상치
        raw_score = float(self.pipeline.decision_function(X)[0])

        # 1차 판정: 정규화된 이상 점수가 임계치보다 낮고
        # 2차 판정: 실제 리소스 수치가 최소 경보 기준을 넘었을 때만 이상치로 확정
        is_stat_anomaly = raw_score < ANOMALY_SCORE_THRESHOLD
        is_above_guardrail = (
            sample["cpu"] >= MIN_ALERT_CPU or sample["jvm_heap"] >= MIN_ALERT_JVM_HEAP
        )

        if is_stat_anomaly and is_above_guardrail:
            return {
                "is_anomaly": True,
                "status": "🚨 ANOMALY",
                "score": raw_score,
                "reason": self._explain_anomaly(sample),
            }

        # 정상 데이터는 버퍼에 반영하여 변화하는 평균 추세에 자연스럽게 적응
        if not sample.get("is_simulated", False):
            self.buffer.append(feature_row)
            self.since_last_train += 1
            if self.since_last_train >= RETRAIN_EVERY:
                self.train()

        return {"is_anomaly": False, "status": "✅ NORMAL", "score": raw_score, "reason": ""}


# ==========================================
# 4. 메인 실행 루프
# ==========================================
def main():
    run_simulation = "--test-anomaly" in sys.argv
    simulated_done = set()
    detectors: dict[str, NodeAnomalyDetector] = {}

    print("Elasticsearch _nodes/stats 실시간 이상 탐지 시작 (정규화 + 오탐 방지 적용)...\n")

    while True:
        try:
            stats_list = fetch_node_stats()

            for sample in stats_list:
                node = sample["node"]
                if node not in detectors:
                    detectors[node] = NodeAnomalyDetector(node_name=node, window_size=WINDOW_SIZE)

                result = detectors[node].process(sample)

                print(
                    f"[{sample['timestamp'][:19]}] {node:<15} | "
                    f"CPU:{sample['cpu']:5.1f}% | OS_MEM:{sample['os_mem']:5.1f}% | "
                    f"HEAP:{sample['jvm_heap']:5.1f}% | "
                    f"Score:{result['score']:+.3f} | {result['status']}"
                )

                if result["is_anomaly"]:
                    print(f"   ↳ 🔍 원인 분석: {result['reason']}")
                    if SAVE_TO_ES:
                        es.index(index=ALERT_INDEX, document={
                            "@timestamp": sample["timestamp"],
                            "node": node,
                            "cpu": sample["cpu"],
                            "os_mem": sample["os_mem"],
                            "jvm_heap": sample["jvm_heap"],
                            "anomaly_score": round(result["score"], 4),
                            "reason": result["reason"],
                        })

                # 검증용 테스트 (--test-anomaly 실행 시)
                if run_simulation and result["status"] == "TRAINED" and node not in simulated_done:
                    simulated_done.add(node)
                    fake_spike = {
                        "timestamp": datetime.now(timezone.utc).isoformat(),
                        "node": node,
                        "cpu": 92.0,
                        "os_mem": 96.0,
                        "jvm_heap": 89.0,
                        "is_simulated": True,
                    }
                    sim_res = detectors[node].process(fake_spike)
                    print(
                        f"\n🧪 [테스트 주입] {node} -> {sim_res['status']} "
                        f"(Score: {sim_res['score']:+.3f} | {sim_res['reason']})\n"
                    )

        except Exception as e:
            print(f"[오류 발생] {e}")

        time.sleep(POLL_INTERVAL_SEC)


if __name__ == "__main__":
    ''' pip install elasticsearch pandas numpy scikit-learn pip install python-dotenv'''
    ''' pip install "numpy<2.0" "pandas<3.0" '''
    main()

