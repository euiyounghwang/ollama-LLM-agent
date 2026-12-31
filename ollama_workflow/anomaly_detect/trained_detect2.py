import time
from collections import deque
from datetime import datetime, timezone
import numpy as np
from elasticsearch import Elasticsearch
from sklearn.ensemble import IsolationForest
from sklearn.preprocessing import RobustScaler
import os
from dotenv import load_dotenv
import warnings


# 반드시 os.getenv() 호출 전에 실행
load_dotenv() 

warnings.filterwarnings("ignore")

# ==========================================
# 1. 설정 (환경에 맞게 수정)
# ==========================================
ES_URL = os.getenv("ES_URL")
ES_USER = os.getenv("ES_USER")
ES_PASS = os.getenv("ES_PASS")


# 2. 탐지 파라미터 설정
POLL_INTERVAL_SEC = 10      # 수집 주기 (초)
WARMUP_SAMPLES = 30         # 초기 학습에 필요한 최소 데이터 수 (10초 * 30 = 5분)
WINDOW_SIZE = 360           # 슬라이딩 윈도우 크기 (10초 * 360 = 1시간)
RETRAIN_INTERVAL = 15       # 재학습 주기 (샘플 수 기준)

# 급격한 증가(Spike) 판별을 위한 최소 안전장치 (평소 5% 쓰다가 15% 튀는 것 방지)
MIN_CPU_ALERT_PCT = 60.0    # CPU가 최소 60% 이상일 때만 이상 알림
MIN_JVM_ALERT_PCT = 75.0    # JVM Heap이 최소 75% 이상일 때만 이상 알림


''' Legacy versions (< 8.0). Older client releases use http_auth=("elastic", "your_password") instead of basic_auth '''
es = Elasticsearch([ES_URL], http_auth=(ES_USER, ES_PASS), verify_certs=False, request_timeout=30,)


class NodeAnomalyDetector:
    def __init__(self, node_name: str):
        self.node_name = node_name
        self.history = deque(maxlen=WINDOW_SIZE)
        self.scaler = RobustScaler()
        self.model = IsolationForest(
            n_estimators=100,
            contamination="auto",
            random_state=42
        )
        self.is_trained = False
        self.samples_since_train = 0

    def _extract_features(self, cpu_pct: float, jvm_pct: float, cpu_delta: float, jvm_delta: float):
        # 현재 사용률과 직전 대비 변화량(급등 기울기)을 함께 피처로 사용
        return [cpu_pct, jvm_pct, cpu_delta, jvm_delta]

    def update_and_predict(self, cpu_pct: float, jvm_pct: float):
        # 직전 데이터 대비 변화량 계산
        if len(self.history) > 0:
            prev_cpu, prev_jvm = self.history[-1][0], self.history[-1][1]
            cpu_delta = cpu_pct - prev_cpu
            jvm_delta = jvm_pct - prev_jvm
        else:
            cpu_delta, jvm_delta = 0.0, 0.0

        features = self._extract_features(cpu_pct, jvm_pct, cpu_delta, jvm_delta)
        self.history.append(features)
        self.samples_since_train += 1

        # 웜업 단계: 데이터 축적
        if len(self.history) < WARMUP_SAMPLES:
            print(f"[WARMUP] {self.node_name} 데이터 수집 중 ({len(self.history)}/{WARMUP_SAMPLES}) "
                  f"- CPU: {cpu_pct:.1f}%, JVM: {jvm_pct:.1f}%")
            return

        # 초기 학습 또는 주기적 재학습
        if not self.is_trained or self.samples_since_train >= RETRAIN_INTERVAL:
            print(f"re-training.. self.is_trained - {self.is_trained}")
            X_train = np.array(self.history)
            X_scaled = self.scaler.fit_transform(X_train)
            self.model.fit(X_scaled)
            self.is_trained = True
            self.samples_since_train = 0

        # 현재 데이터 이상치 예측
        X_curr = self.scaler.transform([features])
        pred = self.model.predict(X_curr)[0]          # -1: 이상(Anomaly), 1: 정상(Normal)
        score = self.model.decision_function(X_curr)[0] # 음수일수록 이상 정도가 큼

        # 급격한 증가(상승 방향) 및 최소 임계치 조건 확인
        is_cpu_spike = (cpu_pct >= MIN_CPU_ALERT_PCT) and (cpu_delta > 5.0)
        is_jvm_spike = (jvm_pct >= MIN_JVM_ALERT_PCT) and (jvm_delta > 3.0)

        if pred == -1 and (is_cpu_spike or is_jvm_spike):
            self.trigger_alert(cpu_pct, jvm_pct, cpu_delta, jvm_delta, score)
        else:
            print(f"[✅ NORMAL] {self.node_name} | CPU: {cpu_pct:.1f}% ({cpu_delta:+.1f}%) | "
                  f"JVM: {jvm_pct:.1f}% ({jvm_delta:+.1f}%) | Score: {score:.3f}")

    def trigger_alert(self, cpu_pct, jvm_pct, cpu_delta, jvm_delta, score):
        now = datetime.now(timezone.utc).strftime("%Y-%m-%d %H:%M:%S UTC")
        reasons = []
        if cpu_pct >= MIN_CPU_ALERT_PCT and cpu_delta > 5.0:
            reasons.append(f"CPU 급증 ({cpu_pct:.1f}%, 직전 대비 {cpu_delta:+.1f}%)")
        if jvm_pct >= MIN_JVM_ALERT_PCT and jvm_delta > 3.0:
            reasons.append(f"JVM 메모리 급증 ({jvm_pct:.1f}%, 직전 대비 {jvm_delta:+.1f}%)")

        alert_msg = (
            f"\n{'='*60}\n"
            f"🚨 [ANOMALY ALERT] {now}\n"
            f"대상 노드 : {self.node_name}\n"
            f"탐지 사유 : {', '.join(reasons)}\n"
            f"이상 점수 : {score:.4f} (0 미만일수록 이상)\n"
            f"{'='*60}\n"
        )
        print(alert_msg)
        # TODO: 여기에 Slack Webhook, 이메일, 또는 별도 ES 알람 인덱스 저장 로직 추가


def fetch_node_metrics():
    """Elasticsearch _nodes/stats에서 OS CPU 및 JVM Heap 사용률 추출"""
    stats = es.nodes.stats(metric=["os", "jvm"])
    metrics = {}

    for node_id, node_data in stats.get("nodes", {}).items():
        node_name = node_data.get("name", node_id)
        cpu_pct = float(node_data.get("os", {}).get("cpu", {}).get("percent", 0))
        jvm_pct = float(node_data.get("jvm", {}).get("mem", {}).get("heap_used_percent", 0))
        metrics[node_id] = {
            "name": node_name,
            "cpu_pct": cpu_pct,
            "jvm_pct": jvm_pct
        }
    return metrics


def main():
    detectors = {}
    print("Elasticsearch 노드 CPU/Memory 실시간 이상 탐지를 시작합니다...")

    while True:
        try:
            current_metrics = fetch_node_metrics()
            for node_id, data in current_metrics.items():
                if node_id not in detectors:
                    detectors[node_id] = NodeAnomalyDetector(data["name"])

                detectors[node_id].update_and_predict(
                    cpu_pct=data["cpu_pct"],
                    jvm_pct=data["jvm_pct"]
                )
        except Exception as e:
            print(f"[ERROR] 메트릭 수집 중 오류 발생: {e}")

        time.sleep(POLL_INTERVAL_SEC)


if __name__ == "__main__":
    main()
