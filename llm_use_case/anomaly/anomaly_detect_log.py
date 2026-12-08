import requests

# logs = """
# 10:01:02 INFO User login succeeded: admin
# 10:01:05 WARN Failed password for invalid user root from 192.168.1.55
# 10:01:06 WARN Failed password for invalid user root from 192.168.1.55
# 10:01:07 WARN Failed password for invalid user root from 192.168.1.55
# """

logs = """
[2026-12-08T10:43:09,496][WARN ][c.f.s.a.b.RequestAuthenticationProcessor] [supplychain-logging-prod1-1] Authentication failed for null from [request=/.kibana_ingest_8.17.0/_search, directIpAddress=172.19.44.14, originatingIpAddress=172.19.44.14, clientCertSubject=null]
[2026-12-08T10:44:03,444][WARN ][c.f.s.a.b.RequestAuthenticationProcessor] [supplychain-logging-prod1-1] Authentication failed for null from [request=/.kibana_ingest_8.17.0/_search, directIpAddress=172.19.44.14, originatingIpAddress=172.19.44.14, clientCertSubject=null]
[2026-12-08T10:45:28,072][WARN ][o.e.c.c.ClusterBootstrapService] [supplychain-logging-prod1-1] this node is locked into cluster UUID [pa1s-buFSneDbi4UPiEV2g] but [cluster.initial_master_nodes] is set to [supplychain-logging-prod1-1, supplychain-logging-prod1-2, supplychain-logging-prod1-3]; remove this setting to avoid possible data loss caused by subsequent cluster bootstrap attempts; for further information see https://www.elastic.co/guide/en/elasticsearch/reference/8.17/important-settings.html#initial_master_nodes
"""


prompt = f"""
Analyze the following server logs for security or system anomalies. 
Respond ONLY in JSON with keys: "anomaly_detected" (boolean), "severity" (low/medium/high), and "reason" (string).

Logs:
{logs}
"""

response = requests.post(
    "http://localhost:11434/api/generate",
    json={
        "model": "llama3.2",
        "prompt": prompt,
        "format": "json",
        "stream": False,
        "options": {"temperature": 0.2},
    },
)

print(response.json()["response"])

''' • Ollama 동시성 설정: 기본적으로 Ollama는 한 번에 하나의 요청만 처리합니다. 실시간성을 높이려면 Ollama 서버 실행 시 환경 변수 OLLAMA_NUM_PARALLEL=4를 설정해 병렬 추론을 활성화하세요.'''
