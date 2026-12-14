#!/usr/bin/env bash
# 书籍复本管理 QA 回归编排（需求 10012）
# 临时库启动后端 → API → 并发 → 重启持久化 → 迁移 → 种子；QA_PERF=1 时追加性能抽样。
# 用法：QA_PORT=5001 bash docs/10012/test-scripts/run_qa.sh
# 前置：10012 实现已交付；server/requirements.txt 依赖已安装；未占用端口。
set -euo pipefail

SCRIPT_DIR="$(cd "$(dirname "$0")" && pwd)"
REPO_ROOT="$(cd "$SCRIPT_DIR/../../.." && pwd)"
SERVER_DIR="$REPO_ROOT/server"
PORT="${QA_PORT:-5001}"
BASE_URL="http://127.0.0.1:$PORT"
WORK_DIR="$(mktemp -d "${TMPDIR:-/tmp}/qa10012.XXXXXX")"
DB_PATH="$WORK_DIR/qa.db"
LEGACY_DB="$WORK_DIR/legacy.db"
SEED_DB="$WORK_DIR/seed.db"
PERF_DB="$WORK_DIR/perf.db"
PERSIST_STATE="$WORK_DIR/persistence_state.json"
MIGRATION_STATE="$WORK_DIR/migration_state.json"
SEED_STATE="$WORK_DIR/seed_state.json"
LOG_PATH="$WORK_DIR/server.log"
export TZ="${TZ:-Asia/Shanghai}"

SERVER_PID=""

start_server() {
  local db_path="$1"
  local seed_flag="$2"
  (cd "$SERVER_DIR" && exec env BOOKS_DB_PATH="$db_path" SEED_DEMO_DATA="$seed_flag" \
    FLASK_APP=app.py python3 -m flask run --no-reload --port "$PORT" \
    >>"$LOG_PATH" 2>&1) &
  SERVER_PID=$!
  for _ in $(seq 1 150); do
    if curl -fsS "$BASE_URL/ping" >/dev/null 2>&1; then
      if ! kill -0 "$SERVER_PID" 2>/dev/null; then
        echo "server process exited before ready; log:" >&2
        cat "$LOG_PATH" >&2
        exit 1
      fi
      echo "server ready: db=$db_path seed=$seed_flag pid=$SERVER_PID"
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
    for _ in $(seq 1 50); do
      curl -fsS "$BASE_URL/ping" >/dev/null 2>&1 || return 0
      sleep 0.1
    done
    echo "port $PORT still serving after stop_server" >&2
    exit 1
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

echo "== 1. 功能与并发（空库，关闭种子） =="
start_server "$DB_PATH" 0
python3 "$SCRIPT_DIR/api_qa.py" --base-url "$BASE_URL"
python3 "$SCRIPT_DIR/concurrency_qa.py" --base-url "$BASE_URL" \
  --add-threads "${QA_ADD_THREADS:-100}"

echo "== 2. 重启持久化 =="
python3 "$SCRIPT_DIR/persistence_qa.py" --mode prepare \
  --base-url "$BASE_URL" --state "$PERSIST_STATE"
stop_server
start_server "$DB_PATH" 0
python3 "$SCRIPT_DIR/persistence_qa.py" --mode verify \
  --base-url "$BASE_URL" --state "$PERSIST_STATE"
stop_server

echo "== 3. 存量迁移（旧结构 DB） =="
python3 "$SCRIPT_DIR/migration_qa.py" --mode build --db "$LEGACY_DB" \
  --state "$MIGRATION_STATE" --force
start_server "$LEGACY_DB" 0
python3 "$SCRIPT_DIR/migration_qa.py" --mode verify \
  --base-url "$BASE_URL" --state "$MIGRATION_STATE"
stop_server
start_server "$LEGACY_DB" 0
python3 "$SCRIPT_DIR/migration_qa.py" --mode verify-restart \
  --base-url "$BASE_URL" --state "$MIGRATION_STATE"
stop_server

echo "== 4. 种子数据 =="
start_server "$SEED_DB" 1
python3 "$SCRIPT_DIR/seed_qa.py" --mode verify \
  --base-url "$BASE_URL" --state "$SEED_STATE"
python3 "$SCRIPT_DIR/seed_qa.py" --mode add-book \
  --base-url "$BASE_URL" --state "$SEED_STATE"
stop_server
start_server "$SEED_DB" 1
python3 "$SCRIPT_DIR/seed_qa.py" --mode verify-restart \
  --base-url "$BASE_URL" --state "$SEED_STATE"
stop_server

if [ "${QA_PERF:-0}" = "1" ]; then
  echo "== 5. 性能抽样 =="
  python3 "$SCRIPT_DIR/perf_qa.py" --mode seed --db "$PERF_DB"
  start_server "$PERF_DB" 0
  python3 "$SCRIPT_DIR/perf_qa.py" --mode measure --base-url "$BASE_URL"
  stop_server
fi

echo "ALL QA CHECKS PASSED"
