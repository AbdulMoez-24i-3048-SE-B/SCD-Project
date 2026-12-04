"""Small Prometheus text exporter, so no extra dependency is needed."""
from __future__ import annotations

from collections import defaultdict
from threading import Lock

_lock = Lock()
_requests: dict[tuple[str, str, int], int] = defaultdict(int)
_latency_sum: dict[str, float] = defaultdict(float)
_latency_count: dict[str, int] = defaultdict(int)
_rate_limited = 0


def observe(method: str, route: str, status: int, seconds: float) -> None:
    with _lock:
        _requests[(method, route, status)] += 1
        _latency_sum[route] += seconds
        _latency_count[route] += 1


def rate_limited() -> None:
    global _rate_limited
    with _lock:
        _rate_limited += 1


def render() -> str:
    lines = [
        "# HELP gateway_requests_total Requests by method, route and status",
        "# TYPE gateway_requests_total counter",
    ]
    with _lock:
        for (method, route, status), n in sorted(_requests.items()):
            lines.append(f'gateway_requests_total{{method="{method}",route="{route}",status="{status}"}} {n}')
        lines += [
            "# HELP gateway_request_seconds_sum Total request time by route",
            "# TYPE gateway_request_seconds_sum counter",
        ]
        for route, s in sorted(_latency_sum.items()):
            lines.append(f'gateway_request_seconds_sum{{route="{route}"}} {s:.6f}')
            lines.append(f'gateway_request_seconds_count{{route="{route}"}} {_latency_count[route]}')
        lines += [
            "# HELP gateway_rate_limited_total Requests rejected by the rate limiter",
            "# TYPE gateway_rate_limited_total counter",
            f"gateway_rate_limited_total {_rate_limited}",
        ]
    return "\n".join(lines) + "\n"
