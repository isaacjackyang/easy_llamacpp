#!/usr/bin/env python
"""Single-file Windows GUI for monitoring local PYTHON THINKER services."""

from __future__ import annotations

import argparse
import json
import os
import re
import shlex
import socket
import subprocess
import sys
import threading
import urllib.error
import urllib.request
import webbrowser
from dataclasses import asdict, dataclass, field
from datetime import datetime
from pathlib import Path
from typing import Any

import tkinter as tk
from tkinter import ttk


USER_HOME = Path(os.environ.get("USERPROFILE", str(Path.home())))
HERMES_HOME = USER_HOME / "AppData" / "Local" / "hermes"
PROJECT_ROOT = Path(__file__).resolve().parent
EASY_LOGS = PROJECT_ROOT / "logs"
JSON_ROOT = PROJECT_ROOT / "json"
MONITOR_LAYOUT_FILE = JSON_ROOT / "monitor-layout.json"
DEFAULT_REFRESH_MS = 5000
DEFAULT_TIMEOUT = 2.0
CREATE_NO_WINDOW = getattr(subprocess, "CREATE_NO_WINDOW", 0)
POWERSHELL_EXE = str(
    Path(os.environ.get("SystemRoot", r"C:\Windows"))
    / "System32"
    / "WindowsPowerShell"
    / "v1.0"
    / "powershell.exe"
)
CMD_EXE = os.environ.get("ComSpec", r"C:\Windows\System32\cmd.exe")
HERMES_EXE = HERMES_HOME / "hermes-agent" / "venv" / "Scripts" / "hermes.exe"
HERMES_GATEWAY_CMD = HERMES_HOME / "gateway-service" / "Hermes_Gateway.cmd"
DEFAULT_CARD_ORDER = ["llama", "dashboard", "gateway", "hermes", "tts", "asr"]


@dataclass
class ServiceStatus:
    key: str
    title_zh: str
    title_en: str
    state: str
    summary_zh: str
    summary_en: str
    compact_details: list[str] = field(default_factory=list)
    details: list[str] = field(default_factory=list)
    updated_at: str = ""


def bi(zh: str, en: str) -> str:
    return f"{zh}\n{en}"


def choose_text(zh: str, en: str, language: str) -> str:
    if language == "zh":
        return zh
    if language == "en":
        return en
    if zh == en:
        return zh
    return bi(zh, en)


def choose_bilingual_value(value: str, language: str) -> str:
    parts = str(value).splitlines()
    if len(parts) >= 2:
        return choose_text(parts[0], parts[1], language)
    return str(value)


def is_command_detail(value: str) -> bool:
    return str(value).startswith(("命令列:", "Command:"))


def iso_now() -> str:
    return datetime.now().strftime("%Y-%m-%d %H:%M:%S")


def decode_bytes(value: bytes) -> str:
    for encoding in ("utf-8", "cp950", "utf-8-sig", "utf-16-le", sys.getdefaultencoding()):
        try:
            return value.decode(encoding)
        except UnicodeDecodeError:
            continue
    return value.decode("utf-8", errors="replace")


def read_json_file(path: Path) -> Any:
    for encoding in ("utf-8", "utf-8-sig"):
        try:
            return json.loads(path.read_text(encoding=encoding))
        except OSError:
            return None
        except json.JSONDecodeError:
            continue
    return None


def read_text_tail(path: Path, max_lines: int = 20) -> list[str]:
    try:
        return path.read_text(encoding="utf-8", errors="replace").splitlines()[-max_lines:]
    except OSError:
        return []


def basename(value: str) -> str:
    return Path(value).name if value else "-"


def format_ts(value: Any) -> str:
    if value in (None, "", 0):
        return "-"
    try:
        if isinstance(value, (int, float)):
            return datetime.fromtimestamp(value).strftime("%Y-%m-%d %H:%M:%S")
        return datetime.fromisoformat(str(value).replace("Z", "+00:00")).strftime("%Y-%m-%d %H:%M:%S")
    except Exception:
        return str(value)


def detail(label_zh: str, value_zh: str, label_en: str | None = None, value_en: str | None = None) -> str:
    actual_label_en = label_en or label_zh
    actual_value_en = value_en if value_en is not None else value_zh
    return bi(f"{label_zh}: {value_zh}", f"{actual_label_en}: {actual_value_en}")


def run_powershell_json(command: str) -> list[dict[str, Any]]:
    try:
        result = subprocess.run(
            [POWERSHELL_EXE, "-NoProfile", "-Command", command],
            capture_output=True,
            text=False,
            timeout=20,
            check=False,
            creationflags=CREATE_NO_WINDOW,
        )
    except OSError:
        return []

    if result.returncode != 0:
        return []

    payload = decode_bytes(result.stdout).strip()
    if not payload:
        return []

    try:
        data = json.loads(payload)
    except json.JSONDecodeError:
        return []

    if isinstance(data, dict):
        return [data]
    if isinstance(data, list):
        return [item for item in data if isinstance(item, dict)]
    return []


def get_process_rows() -> list[dict[str, Any]]:
    command = (
        "@(Get-CimInstance Win32_Process "
        "| Where-Object { $_.Name -in @('python.exe','pythonw.exe','hermes.exe','llama-server.exe','powershell.exe') } "
        "| Select-Object ProcessId, ParentProcessId, Name, CommandLine, ExecutablePath) | ConvertTo-Json -Compress"
    )
    return run_powershell_json(command)


def get_listener_rows() -> list[dict[str, Any]]:
    command = (
        "@(Get-NetTCPConnection -State Listen -ErrorAction SilentlyContinue "
        "| Where-Object { $_.LocalPort -in @(8080,9119,7101,7201) } "
        "| Select-Object LocalAddress, LocalPort, OwningProcess, State) | ConvertTo-Json -Compress"
    )
    return run_powershell_json(command)


def process_by_pid(process_rows: list[dict[str, Any]]) -> dict[int, dict[str, Any]]:
    output: dict[int, dict[str, Any]] = {}
    for row in process_rows:
        pid = row.get("ProcessId")
        if isinstance(pid, int):
            output[pid] = row
    return output


def listeners_by_port(listener_rows: list[dict[str, Any]]) -> dict[int, dict[str, Any]]:
    output: dict[int, dict[str, Any]] = {}
    for row in listener_rows:
        port = row.get("LocalPort")
        if isinstance(port, int):
            output[port] = row
    return output


def find_processes(process_rows: list[dict[str, Any]], *patterns: str) -> list[dict[str, Any]]:
    lowered = [pattern.lower() for pattern in patterns if pattern]
    matches: list[dict[str, Any]] = []
    for row in process_rows:
        cmd = str(row.get("CommandLine") or "").lower()
        if all(pattern in cmd for pattern in lowered):
            matches.append(row)
    return matches


def http_probe(url: str, timeout: float = DEFAULT_TIMEOUT) -> str:
    request = urllib.request.Request(url, method="GET")
    try:
        with urllib.request.urlopen(request, timeout=timeout) as response:
            return f"HTTP {response.status}"
    except urllib.error.HTTPError as exc:
        return f"HTTP {exc.code}"
    except Exception as exc:
        return f"ERR {exc.__class__.__name__}"


def tcp_probe(host: str, port: int, timeout: float = DEFAULT_TIMEOUT) -> str:
    try:
        with socket.create_connection((host, port), timeout=timeout):
            return "TCP OK"
    except Exception as exc:
        return f"ERR {exc.__class__.__name__}"


