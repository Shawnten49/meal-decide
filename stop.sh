#!/usr/bin/env bash

set -euo pipefail

APP_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
PID_FILE="$APP_DIR/.meal_decide.pid"
PORT_FILE="$APP_DIR/.meal_decide.port"

if [[ ! -f "$PID_FILE" ]]; then
    echo "今天吃啥没有正在运行的实例。"
    rm -f "$PORT_FILE"
    exit 0
fi

APP_PID="$(tr -d '[:space:]' < "$PID_FILE")"
APP_PORT="未知"
if [[ -f "$PORT_FILE" ]]; then
    APP_PORT="$(tr -d '[:space:]' < "$PORT_FILE")"
fi

if [[ ! "$APP_PID" =~ ^[0-9]+$ ]]; then
    echo "PID 文件内容无效，已清理。"
    rm -f "$PID_FILE" "$PORT_FILE"
    exit 1
fi

if ! kill -0 "$APP_PID" 2>/dev/null; then
    echo "进程 ${APP_PID} 已不存在，已清理 PID 文件。"
    rm -f "$PID_FILE" "$PORT_FILE"
    exit 0
fi

PROCESS_COMMAND="$(ps -p "$APP_PID" -o command= 2>/dev/null || true)"
if [[ "$PROCESS_COMMAND" != *"uvicorn"* || "$PROCESS_COMMAND" != *"main:app"* ]]; then
    echo "安全校验失败：PID ${APP_PID} 不是本应用的 uvicorn 进程。"
    echo "为避免误杀其他程序，已拒绝停止。请检查 PID 文件后手动处理。"
    exit 1
fi

CHILD_PIDS="$(pgrep -P "$APP_PID" 2>/dev/null || true)"
echo "正在停止今天吃啥，PID: ${APP_PID}，端口: ${APP_PORT}。"
kill "$APP_PID"

for ((attempt = 1; attempt <= 50; attempt++)); do
    if ! kill -0 "$APP_PID" 2>/dev/null; then
        break
    fi
    sleep 0.1
done

if kill -0 "$APP_PID" 2>/dev/null; then
    echo "进程未在预期时间内退出，正在强制停止。"
    kill -9 "$APP_PID" 2>/dev/null || true
fi

if [[ -n "$CHILD_PIDS" ]]; then
    for child_pid in $CHILD_PIDS; do
        if kill -0 "$child_pid" 2>/dev/null; then
            kill "$child_pid" 2>/dev/null || true
        fi
    done
fi

rm -f "$PID_FILE" "$PORT_FILE"
echo "今天吃啥已关闭。"
