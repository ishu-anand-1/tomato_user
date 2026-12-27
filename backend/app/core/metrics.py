from __future__ import annotations

import threading
import time
from collections import defaultdict

# Lightweight thread-safe in-process Prometheus metrics collector (no extra dependency needed)
_lock = threading.Lock()
_http_requests_total: dict[tuple[str, str, int], int] = defaultdict(int)
_http_latency_sum_ms: dict[str, float] = defaultdict(float)
_http_latency_count: dict[str, int] = defaultdict(int)
_domain_counters: dict[str, int] = defaultdict(int)
_process_start = time.time()


def _normalize_path(path: str) -> str:
    """Collapse UUID segments so Prometheus label cardinality stays bounded."""
    parts = path.split("/")
    out = []
    for p in parts:
        if len(p) == 36 and p.count("-") == 4:
            out.append("{id}")
        elif len(p) >= 24 and all(c in "0123456789abcdef-" for c in p.lower()):
            out.append("{id}")
        else:
            out.append(p)
    return "/".join(out) or "/"


def record_http_request(method: str, path: str, status_code: int, duration_ms: float) -> None:
    norm = _normalize_path(path)
    with _lock:
        _http_requests_total[(method.upper(), norm, status_code)] += 1
        _http_latency_sum_ms[norm] += duration_ms
        _http_latency_count[norm] += 1


def inc_counter(name: str, delta: int = 1) -> None:
    with _lock:
        _domain_counters[name] += delta


def render_prometheus_metrics(*, ws_total_connections: int = 0, ws_active_channels: int = 0) -> str:
    lines = [
        "# HELP tomato_process_uptime_seconds Process uptime in seconds",
        "# TYPE tomato_process_uptime_seconds gauge",
        f"tomato_process_uptime_seconds {time.time() - _process_start:.2f}",
        "# HELP tomato_ws_connections_active Active WebSocket connections on this instance",
        "# TYPE tomato_ws_connections_active gauge",
        f"tomato_ws_connections_active {ws_total_connections}",
        "# HELP tomato_ws_channels_active Active WebSocket channels on this instance",
        "# TYPE tomato_ws_channels_active gauge",
        f"tomato_ws_channels_active {ws_active_channels}",
        "# HELP tomato_http_requests_total HTTP requests handled by this instance",
        "# TYPE tomato_http_requests_total counter",
    ]
    with _lock:
        for (method, path, code), count in sorted(_http_requests_total.items()):
            lines.append(
                f'tomato_http_requests_total{{method="{method}",path="{path}",status="{code}"}} {count}'
            )
        lines.append("# HELP tomato_http_request_duration_ms_sum Sum of HTTP request durations in ms")
        lines.append("# TYPE tomato_http_request_duration_ms_sum counter")
        for path, total_ms in sorted(_http_latency_sum_ms.items()):
            lines.append(f'tomato_http_request_duration_ms_sum{{path="{path}"}} {total_ms:.2f}')
        lines.append("# HELP tomato_http_request_duration_ms_count Count of timed HTTP requests")
        lines.append("# TYPE tomato_http_request_duration_ms_count counter")
        for path, cnt in sorted(_http_latency_count.items()):
            lines.append(f'tomato_http_request_duration_ms_count{{path="{path}"}} {cnt}')
        for name, val in sorted(_domain_counters.items()):
            metric = f"tomato_{name}_total"
            lines.append(f"# TYPE {metric} counter")
            lines.append(f"{metric} {val}")
    return "\n".join(lines) + "\n"
