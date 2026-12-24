#!/bin/sh


# 1. 현재 실행 중인 스크립트가 위치한 디렉터리 (예: .../Prometheus-monitoring-exporter/Gradio/Kibana)
SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"

# 2. 한 단계 상위 디렉터리 (예: .../Prometheus-monitoring-exporter/Gradio)
PARENT_DIR="$(dirname "$SCRIPT_DIR")"

# 3. 두 단계 상위 디렉터리 = 프로젝트 루트 (예: .../Prometheus-monitoring-exporter)
PROJECT_ROOT="$(cd "$SCRIPT_DIR/../.." && pwd)"

# echo "스크립트 위치: $SCRIPT_DIR"
# echo "1단계 상위: $PARENT_DIR"
# echo "프로젝트 루트: $PROJECT_ROOT"

# cat << 'EOF'
cat << EOF
+--------------------------------------------------+
| 실행경로 (Execution Path)                         |
| - 스크립트 위치: ${SCRIPT_DIR}                       
| - 1단계 상위: ${PARENT_DIR}   
| - 프로젝트 루트: ${PROJECT_ROOT}   
+--------------------------------------------------+
EOF


# export PATH="/c/Users/euiyoung.hwang/AppData/Local/anaconda3:$PATH"
export PATH="$PROJECT_ROOT/AppData/Local/anaconda3:$PATH"
python --version

# GHA CLI Install (Required)
# - mac : brew install gh

# Window (GHA Runner is running)
# /c/Users/euiyoung.hwang/actions-runner/run.cmd
$PROJECT_ROOT/actions-runner/run.cmd