def extract_flag(args: list[str], name: str) -> str:
    try:
        index = args.index(name)
    except ValueError:
        return ""
    return str(args[index + 1]) if index + 1 < len(args) else ""


def summarize_platforms(platforms: dict[str, Any]) -> tuple[str, str]:
    zh_parts = []
    en_parts = []
    for key, value in sorted(platforms.items()):
        if not isinstance(value, dict):
            continue
        state = str(value.get("state", "?"))
        zh_parts.append(f"{key}={state}")
        en_parts.append(f"{key}={state}")
    return (", ".join(zh_parts) if zh_parts else "-", ", ".join(en_parts) if en_parts else "-")


def parse_llama_activity(stderr_lines: list[str]) -> tuple[str, str]:
    for line in reversed(stderr_lines):
        if "slot print_timing" in line:
            match = re.search(r"task\s+(\d+).+n_decoded =\s+(\d+)", line)
            if match:
                return (
                    f"正在解碼 task {match.group(1)}，已產生 {match.group(2)} tokens",
                    f"Currently decoding task {match.group(1)} with {match.group(2)} tokens decoded",
                )
            return ("stderr 顯示目前仍有解碼活動", "stderr shows active decoding")
        if "request cancelled" in line:
            return ("最近有請求被取消或逾時", "Recent client timeout or cancellation detected")
        if "server is listening" in line:
            return ("最近狀態顯示服務已開始監聽", "Recent state shows the server is listening")
    return ("最近沒有明顯活動", "No obvious recent activity")


def check_llama(process_rows: list[dict[str, Any]], listener_rows: list[dict[str, Any]]) -> ServiceStatus:
    owner = read_json_file(EASY_LOGS / "llama-runtime-owner.json") or {}
    by_pid = process_by_pid(process_rows)
    by_port = listeners_by_port(listener_rows)
    port_row = by_port.get(8080)
    server_pid = owner.get("server_pid") if isinstance(owner, dict) else None
    proc = by_pid.get(server_pid) if isinstance(server_pid, int) else None
    stderr_lines = read_text_tail(EASY_LOGS / "llama-server.stderr.log", max_lines=25)
    activity_zh, activity_en = parse_llama_activity(stderr_lines)
    probe = http_probe("http://127.0.0.1:8080/v1/models")

    model_path = str(owner.get("model_path") or "")
    mmproj_path = str(owner.get("mmproj_path") or "")
    args = owner.get("server_args") if isinstance(owner.get("server_args"), list) else []
    ctx_size = extract_flag([str(item) for item in args], "--ctx-size")

    if port_row and probe.startswith("HTTP"):
        state = "ok"
        summary_zh = f"8080 正在服務，模型是 {basename(model_path)}"
        summary_en = f"Listening on 8080 with model {basename(model_path)}"
    elif port_row or proc:
        state = "warn"
        summary_zh = "程序存在，但 API 尚未完全就緒"
        summary_en = "Process exists but API readiness is incomplete"
    else:
        state = "down"
        summary_zh = "本機 8080 沒有偵測到 llama.cpp listener"
        summary_en = "No local llama.cpp listener on 8080"

    compact = [
        detail("PID", str(server_pid or "-"), "PID"),
        detail("模型", basename(model_path), "Model", basename(model_path)),
        detail("API 探測", probe, "API probe", probe),
        detail("活動", activity_zh, "Activity", activity_en),
    ]
    details = compact + [
        detail("Mmproj", basename(mmproj_path) if mmproj_path else "none", "Mmproj", basename(mmproj_path) if mmproj_path else "none"),
        detail("上下文", ctx_size or "-", "Context", ctx_size or "-"),
    ]
    if proc:
        details.append(detail("命令列", str(proc.get("CommandLine", "-")), "Command", str(proc.get("CommandLine", "-"))))

    return ServiceStatus(
        key="llama",
        title_zh="llama.cpp 服務",
        title_en="llama.cpp Service",
        state=state,
        summary_zh=summary_zh,
        summary_en=summary_en,
        compact_details=compact,
        details=details,
        updated_at=iso_now(),
    )


def check_dashboard(listener_rows: list[dict[str, Any]]) -> ServiceStatus:
    by_port = listeners_by_port(listener_rows)
    port_row = by_port.get(9119)
    probe = http_probe("http://127.0.0.1:9119/")

    if port_row and probe.startswith("HTTP"):
        state = "ok"
        summary_zh = "Dashboard 正常服務於 9119"
        summary_en = "Dashboard is serving normally on 9119"
    elif port_row:
        state = "warn"
        summary_zh = "Dashboard port 已開，但 HTTP 探測未完成"
        summary_en = "Dashboard port is open but HTTP probing is incomplete"
    else:
        state = "down"
        summary_zh = "Dashboard 沒有監聽 9119"
        summary_en = "Dashboard is not listening on 9119"

    compact = [
        detail("Listener PID", str(port_row.get("OwningProcess")) if port_row else "-", "Listener PID", str(port_row.get("OwningProcess")) if port_row else "-"),
        detail("HTTP 探測", probe, "HTTP probe", probe),
    ]
    details = compact + [detail("網址", "http://127.0.0.1:9119", "URL", "http://127.0.0.1:9119")]

    return ServiceStatus(
        key="dashboard",
        title_zh="Hermes 儀表板",
        title_en="Hermes Dashboard",
        state=state,
        summary_zh=summary_zh,
        summary_en=summary_en,
        compact_details=compact,
        details=details,
        updated_at=iso_now(),
    )


def check_gateway(process_rows: list[dict[str, Any]]) -> ServiceStatus:
    gateway_state = read_json_file(HERMES_HOME / "gateway_state.json") or {}
    by_pid = process_by_pid(process_rows)
    pid = gateway_state.get("pid") if isinstance(gateway_state, dict) else None
    proc = by_pid.get(pid) if isinstance(pid, int) else None
    gateway_processes = find_processes(process_rows, "hermes_cli.main gateway")
    platforms = gateway_state.get("platforms") if isinstance(gateway_state.get("platforms"), dict) else {}
    platforms_zh, platforms_en = summarize_platforms(platforms)
    gateway_state_name = str(gateway_state.get("gateway_state") or "unknown")
    active_agents = gateway_state.get("active_agents", "-")

    if proc and gateway_state_name == "running":
        state = "ok"
        summary_zh = f"Gateway 正在運行，active_agents={active_agents}"
        summary_en = f"Gateway running, active_agents={active_agents}"
    elif proc or gateway_processes or gateway_state:
        state = "warn"
        summary_zh = f"Gateway 有跡象存在，但狀態是 {gateway_state_name}"
        summary_en = f"Gateway hints exist but state is {gateway_state_name}"
    else:
        state = "down"
        summary_zh = "沒有偵測到 gateway process 或狀態檔"
        summary_en = "No gateway process or state file found"

    compact = [
        detail("PID", str(pid or "-"), "PID"),
        detail("Gateway 狀態", gateway_state_name, "gateway_state", gateway_state_name),
        detail("平台連線", platforms_zh, "platforms", platforms_en),
    ]
    details = compact + [
        detail("活躍代理數", str(active_agents), "active_agents", str(active_agents)),
        detail("更新時間", format_ts(gateway_state.get("updated_at")), "updated_at", format_ts(gateway_state.get("updated_at"))),
    ]
    if proc:
        details.append(detail("命令列", str(proc.get("CommandLine", "-")), "Command", str(proc.get("CommandLine", "-"))))

    return ServiceStatus(
        key="gateway",
        title_zh="Hermes Gateway",
        title_en="Hermes Gateway",
        state=state,
        summary_zh=summary_zh,
        summary_en=summary_en,
        compact_details=compact,
        details=details,
        updated_at=iso_now(),
    )


