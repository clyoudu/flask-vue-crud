#!/usr/bin/env bash
# 书籍管理 QA 回归编排：临时库启动后端 → API 用例 → 并发 → 重启持久化。
# 用法：QA_PORT=5001 bash docs/10011/test-scripts/run_qa.sh
# 前置：前后端实现已交付；server/requirements.txt 依赖已安装。
set -euo pipefail

SCRIPT_DIR="$(cd "$(dirname "$0")" && pwd)"
REPO_ROOT="$(cd "$SCRIPT_DIR/../../.." && pwd)"
SERVER_DIR="$REPO_ROOT/server"
PORT="${QA_PORT:-5001}"
BASE_URL="http://127.0.0.1:$PORT"
WORK_DIR="$(mktemp -d "${TMPDIR:-/tmp}/qa-books.XXXXXX")"
DB_PATH="$WORK_DIR/qa_books.db"
STATE_PATH="$WORK_DIR/persistence_state.json"
LOG_PATH="$WORK_DIR/server.log"

export BOOKS_DB_PATH="$DB_PATH"
export SEED_DEMO_DATA=0
export FLASK_APP=app.py

SERVER_PID=""

start_server() {
  (cd "$SERVER_DIR" && python3 -m flask run --no-reload --port "$PORT" >>"$LOG_PATH" 2>&1) &
  SERVER_PID=$!
  for _ in $(seq 1 100); do
    if curl -fsS "$BASE_URL/ping" >/dev/null 2>&1; then
      echo "server ready: $BASE_URL (pid=$SERVER_PID, db=$DB_PATH)"
      return 0
    fi
    sleep 0.2
  done
  echo "server failed to start; log:" >&2
  cat "$LOG_PATH" >&2
  exit 1
}

stop_server() {
  if [ -n "$SERVER_PID" ]; then
    kill "$SERVER_PID" 2>/dev/null || true
    wait "$SERVER_PID" 2>/dev/null || true
    SERVER_PID=""
  fi
}

cleanup() {
  stop_server
  if [ "${QA_KEEP_TMP:-0}" = "1" ]; then
    echo "kept work dir: $WORK_DIR"
  else
    rm -rf "$WORK_DIR"
  fi
}
trap cleanup EXIT

start_server

echo "== API 功能用例 =="
python3 "$SCRIPT_DIR/api_qa.py" --base-url "$BASE_URL"

echo "== 并发借还 =="
python3 "$SCRIPT_DIR/concurrency_qa.py" --base-url "$BASE_URL"

echo "== 持久化 prepare =="
python3 "$SCRIPT_DIR/persistence_qa.py" --mode prepare \
  --base-url "$BASE_URL" --state "$STATE_PATH"

echo "== 重启服务 =="
stop_server
start_server

echo "== 持久化 verify =="
python3 "$SCRIPT_DIR/persistence_qa.py" --mode verify \
  --base-url "$BASE_URL" --state "$STATE_PATH"

echo "ALL QA CHECKS PASSED"
