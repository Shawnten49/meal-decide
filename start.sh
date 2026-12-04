#!/usr/bin/env bash

set -euo pipefail

APP_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
PID_FILE="$APP_DIR/.meal_decide.pid"
PORT_FILE="$APP_DIR/.meal_decide.port"
LOG_FILE="$APP_DIR/.meal_decide.log"
VENV_DIR="$APP_DIR/.venv"

# 避免继承其他项目设置的包路径，确保依赖只从本项目的虚拟环境加载。
unset PYTHONPATH PYTHONHOME
export PYTHONNOUSERSITE=1

usage() {
    echo "用法: ./start.sh [端口号]"
    echo "示例: ./start.sh 8000"
    echo "      PORT=8080 ./start.sh"
}

if [[ "${1:-}" == "-h" || "${1:-}" == "--help" ]]; then
    usage
    exit 0
fi

if [[ $# -gt 1 ]]; then
    usage
    exit 1
fi

APP_PORT="${1:-${PORT:-8000}}"
if [[ ! "$APP_PORT" =~ ^[0-9]+$ ]] || (( APP_PORT < 1 || APP_PORT > 65535 )); then
    echo "启动失败：端口号必须是 1 到 65535 之间的整数。"
    exit 1
fi

if [[ ! -f "$APP_DIR/main.py" ]]; then
    echo "启动失败：未找到 $APP_DIR/main.py。"
    exit 1
fi

if [[ -f "$PID_FILE" ]]; then
    EXISTING_PID="$(tr -d '[:space:]' < "$PID_FILE")"
    if [[ "$EXISTING_PID" =~ ^[0-9]+$ ]] && kill -0 "$EXISTING_PID" 2>/dev/null; then
        EXISTING_PORT="未知"
        if [[ -f "$PORT_FILE" ]]; then
            EXISTING_PORT="$(tr -d '[:space:]' < "$PORT_FILE")"
        fi
        echo "应用已经在运行，PID: ${EXISTING_PID}，端口: ${EXISTING_PORT}。"
        echo "如需更换端口，请先执行 ./stop.sh。"
        exit 0
    fi
    rm -f "$PID_FILE" "$PORT_FILE"
fi

if command -v lsof >/dev/null 2>&1 && \
    lsof -nP -iTCP:"$APP_PORT" -sTCP:LISTEN >/dev/null 2>&1; then
    echo "启动失败：端口 ${APP_PORT} 已被其他进程占用。"
    exit 1
fi

find_bootstrap_python() {
    local candidate
    for candidate in python3.13 python3.12 python3.11 python3.10 python3; do
        if command -v "$candidate" >/dev/null 2>&1; then
            command -v "$candidate"
            return 0
        fi
    done
    return 1
}

dependencies_ready() {
    "$1" -c "import aiosqlite, fastapi, uvicorn, jinja2, pydantic" >/dev/null 2>&1
}

find_uv() {
    if command -v uv >/dev/null 2>&1; then
        command -v uv
        return 0
    fi
    if [[ -x "$HOME/.local/bin/uv" ]]; then
        printf '%s\n' "$HOME/.local/bin/uv"
        return 0
    fi
    return 1
}

if [[ -n "${PYTHON_BIN:-}" ]]; then
    if [[ ! -x "$PYTHON_BIN" ]]; then
        echo "启动失败：PYTHON_BIN 指向的 Python 不存在或不可执行：$PYTHON_BIN"
        exit 1
    fi
    APP_PYTHON="$PYTHON_BIN"
    if ! dependencies_ready "$APP_PYTHON"; then
        echo "启动失败：指定的 Python 环境缺少项目依赖。"
        echo "请先执行: cd ${APP_DIR} && uv sync"
        exit 1
    fi
else
    if [[ ! -x "$VENV_DIR/bin/python" ]]; then
        BOOTSTRAP_PYTHON="$(find_bootstrap_python || true)"
        if [[ -z "$BOOTSTRAP_PYTHON" ]]; then
            echo "启动失败：未找到可用于创建项目环境的 Python 3。"
            exit 1
        fi
        echo "首次启动：正在使用 ${BOOTSTRAP_PYTHON} 创建项目虚拟环境..."
        if ! "$BOOTSTRAP_PYTHON" -m venv "$VENV_DIR"; then
            echo "启动失败：无法创建项目虚拟环境 ${VENV_DIR}。"
            exit 1
        fi
    fi

    APP_PYTHON="$VENV_DIR/bin/python"
    if ! dependencies_ready "$APP_PYTHON"; then
        echo "正在安装项目依赖..."
        UV_BIN="$(find_uv || true)"
        if [[ -n "$UV_BIN" ]]; then
            if ! (cd "$APP_DIR" && "$UV_BIN" sync); then
                echo "启动失败：uv sync 执行失败，请检查网络或依赖配置。"
                exit 1
            fi
        else
            if ! "$APP_PYTHON" -m pip install --disable-pip-version-check \
                "fastapi==0.115.6" \
                "pydantic==2.10.4" \
                "jinja2==3.1.5" \
                "uvicorn[standard]==0.34.0" \
                "aiosqlite==0.20.0"; then
                echo "启动失败：项目依赖安装失败，请检查网络或 pip 配置。"
                exit 1
            fi
        fi
        if ! dependencies_ready "$APP_PYTHON"; then
            echo "启动失败：依赖安装完成，但项目环境仍缺少必要模块。"
            exit 1
        fi
    fi
fi

APP_HOST="${APP_HOST:-127.0.0.1}"
RELOAD="${RELOAD:-1}"
UVICORN_ARGS=(
    -m uvicorn main:app
    --host "$APP_HOST"
    --port "$APP_PORT"
)

if [[ "$RELOAD" == "1" ]]; then
    UVICORN_ARGS+=(--reload)
elif [[ "$RELOAD" != "0" ]]; then
    echo "启动失败：RELOAD 只能是 0 或 1。"
    exit 1
fi

cd "$APP_DIR"

if [[ "${MEAL_DECIDE_FOREGROUND:-0}" == "1" ]]; then
    echo "今天吃啥已以前台模式启动。"
    printf '%s\n' "$$" >"$PID_FILE"
    printf '%s\n' "$APP_PORT" >"$PORT_FILE"
    exec "$APP_PYTHON" "${UVICORN_ARGS[@]}"
fi

nohup "$APP_PYTHON" "${UVICORN_ARGS[@]}" >"$LOG_FILE" 2>&1 &
APP_PID=$!

printf '%s\n' "$APP_PID" >"$PID_FILE"
printf '%s\n' "$APP_PORT" >"$PORT_FILE"

health_check() {
    local health_url="http://127.0.0.1:$APP_PORT/health"
    if command -v curl >/dev/null 2>&1; then
        curl --silent --fail --max-time 1 "$health_url" >/dev/null 2>&1
    else
        "$APP_PYTHON" -c \
            "import urllib.request; urllib.request.urlopen('$health_url', timeout=1)" \
            >/dev/null 2>&1
    fi
}

READY=0
for ((attempt = 1; attempt <= 50; attempt++)); do
    if health_check; then
        READY=1
        break
    fi
    if ! kill -0 "$APP_PID" 2>/dev/null; then
        break
    fi
    sleep 0.2
done

if [[ "$READY" != "1" ]]; then
    if kill -0 "$APP_PID" 2>/dev/null; then
        kill "$APP_PID" 2>/dev/null || true
    fi
    rm -f "$PID_FILE" "$PORT_FILE"
    echo "启动失败：服务未能通过健康检查。"
    echo "最近日志："
    tail -n 30 "$LOG_FILE" 2>/dev/null || true
    exit 1
fi

echo "今天吃啥已启动。"
echo "访问地址: http://127.0.0.1:${APP_PORT}/"
echo "API 文档: http://127.0.0.1:${APP_PORT}/docs"
echo "进程 PID: ${APP_PID}"
echo "运行日志: ${LOG_FILE}"