def check_hermes_main(process_rows: list[dict[str, Any]]) -> ServiceStatus:
    hermes_bins = [row for row in process_rows if str(row.get("Name")) == "hermes.exe"]
    run_agents = find_processes(process_rows, "run_agent.py")
    dashboards = find_processes(process_rows, "dashboard")

    if hermes_bins or run_agents or dashboards:
        state = "ok"
        summary_zh = f"Hermes 主入口存在：hermes={len(hermes_bins)}，run_agent={len(run_agents)}"
        summary_en = f"Hermes main entry found: hermes={len(hermes_bins)}, run_agent={len(run_agents)}"
    else:
        state = "down"
        summary_zh = "目前沒有看到 Hermes 主入口程序"
        summary_en = "No Hermes main-entry process is visible right now"

    compact = [
        detail("hermes.exe 數量", str(len(hermes_bins)), "hermes.exe count", str(len(hermes_bins))),
        detail("run_agent 數量", str(len(run_agents)), "run_agent count", str(len(run_agents))),
        detail("dashboard 命令數量", str(len(dashboards)), "dashboard command count", str(len(dashboards))),
    ]
    details = compact + [
        bi(
            "這張卡代表 Hermes 主入口；Start/Stop 會呼叫 start.cmd / stop.cmd。",
            "This card represents the Hermes main entry; Start/Stop uses start.cmd / stop.cmd.",
        )
    ]
    for row in (hermes_bins + run_agents)[:3]:
        details.append(detail("命令列", str(row.get("CommandLine", "-")), "Command", str(row.get("CommandLine", "-"))))

    return ServiceStatus(
        key="hermes",
        title_zh="Hermes 主入口",
        title_en="Hermes Main Entry",
        state=state,
        summary_zh=summary_zh,
        summary_en=summary_en,
        compact_details=compact,
        details=details,
        updated_at=iso_now(),
    )


def check_worker(
    key: str,
    title_zh: str,
    title_en: str,
    port: int,
    expected_pid: int | None,
    command_hint: str,
    process_rows: list[dict[str, Any]],
    listener_rows: list[dict[str, Any]],
    registry_row: dict[str, Any] | None,
) -> ServiceStatus:
    by_pid = process_by_pid(process_rows)
    by_port = listeners_by_port(listener_rows)
    port_row = by_port.get(port)
    proc = by_pid.get(expected_pid) if expected_pid else None
    if not proc and port_row:
        proc = by_pid.get(port_row.get("OwningProcess"))
    if not proc:
        matches = find_processes(process_rows, command_hint)
        proc = matches[0] if matches else None

    probe = http_probe(f"http://127.0.0.1:{port}/")
    tcp = tcp_probe("127.0.0.1", port)
    cmd = ""
    if proc:
        cmd = str(proc.get("CommandLine") or "")
    elif registry_row:
        cmd = str(registry_row.get("command") or "")

    checkpoint_match = re.search(r"--checkpoint\s+([^\s]+)", cmd)
    checkpoint = checkpoint_match.group(1) if checkpoint_match else "-"

    if port_row and (probe.startswith("HTTP") or tcp == "TCP OK"):
        state = "ok"
        summary_zh = f"{title_zh} 正在監聽 {port}"
        summary_en = f"{title_en} is listening on {port}"
    elif port_row or proc or registry_row:
        state = "warn"
        summary_zh = f"{title_zh} 只有部分存活訊號"
        summary_en = f"Only partial {title_en} signals were found"
    else:
        state = "down"
        summary_zh = f"沒有偵測到 {title_zh} 在 {port} 的 listener"
        summary_en = f"No {title_en} listener was found on {port}"

    compact = [
        detail("Listener PID", str(port_row.get("OwningProcess")) if port_row else "-", "Listener PID", str(port_row.get("OwningProcess")) if port_row else "-"),
        detail("Checkpoint", checkpoint, "Checkpoint", checkpoint),
        detail("TCP 探測", tcp, "TCP probe", tcp),
    ]
    details = compact + [
        detail("Registry PID", str(expected_pid or "-"), "Registry PID", str(expected_pid or "-")),
        detail("HTTP 探測", probe, "HTTP probe", probe),
        detail("啟動時間", format_ts(registry_row.get("started_at") if registry_row else None), "Started", format_ts(registry_row.get("started_at") if registry_row else None)),
    ]
    if cmd:
        details.append(detail("命令列", cmd, "Command", cmd))

    return ServiceStatus(
        key=key,
        title_zh=title_zh,
        title_en=title_en,
        state=state,
        summary_zh=summary_zh,
        summary_en=summary_en,
        compact_details=compact,
        details=details,
        updated_at=iso_now(),
    )


def get_registry_row(kind: str) -> dict[str, Any] | None:
    process_registry = read_json_file(HERMES_HOME / "processes.json")
    if not isinstance(process_registry, list):
        return None
    needle = "qwen3_tts_http_api.py" if kind == "tts" else "qwen3_asr_http_worker.py"
    for row in process_registry:
        if not isinstance(row, dict):
            continue
        if needle in str(row.get("command") or ""):
            return row
    return None


def collect_snapshot() -> dict[str, Any]:
    process_rows = get_process_rows()
    listener_rows = get_listener_rows()
    registry_tts = get_registry_row("tts")
    registry_asr = get_registry_row("asr")

    services = [
        check_llama(process_rows, listener_rows),
        check_dashboard(listener_rows),
        check_gateway(process_rows),
        check_hermes_main(process_rows),
        check_worker("tts", "語音合成", "TTS", 7101, int(registry_tts.get("pid")) if registry_tts and isinstance(registry_tts.get("pid"), int) else None, "qwen3_tts_http_api.py", process_rows, listener_rows, registry_tts),
        check_worker("asr", "語音辨識", "ASR", 7201, int(registry_asr.get("pid")) if registry_asr and isinstance(registry_asr.get("pid"), int) else None, "qwen3_asr_http_worker.py", process_rows, listener_rows, registry_asr),
    ]

    counts = {"ok": 0, "warn": 0, "down": 0}
    for service in services:
        counts[service.state] = counts.get(service.state, 0) + 1

    return {
        "collected_at": iso_now(),
        "project_root": str(PROJECT_ROOT),
        "hermes_home": str(HERMES_HOME),
        "counts": counts,
        "services": [asdict(service) for service in services],
    }


def run_hidden(args: list[str], cwd: Path | None = None, env: dict[str, str] | None = None, wait: bool = False) -> tuple[int, str]:
    try:
        if wait:
            completed = subprocess.run(
                args,
                cwd=str(cwd) if cwd else None,
                env=env,
                capture_output=True,
                text=False,
                timeout=60,
                check=False,
                creationflags=CREATE_NO_WINDOW,
            )
            output = "\n".join(part for part in (decode_bytes(completed.stdout).strip(), decode_bytes(completed.stderr).strip()) if part)
            return completed.returncode, output

        subprocess.Popen(args, cwd=str(cwd) if cwd else None, env=env, creationflags=CREATE_NO_WINDOW)
        return 0, ""
    except Exception as exc:
        return 1, str(exc)


def run_hidden_cmd(script_path: Path, cwd: Path | None = None, wait: bool = False) -> tuple[int, str]:
    return run_hidden([CMD_EXE, "/c", str(script_path)], cwd=cwd or script_path.parent, wait=wait)


