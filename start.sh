#!/bin/bash
# Auto News 서버 시작 스크립트

SCRIPT_DIR="$(cd "$(dirname "$0")" && pwd)"
cd "$SCRIPT_DIR"

echo "========================================"
echo "  Auto News — 실시간 경제 대시보드"
echo "  http://localhost:8000"
echo "========================================"

# venv 없으면 생성
if [ ! -d ".venv" ]; then
    echo "가상환경 생성 중..."
    python3 -m venv .venv
    .venv/bin/pip install -r requirements.txt -q
fi

# 서버 실행
.venv/bin/python run.py