def taskkill_pids(pids: set[int]) -> tuple[int, str]:
    messages = []
    for pid in sorted(pid for pid in pids if pid > 0):
        code, output = run_hidden(["taskkill.exe", "/PID", str(pid), "/T", "/F"], wait=True)
        messages.append(output or f"taskkill PID {pid} return={code}")
    return 0, "\n".join(messages)


def msys_to_windows(token: str) -> str:
    if re.match(r"^/[a-zA-Z]/", token):
        drive = token[1].upper()
        rest = token[3:].replace("/", "\\")
        return f"{drive}:\\{rest}"
    return token


def normalize_registry_command(command: str) -> tuple[list[str], dict[str, str]]:
    env = os.environ.copy()
    tokens = shlex.split(command, posix=True)
    args: list[str] = []
    for token in tokens:
        if "=" in token and not args and re.match(r"^[A-Za-z_][A-Za-z0-9_]*=", token):
            key, value = token.split("=", 1)
            env[key] = value
            continue
        args.append(msys_to_windows(token))
    return args, env


def get_runtime_pids(port: int | None = None, hints: list[str] | None = None, extra_pids: list[int] | None = None) -> set[int]:
    process_rows = get_process_rows()
    listener_rows = get_listener_rows()
    by_pid = process_by_pid(process_rows)
    by_port = listeners_by_port(listener_rows)
    pids: set[int] = set()

    if port:
        row = by_port.get(port)
        if row and isinstance(row.get("OwningProcess"), int):
            pids.add(int(row["OwningProcess"]))

    if hints:
        for hint in hints:
            for row in find_processes(process_rows, hint):
                pid = row.get("ProcessId")
                if isinstance(pid, int):
                    pids.add(pid)

    if extra_pids:
        for pid in extra_pids:
            if pid in by_pid:
                pids.add(pid)

    return pids


def start_llama() -> str:
    code, output = run_hidden_cmd(PROJECT_ROOT / "Start.cmd", cwd=PROJECT_ROOT)
    if code != 0:
        raise RuntimeError(output or "failed to launch Start.cmd")
    return bi("已開啟 llama.cpp 啟動入口。", "Opened the llama.cpp launcher entry point.")


def stop_llama() -> str:
    code, output = run_hidden_cmd(PROJECT_ROOT / "stop_llamacpp.cmd", cwd=PROJECT_ROOT, wait=True)
    if code != 0:
        raise RuntimeError(output or "failed to stop llama.cpp")
    return bi("已要求停止 llama.cpp。", "Requested llama.cpp shutdown.")


def start_dashboard() -> str:
    if not HERMES_EXE.exists():
        raise RuntimeError(f"missing {HERMES_EXE}")
    code, output = run_hidden([str(HERMES_EXE), "dashboard", "--no-open", "--skip-build"], cwd=HERMES_HOME)
    if code != 0:
        raise RuntimeError(output or "failed to start dashboard")
    return bi("已要求啟動 Hermes Dashboard。", "Requested Hermes Dashboard startup.")


def stop_dashboard() -> str:
    if not HERMES_EXE.exists():
        raise RuntimeError(f"missing {HERMES_EXE}")
    code, output = run_hidden([str(HERMES_EXE), "dashboard", "--stop"], cwd=HERMES_HOME, wait=True)
    if code != 0:
        raise RuntimeError(output or "failed to stop dashboard")
    return bi("已要求停止 Hermes Dashboard。", "Requested Hermes Dashboard shutdown.")


def start_gateway() -> str:
    if not HERMES_GATEWAY_CMD.exists():
        raise RuntimeError(f"missing {HERMES_GATEWAY_CMD}")
    code, output = run_hidden_cmd(HERMES_GATEWAY_CMD, cwd=HERMES_GATEWAY_CMD.parent)
    if code != 0:
        raise RuntimeError(output or "failed to start gateway")
    return bi("已要求啟動 Hermes Gateway。", "Requested Hermes Gateway startup.")


def stop_gateway() -> str:
    if not HERMES_EXE.exists():
        raise RuntimeError(f"missing {HERMES_EXE}")
    code, output = run_hidden([str(HERMES_EXE), "gateway", "stop"], cwd=HERMES_HOME, wait=True)
    if code != 0:
        raise RuntimeError(output or "failed to stop gateway")
    return bi("已要求停止 Hermes Gateway。", "Requested Hermes Gateway shutdown.")


def start_hermes_main() -> str:
    script = HERMES_HOME / "start.cmd"
    if not script.exists():
        raise RuntimeError(f"missing {script}")
    code, output = run_hidden_cmd(script, cwd=HERMES_HOME)
    if code != 0:
        raise RuntimeError(output or "failed to start Hermes main entry")
    return bi("已啟動 Hermes 主入口流程。", "Started the Hermes main-entry flow.")


def stop_hermes_main() -> str:
    script = HERMES_HOME / "stop.cmd"
    if not script.exists():
        raise RuntimeError(f"missing {script}")
    code, output = run_hidden_cmd(script, cwd=HERMES_HOME, wait=True)
    if code != 0:
        raise RuntimeError(output or "failed to stop Hermes main entry")
    return bi("已停止 Hermes 主入口流程。", "Stopped the Hermes main-entry flow.")


def start_worker(kind: str) -> str:
    row = get_registry_row(kind)
    if not row:
        raise RuntimeError(f"no registry command found for {kind}")
    command = str(row.get("command") or "").strip()
    cwd = Path(str(row.get("cwd") or PROJECT_ROOT))
    args, env = normalize_registry_command(command)
    if not args:
        raise RuntimeError(f"registry command for {kind} is empty")
    code, output = run_hidden(args, cwd=cwd, env=env)
    if code != 0:
        raise RuntimeError(output or f"failed to start {kind}")
    if kind == "tts":
        return bi("已要求啟動 TTS 服務。", "Requested TTS startup.")
    return bi("已要求啟動 ASR 服務。", "Requested ASR startup.")


def stop_worker(kind: str) -> str:
    row = get_registry_row(kind)
    extra_pids: list[int] = []
    if row and isinstance(row.get("pid"), int):
        extra_pids.append(int(row["pid"]))
    if kind == "tts":
        pids = get_runtime_pids(port=7101, hints=["qwen3_tts_http_api.py"], extra_pids=extra_pids)
        message = bi("已要求停止 TTS 服務。", "Requested TTS shutdown.")
    else:
        pids = get_runtime_pids(port=7201, hints=["qwen3_asr_http_worker.py"], extra_pids=extra_pids)
        message = bi("已要求停止 ASR 服務。", "Requested ASR shutdown.")
    if not pids:
        return bi("目前沒有對應程序在運行。", "No matching process is currently running.")
    taskkill_pids(pids)
    return message


ACTION_MAP: dict[str, dict[str, Any]] = {
    "llama": {"start": start_llama, "stop": stop_llama},
    "dashboard": {"start": start_dashboard, "stop": stop_dashboard},
    "gateway": {"start": start_gateway, "stop": stop_gateway},
    "hermes": {"start": start_hermes_main, "stop": stop_hermes_main},
    "tts": {"start": lambda: start_worker("tts"), "stop": lambda: stop_worker("tts")},
    "asr": {"start": lambda: start_worker("asr"), "stop": lambda: stop_worker("asr")},
}


def load_card_order() -> list[str]:
    payload = read_json_file(MONITOR_LAYOUT_FILE)
    raw_order = payload.get("card_order") if isinstance(payload, dict) else None
    if not isinstance(raw_order, list):
        return DEFAULT_CARD_ORDER[:]

    order = [str(item) for item in raw_order if str(item) in DEFAULT_CARD_ORDER]
    for key in DEFAULT_CARD_ORDER:
        if key not in order:
            order.append(key)
    return order


def save_card_order(order: list[str]) -> None:
    JSON_ROOT.mkdir(parents=True, exist_ok=True)
    payload = {"card_order": [key for key in order if key in DEFAULT_CARD_ORDER]}
    tmp_path = MONITOR_LAYOUT_FILE.with_suffix(".tmp")
    tmp_path.write_text(json.dumps(payload, ensure_ascii=False, indent=2), encoding="utf-8")
    tmp_path.replace(MONITOR_LAYOUT_FILE)


# Colors are paired with text labels so state is readable without color.
BG, PANEL, LINE = "#0c1119", "#151e2b", "#2b394a"
TEXT, MUTED, ACCENT = "#f1f5fa", "#a5b6cb", "#60dfed"
SURFACE, HOVER, TINT = "#233144", "#324760", "#143943"
STATES = {
    "ok": ("正常", "OK", "#61e4b4", "#12382f"),
    "warn": ("警告", "WARN", "#ffce74", "#403321"),
    "down": ("停止", "DOWN", "#ff9ca8", "#422532"),
    "pending": ("待確認", "Pending", MUTED, SURFACE),
}
FONT = "Microsoft JhengHei UI"


def service_icon(parent: tk.Widget, key: str) -> tk.Canvas:
    """Native line icons, independent of installed symbol fonts."""
    icon = tk.Canvas(parent, width=34, height=34, highlightthickness=0, bg=PANEL)
    icon.create_oval(0, 0, 34, 34, fill=TINT, outline="")

    def line(*xy: int) -> None:
        icon.create_line(*xy, fill=ACCENT, width=2, capstyle="round", joinstyle="round")

    if key == "llama":
        for y in (9, 18):
            icon.create_rectangle(8, y, 26, y + 6, outline=ACCENT, width=2)
            line(12, y + 3, 13, y + 3)
    elif key == "dashboard":
        for x, y in ((9, 9), (19, 9), (9, 19), (19, 19)):
            icon.create_rectangle(x, y, x + 6, y + 6, outline=ACCENT, width=2)
    elif key == "gateway":
        line(17, 13, 17, 17, 10, 17, 10, 21)
        line(17, 17, 24, 17, 24, 21)
        for x, y in ((17, 10), (10, 24), (24, 24)):
            icon.create_oval(x - 3, y - 3, x + 3, y + 3, outline=ACCENT, width=2)
    elif key == "hermes":
        line(9, 11, 15, 17, 9, 23)
        line(17, 23, 25, 23)
    elif key == "tts":
        for i, h in enumerate((2, 6, 9, 4, 7, 2)):
            line(7 + i * 4, 17 - h, 7 + i * 4, 17 + h)
    elif key == "asr":
        icon.create_oval(14, 7, 20, 19, outline=ACCENT, width=2)
        line(10, 16, 11, 20, 14, 22, 17, 23, 20, 22, 23, 20, 24, 16)
        line(17, 23, 17, 27)
    return icon


class MonitorApp:
    def __init__(self, root: tk.Tk) -> None:
        self.root = root
        self.root.title("PYTHON THINKER  ·  服務監看器")
        self.root.geometry(f"{min(1280, root.winfo_screenwidth() - 60)}x{min(840, root.winfo_screenheight() - 100)}")
        self.root.minsize(620, 480)
        self.root.configure(bg=BG)
        self.auto_refresh = tk.BooleanVar(value=True)
        self.stay_on_top = tk.BooleanVar(value=False)
        self.refresh_seconds = tk.StringVar(value="5")
        self.display_mode = tk.StringVar(value="detailed")
        self.language_mode = tk.StringVar(value="zh")
        self.status_text = tk.StringVar()
        self.action_message = ""
        self.refresh_error = ""
        self.translations: list[tuple[tk.Widget, str, str]] = []
        self.card_widgets: dict[str, dict[str, Any]] = {}
        self.card_order = load_card_order()
        self.after_id: str | None = None
        self.snapshot: dict[str, Any] | None = None
        self.busy_services: set[str] = set()
        self.dragging_key: str | None = None
        self.layout_dirty = False
        self.refresh_in_progress = False
        self.pending_refresh = False
        self.current_columns = 1
        self._build_ui()
        self.refresh()

    def t(self, zh: str, en: str) -> str:
        return choose_text(zh, en, self.language_mode.get())

    def tv(self, value: str) -> str:
        return choose_bilingual_value(value, self.language_mode.get())

    def _label(self, widget: tk.Widget, zh: str, en: str) -> None:
        self.translations.append((widget, zh, en))
        widget.configure(text=self.t(zh, en))

    def _change_language(self) -> None:
        for widget, zh, en in self.translations:
            widget.configure(text=self.t(zh, en))
        for i, button in enumerate(self.tools.winfo_children()):
            self.menu.entryconfigure(i, label=button.cget("text").replace("\n", " / "))
        self.root.title("PYTHON THINKER  ·  " + self.t("服務監看器", "Service Monitor").replace("\n", " / "))
        self._layout_toolbar()
        self._render_snapshot()
        self._show_timestamp()

    def _styles(self) -> None:
        style = ttk.Style(self.root)
        style.theme_use("clam")
        style.configure(".", font=(FONT, 10), background=BG, foreground=TEXT)
        for name, base, fg, active in (
            ("TButton", SURFACE, TEXT, HOVER),
            ("Accent.TButton", ACCENT, BG, "#9deef6"),
            ("Stop.TButton", SURFACE, "#ffadb7", "#542738"),
            ("Start.TButton", TINT, ACCENT, "#1d515e"),
            ("Tool.TButton", PANEL, MUTED, SURFACE),
        ):
            style.configure(name, background=base, foreground=fg, anchor="center", padding=(11, 6),
                            borderwidth=1, relief="flat", width=0, focuscolor=fg)
            style.map(name, background=[("disabled", PANEL), ("pressed", LINE), ("active", active)],
                      foreground=[("disabled", "#77899d"), ("pressed", TEXT)],
                      **{k: [("focus", ACCENT), ("disabled", LINE), ("active", active), ("!active", base)]
                         for k in ("bordercolor", "lightcolor", "darkcolor")})
        style.configure("TRadiobutton", padding=(9, 5), anchor="center", relief="flat")
        style.layout("TRadiobutton", [("Radiobutton.padding", {"children": [
            ("Radiobutton.focus", {"children": [("Radiobutton.label", {})]})]})])
        style.map("TRadiobutton", foreground=[("selected", ACCENT), ("active", TEXT), ("!selected", MUTED)],
                  background=[("selected", TINT), ("active", HOVER), ("!selected", PANEL)])
        style.configure("TCheckbutton", foreground=MUTED, background=PANEL, padding=3)
        style.map("TCheckbutton", background=[("active", PANEL)], foreground=[("active", TEXT)],
                  indicatorbackground=[("selected", ACCENT), ("!selected", LINE)],
                  indicatorforeground=[("selected", BG)])
        style.configure("TEntry", fieldbackground=BG, foreground=TEXT, insertcolor=TEXT, padding=4,
                        lightcolor=LINE, darkcolor=LINE, bordercolor=LINE)
        style.map("TEntry", bordercolor=[("focus", ACCENT)])
        style.configure("Vertical.TScrollbar", background=LINE, troughcolor=BG, bordercolor=BG,
                        arrowcolor=MUTED, lightcolor=LINE, darkcolor=LINE, arrowsize=11)
        style.map("Vertical.TScrollbar", background=[("active", HOVER)])

    def _build_ui(self) -> None:
        self._styles()
        top = tk.Frame(self.root, bg=PANEL, padx=22, pady=14)
        top.pack(fill="x")
        top.columnconfigure(0, weight=1)
        brand = tk.Frame(top, bg=PANEL)
        brand.grid(row=0, column=0, sticky="w")
        mark = tk.Canvas(brand, bg=ACCENT, width=38, height=38, highlightthickness=0)
        mark.pack(side="left", padx=(0, 12))
        mark.create_line(4, 20, 11, 20, 15, 9, 21, 29, 26, 15, 29, 20, 34, 20,
                         fill=BG, width=3, joinstyle="round")
        tk.Label(brand, text="PYTHON THINKER", bg=PANEL, fg=ACCENT,
                 font=("Segoe UI", 8, "bold")).pack(anchor="w")
        title = tk.Label(brand, font=(FONT, 15, "bold"), bg=PANEL, fg=TEXT, justify="left")
        title.pack(anchor="w")
        self._label(title, "服務監看器", "Service Monitor")
        self.tools = tk.Frame(top, bg=PANEL)
        self.more = tk.Menubutton(top, bg=SURFACE, fg=TEXT, activebackground=HOVER, activeforeground=TEXT,
                                  font=(FONT, 10), padx=10, pady=6, cursor="hand2", takefocus=True)
        self._label(self.more, "工具 ▾", "Tools ▾")
        self.menu = tk.Menu(self.more, tearoff=False)
        self.more.configure(menu=self.menu)
        for zh, en, command in (
            ("儀表板", "Dashboard", lambda: webbrowser.open("http://127.0.0.1:9119")),
            ("Hermes 記錄", "Hermes logs", lambda: self.open_path(HERMES_HOME / "logs")),
            ("llama 記錄", "llama logs", lambda: self.open_path(EASY_LOGS)),
        ):
            self.menu.add_command(label=zh, command=command)
            button = ttk.Button(self.tools, command=command, cursor="hand2")
            self._label(button, zh, en)
            button.pack(side="left", padx=(0, 8))
        self.refresh_button = ttk.Button(top, command=self.refresh, style="Accent.TButton", cursor="hand2")
        self._label(self.refresh_button, "立即更新", "Refresh")
        self.refresh_button.grid(row=0, column=2, sticky="e", padx=(8, 0))

        bar = tk.Frame(self.root, bg=BG, padx=22, pady=12)
        bar.pack(fill="x")
        bar.columnconfigure(0, weight=1)
        counts = tk.Frame(bar, bg=BG)
        counts.grid(row=0, column=0, sticky="w")
        self.count_labels = {}
        for state in ("ok", "warn", "down"):
            zh, en, fg, _ = STATES[state]
            dot = tk.Canvas(counts, bg=BG, width=12, height=12, highlightthickness=0)
            dot.create_oval(2, 2, 10, 10, fill=fg, outline="")
            dot.pack(side="left")
            label = tk.Label(counts, bg=BG, fg=MUTED)
            self._label(label, zh, en)
            label.pack(side="left", padx=4)
            number = tk.Label(counts, text="–", font=("Segoe UI", 13, "bold"), bg=BG, fg=TEXT)
            number.pack(side="left", padx=(0, 11))
            self.count_labels[state] = number

        self.options = tk.Frame(bar, bg=BG)
        for value, zh, en in (("compact", "精簡", "Compact"), ("detailed", "詳細", "Detailed")):
            button = ttk.Radiobutton(self.options, value=value, variable=self.display_mode,
                                     command=self._render_snapshot, cursor="hand2")
            self._label(button, zh, en)
            button.pack(side="left")
        for value, name in (("zh", "中文"), ("en", "EN"), ("both", "雙語")):
            ttk.Radiobutton(self.options, value=value, variable=self.language_mode, text=name,
                            cursor="hand2", command=self._change_language).pack(side="left", padx=(14 if value == "zh" else 0, 0))

        bottom = tk.Frame(self.root, bg=PANEL, padx=18, pady=9)
        bottom.pack(side="bottom", fill="x")
        bottom.columnconfigure(0, weight=1)
        self.settings = tk.Frame(bottom, bg=PANEL)
        self.settings.grid(row=0, column=1, sticky="e")
        auto = ttk.Checkbutton(self.settings, variable=self.auto_refresh, command=self._schedule_refresh)
        self._label(auto, "自動更新", "Auto refresh")
        auto.pack(side="left")
        interval = ttk.Entry(self.settings, textvariable=self.refresh_seconds, width=5, justify="center")
        interval.pack(side="left", padx=(8, 4))
        self.interval = interval
        interval.bind("<Return>", lambda _: self._schedule_refresh(commit=True))
        interval.bind("<FocusOut>", lambda _: self._schedule_refresh())
        seconds = tk.Label(self.settings, bg=PANEL, fg=MUTED)
        self._label(seconds, "秒", "sec")
        seconds.pack(side="left", padx=(0, 18))
        pin = ttk.Checkbutton(self.settings, variable=self.stay_on_top, command=self._apply_topmost)
        self._label(pin, "視窗置頂", "Always on top")
        pin.pack(side="left")
        self.status = tk.Label(bottom, textvariable=self.status_text, bg=PANEL, fg=MUTED, justify="left")
        self.status.grid(row=0, column=0, sticky="w")
        holder = tk.Frame(self.root, bg=BG)
        holder.pack(fill="both", expand=True, padx=(15, 2), pady=(0, 12))
        self.canvas = tk.Canvas(holder, bg=BG, highlightthickness=0, yscrollincrement=24)
        scrollbar = ttk.Scrollbar(holder, orient="vertical", command=self.canvas.yview)
        self.cards_frame = tk.Frame(self.canvas, bg=BG)
        self.cards_frame.bind("<Configure>", lambda _: self.canvas.configure(scrollregion=self.canvas.bbox("all")))
        self.canvas_window_id = self.canvas.create_window((0, 0), window=self.cards_frame, anchor="nw")
        self.canvas.configure(yscrollcommand=scrollbar.set)
        scrollbar.pack(side="right", fill="y")
        self.canvas.pack(side="left", fill="both", expand=True)
        self.canvas.bind("<Configure>", self._on_canvas_configure)
        self.root.bind("<MouseWheel>", self._on_mousewheel)
        self.root.bind("<F5>", lambda _: self.refresh())
        self.root.bind("<ButtonRelease-1>", self._on_card_drag_end, add="+")
        self._layout_toolbar()
        self.root.bind("<Configure>", self._on_resize)
        for key in self.card_order:
            self._create_card(key)
        self._reflow_cards()
        self._render_snapshot()

    def _on_resize(self, event: tk.Event) -> None:
        if event.widget == self.root and event.width != self.layout_width:
            self._layout_toolbar()

    def _layout_toolbar(self) -> None:
        width = self.layout_width = self.root.winfo_width()
        if width < 800:
            self.tools.grid_remove()
            self.more.grid(row=0, column=1, sticky="e")
        else:
            self.more.grid_remove()
            self.tools.grid(row=0, column=1, sticky="e")
        stacked = width < 650 and self.language_mode.get() != "zh"
        self.options.grid(row=int(stacked), column=0 if stacked else 1, sticky="w", pady=(6 if stacked else 0, 0))
        self.status.configure(wraplength=max(200, width - 390))

    def _create_card(self, key: str) -> None:
        frame = tk.Frame(self.cards_frame, bg=PANEL, padx=15, pady=14,
                         highlightthickness=1, highlightbackground=LINE)
        frame.columnconfigure(0, weight=1)
        frame.rowconfigure(2, weight=1)
        header = tk.Frame(frame, bg=PANEL)
        header.grid(row=0, column=0, sticky="ew")
        header.columnconfigure(1, weight=1)
        service_icon(header, key).grid(row=0, column=0, padx=(0, 9))
        title = tk.Label(header, text=key.upper(), font=(FONT, 12, "bold"), bg=PANEL, fg=TEXT, justify="left")
        title.grid(row=0, column=1, sticky="w")
        badge = tk.Label(header, font=(FONT, 9, "bold"), padx=8, pady=3)
        badge.grid(row=0, column=2)
        drag = tk.Canvas(header, width=18, height=24, highlightthickness=0, bg=PANEL, cursor="fleur")
        drag.grid(row=0, column=3, padx=(8, 0))
        for x in (6, 12):
            for y in (6, 12, 18):
                drag.create_oval(x - 1, y - 1, x + 1, y + 1, fill=MUTED, outline=MUTED)
        drag.bind("<ButtonPress-1>", lambda _: self._on_card_drag_start(key))
        drag.bind("<B1-Motion>", self._drag_motion)
        summary = tk.Label(frame, bg=PANEL, fg=TEXT, font=(FONT, 10), justify="left", wraplength=320)
        summary.grid(row=1, column=0, sticky="w", pady=(11, 9))
        body = tk.Frame(frame, bg=PANEL)
        body.grid(row=2, column=0, sticky="nsew")
        details = tk.Text(body, width=1, height=6, wrap="word", bg=PANEL, fg=TEXT, relief="flat",
                          borderwidth=0, highlightthickness=0, font=(FONT, 10), spacing3=2,
                          state="disabled", selectbackground=HOVER, insertbackground=TEXT)
        details.tag_configure("key", foreground=MUTED)
        details.tag_configure("note", foreground=MUTED)
        details.pack(side="left", fill="both", expand=True)
        scroll = ttk.Scrollbar(body, orient="vertical", command=details.yview)

        def update_scroll(first: str, last: str) -> None:
            scroll.set(first, last)
            if float(first) > 0 or float(last) < 1:
                scroll.pack(side="right", fill="y")
            else:
                scroll.pack_forget()

        details.configure(yscrollcommand=update_scroll)
        details.bind("<MouseWheel>", self._on_mousewheel)
        meta = tk.Label(frame, bg=PANEL, fg=MUTED, font=(FONT, 9))
        meta.grid(row=3, column=0, sticky="w", pady=(6, 0))
        tk.Frame(frame, bg=LINE, height=1).grid(row=4, column=0, sticky="ew", pady=(12, 10))
        actions = tk.Frame(frame, bg=PANEL)
        actions.grid(row=5, column=0, sticky="ew")
        widgets = self.card_widgets[key] = dict(frame=frame, title=title, badge=badge, summary=summary,
                                              body=body, details=details, meta=meta, command="", drag=drag)
        for action, zh, en, style in (
            ("start", "啟動", "Start", "Start.TButton"),
            ("stop", "停止", "Stop", "Stop.TButton"),
            ("copy", "複製命令", "Copy command", "Tool.TButton"),
        ):
            button = ttk.Button(actions, style=style, state="disabled", cursor="hand2",
                                command=lambda a=action: self.copy_command(key) if a == "copy" else self.trigger_action(key, a))
            self._label(button, zh, en)
            button.pack(side="right" if action == "copy" else "left", padx=(0, 6 if action == "start" else 0))
            button.bind("<FocusIn>", lambda _: self._reveal_frame(frame))
            widgets[action] = button

    def _reveal_frame(self, frame: tk.Frame) -> None:
        height = self.cards_frame.winfo_height()
        top = frame.winfo_y()
        bottom = top + frame.winfo_height()
        if top < self.canvas.canvasy(0):
            self.canvas.yview_moveto(top / height)
        elif bottom > self.canvas.canvasy(self.canvas.winfo_height()):
            self.canvas.yview_moveto((bottom - self.canvas.winfo_height()) / height)

    def _reflow_cards(self) -> None:
        for col in range(3):
            active = col < self.current_columns
            self.cards_frame.columnconfigure(col, weight=int(active), uniform="cards" if active else "")
        for index, key in enumerate(self.card_order):
            row, column = divmod(index, self.current_columns)
            self.card_widgets[key]["frame"].grid(row=row, column=column, sticky="nsew", padx=7, pady=7)

    def _move_card(self, dragged_key: str, target_key: str, insert_after: bool) -> None:
        if dragged_key == target_key:
            return
        if dragged_key not in self.card_order or target_key not in self.card_order:
            return

        new_order = [key for key in self.card_order if key != dragged_key]
        target_index = new_order.index(target_key)
        if insert_after:
            target_index += 1
        new_order.insert(target_index, dragged_key)
        if new_order == self.card_order:
            return

        self.card_order = new_order
        self.layout_dirty = True
        self._reflow_cards()

    def _on_card_drag_start(self, service_key: str) -> None:
        self.dragging_key = service_key
        self.card_widgets[service_key]["frame"].configure(highlightbackground=ACCENT)
        self.status_text.set(self.t("拖曳至另一張卡片即可排序。", "Drag onto another card to reorder."))

    def _drag_motion(self, event: tk.Event) -> None:
        if not self.dragging_key:
            return
        for key, widgets in self.card_widgets.items():
            frame = widgets["frame"]
            x, y = event.x_root - frame.winfo_rootx(), event.y_root - frame.winfo_rooty()
            if 0 <= x < frame.winfo_width() and 0 <= y < frame.winfo_height():
                self._move_card(self.dragging_key, key, self.card_order.index(key) > self.card_order.index(self.dragging_key))
                break

    def _on_card_drag_end(self, _event: tk.Event | None = None) -> None:
        if not self.dragging_key:
            return
        self.card_widgets[self.dragging_key]["frame"].configure(highlightbackground=LINE)
        self.dragging_key = None
        if self.layout_dirty:
            self.layout_dirty = False
            try:
                save_card_order(self.card_order)
            except OSError as exc:
                self.status_text.set(self.t(f"順序儲存失敗：{exc}", f"Failed to save layout: {exc}"))
                return
        self._show_timestamp()

    def _apply_topmost(self) -> None:
        self.root.attributes("-topmost", self.stay_on_top.get())

    def _on_mousewheel(self, event: tk.Event) -> str:
        if isinstance(event.widget, tk.Text):
            first, last = event.widget.yview()
            if (event.delta > 0 and first > 0) or (event.delta < 0 and last < 1):
                event.widget.yview_scroll(-1 if event.delta > 0 else 1, "units")
                return "break"
        if self.cards_frame.winfo_height() > self.canvas.winfo_height():
            self.canvas.yview_scroll(-3 if event.delta > 0 else 3, "units")
        return "break"

    def _on_canvas_configure(self, event: tk.Event) -> None:
        self.canvas.itemconfigure(self.canvas_window_id, width=event.width)
        columns = max(1, min(3, event.width // 394))
        for widgets in self.card_widgets.values():
            space = max(200, event.width // columns - 54)
            widgets["summary"].configure(wraplength=space)
            widgets["title"].configure(wraplength=space - 155)
        if columns != self.current_columns:
            self.current_columns = columns
            self._reflow_cards()

    def _schedule_refresh(self, commit: bool = False) -> None:
        if self.after_id:
            self.root.after_cancel(self.after_id)
            self.after_id = None
        if not self.auto_refresh.get():
            return
        try:
            interval_ms = max(1000, int(float(self.refresh_seconds.get()) * 1000))
        except (ValueError, OverflowError):
            interval_ms = DEFAULT_REFRESH_MS
        interval_ms = min(interval_ms, 2147483647)
        if commit or self.root.focus_get() != self.interval:
            self.refresh_seconds.set(f"{interval_ms / 1000:g}")
        self.after_id = self.root.after(interval_ms, self.refresh)

    def open_path(self, path: Path) -> None:
        try:
            os.startfile(str(path))  # type: ignore[attr-defined]
        except Exception:
            webbrowser.open(path.as_uri())

    def refresh(self) -> None:
        if self.refresh_in_progress:
            self.pending_refresh = True
            self._show_timestamp()
            return

        if self.after_id:
            self.root.after_cancel(self.after_id)
            self.after_id = None

        self.refresh_in_progress = True
        self.refresh_button.configure(state="disabled")
        self.refresh_error = ""
        self._show_timestamp()

        def worker() -> None:
            try:
                snapshot = collect_snapshot()
                error = None
            except Exception as exc:
                snapshot = None
                error = exc
            self.root.after(0, lambda: self._finish_refresh(snapshot, error))

        threading.Thread(target=worker, daemon=True).start()

    def _finish_refresh(self, snapshot: dict[str, Any] | None, error: Exception | None) -> None:
        self.refresh_in_progress = False
        self.refresh_button.configure(state="normal")
        if error:
            self.refresh_error = str(error) or type(error).__name
        elif snapshot:
            self.refresh_error = ""
            self.snapshot = snapshot
            self._render_snapshot()
        if self.pending_refresh:
            self.pending_refresh = False
            self.refresh()
            return
        self._show_timestamp()
        self.action_message = ""
        self._schedule_refresh()

    def _show_timestamp(self) -> None:
        self.status.configure(fg=STATES["down"][2] if self.refresh_error else MUTED)
        if self.refresh_error:
            self.status_text.set(self.t("更新失敗，按 F5 重試", "Refresh failed, F5 to retry") + "  " + self.refresh_error[:100])
        elif self.action_message:
            self.status_text.set(self.tv(self.action_message))
        elif self.refresh_in_progress:
            self.status_text.set(self.t("正在更新…", "Refreshing…"))
        elif self.snapshot:
            stamp = self.snapshot["collected_at"]
            self.status_text.set(self.t(f"上次更新  {stamp}", f"Last refresh  {stamp}"))

    def _render_snapshot(self) -> None:
        services = {s["key"]: s for s in self.snapshot["services"]} if self.snapshot else {}
        for state, label in self.count_labels.items():
            label.configure(text=self.snapshot["counts"].get(state, 0) if self.snapshot else "–")
        for key, widgets in self.card_widgets.items():
            service = services.get(key, {})
            zh, en, fg, bg = STATES.get(service.get("state"), STATES["pending"])
            widgets["badge"].configure(text=self.t(zh, en), fg=fg, bg=bg)
            if service:
                widgets["title"].configure(text=self.t(service["title_zh"], service["title_en"]))
                widgets["summary"].configure(text=self.t(service["summary_zh"], service["summary_en"]))
                stamp = service["updated_at"].split(" ")[-1]
                widgets["meta"].configure(text=self.t(f"更新  {stamp}", f"Updated  {stamp}"))
            else:
                widgets["summary"].configure(text=self.t("等待服務狀態…", "Waiting for service data…"))

            items = service.get("details") or service.get("compact_details") or []
            command = next((item for item in items if is_command_detail(item)), "")
            widgets["command"] = self._extract_command(command) if command else ""
            widgets["copy"].configure(state="normal" if widgets["command"] else "disabled")
            for action in ("start", "stop"):
                widgets[action].configure(state="normal" if service and key not in self.busy_services else "disabled")

            compact = self.display_mode.get() == "compact"
            for part in ("summary", "body", "meta"):
                if compact:
                    widgets[part].grid_remove()
                else:
                    widgets[part].grid()
            if not compact:
                lines = [line for item in items if not is_command_detail(item) for line in self.tv(item).splitlines()]
                if lines != widgets.get("lines"):
                    widgets["lines"] = lines
                    self._fill_details(widgets["details"], lines)

    def _fill_details(self, details: tk.Text, lines: list[str]) -> None:
        details.configure(state="normal", tabs=(132,), tabstyle="wordprocessor")
        details.delete("1.0", "end")
        for i, line in enumerate(lines):
            if i:
                details.insert("end", "\n")
            name, sep, value = line.partition(": ")
            if sep:
                details.insert("end", name + ("\t" if len(name) < 18 else "   "), "key")
                details.insert("end", value)
            else:
                details.insert("end", line, "note")
        details.configure(state="disabled")

    def trigger_action(self, service_key: str, action: str) -> None:
        handler = ACTION_MAP.get(service_key, {}).get(action)
        if not handler:
            self.status_text.set(self.t("這個服務沒有對應的操作。", "No action is mapped for this service."))
            return
        if service_key in self.busy_services:
            return

        self.busy_services.add(service_key)
        self._render_snapshot()
        service_label = service_key.upper()
        verb = "啟動" if action == "start" else "停止"
        self.status_text.set(self.t(f"正在{verb} {service_label}…", f"Running {action} for {service_label}…"))

        def worker() -> None:
            try:
                message = handler()
            except Exception as exc:
                message = bi(
                    f"{service_label} 操作失敗：{exc}",
                    f"{service_label} action failed: {exc}",
                )
            self.root.after(0, lambda: self._finish_action(service_key, message))

        threading.Thread(target=worker, daemon=True).start()

    def _finish_action(self, service_key: str, message: str) -> None:
        self.busy_services.discard(service_key)
        self._render_snapshot()
        self.action_message = message
        self.refresh()

    def _extract_command(self, item: str) -> str:
        lines = str(item).splitlines()
        preferred = lines[0] if self.language_mode.get() != "en" else (lines[1] if len(lines) > 1 else lines[0])
        return re.sub(r"^(命令列|Command):\s*", "", preferred).strip()

    def copy_command(self, service_key: str) -> None:
        widgets = self.card_widgets.get(service_key)
        command = str(widgets.get("command") if widgets else "").strip()
        if not command:
            self.status_text.set(self.t("這張卡目前沒有可複製的命令列。", "This card has no command to copy."))
            return
        self.root.clipboard_clear()
        self.root.clipboard_append(command)
        self.status_text.set(self.t(f"已複製 {service_key.upper()} 命令列。", f"Copied {service_key.upper()} command."))


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(description="PYTHON THINKER service monitor")
    parser.add_argument("--snapshot", action="store_true", help="Print one JSON snapshot and exit")
    return parser.parse_args()


def main() -> int:
    args = parse_args()
    if args.snapshot:
        print(json.dumps(collect_snapshot(), ensure_ascii=False, indent=2))
        return 0

    root = tk.Tk()
    app = MonitorApp(root)
    app._apply_topmost()
    root.mainloop()
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
