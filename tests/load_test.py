#!/usr/bin/env python3
"""Concurrent HTTP smoke/load test for the production container."""

from __future__ import annotations

import argparse
import asyncio
import json
import re
import subprocess
import time
import urllib.error
import urllib.request
from concurrent.futures import ThreadPoolExecutor
from dataclasses import dataclass
from typing import Any


ROUTES = (
    "/",
    "/clientes?faixa=VERMELHO%20CR%C3%8DTICO&perfil=Misto",
    "/api/clientes?faixa=VERMELHO%20CR%C3%8DTICO&perfil=Misto&ordem=score&dir=desc&pagina=1",
    "/clientes/1074",
    "/api/clientes/1074",
)


def _request(url: str, timeout: float) -> tuple[int, float, str | None]:
    started = time.perf_counter()
    error_message = None
    try:
        with urllib.request.urlopen(url, timeout=timeout) as response:
            response.read()
            status = response.status
    except urllib.error.HTTPError as error:
        status = error.code
        error.read()
    except (urllib.error.URLError, TimeoutError, OSError) as error:
        status = 0
        error_message = f"{type(error).__name__}: {error}"
    elapsed_ms = (time.perf_counter() - started) * 1000
    return status, elapsed_ms, error_message


def _percentile(samples: list[float], percentile: float) -> float | None:
    if not samples:
        return None
    ordered = sorted(samples)
    position = (len(ordered) - 1) * percentile
    lower = int(position)
    upper = min(lower + 1, len(ordered) - 1)
    fraction = position - lower
    return ordered[lower] + (ordered[upper] - ordered[lower]) * fraction


def _bytes(value: str) -> float:
    match = re.fullmatch(r"\s*([\d.]+)\s*([KMGT]?i?B)\s*", value)
    if not match:
        raise ValueError(f"Unrecognized Docker memory value: {value!r}")
    number = float(match.group(1))
    unit = match.group(2).upper()
    exponent = {"B": 0, "KB": 1, "KIB": 1, "MB": 2, "MIB": 2, "GB": 3, "GIB": 3, "TB": 4, "TIB": 4}[unit]
    return number * (1024**exponent)


def _docker_stats(container: str) -> tuple[float, float]:
    result = subprocess.run(
        [
            "docker",
            "stats",
            "--no-stream",
            "--format",
            "{{.CPUPerc}}|{{.MemUsage}}",
            container,
        ],
        check=True,
        capture_output=True,
        text=True,
        timeout=10,
    )
    cpu_text, memory_text = result.stdout.strip().split("|", maxsplit=1)
    memory_used = memory_text.split("/", maxsplit=1)[0].strip()
    return float(cpu_text.rstrip("%")), _bytes(memory_used)


@dataclass
class Scenario:
    users: int
    duration_s: int
    base_url: str
    container: str | None
    memory_limit_mib: int
    timeout_s: float
    requests: int = 0
    successes: int = 0
    statuses: dict[str, int] | None = None
    transport_errors: dict[str, int] | None = None
    latencies_ms: list[float] | None = None
    cpu_samples_pct: list[float] | None = None
    memory_samples_bytes: list[float] | None = None

    def __post_init__(self):
        self.statuses = {}
        self.transport_errors = {}
        self.latencies_ms = []
        self.cpu_samples_pct = []
        self.memory_samples_bytes = []


async def _sample_container(scenario: Scenario, stop: asyncio.Event) -> None:
    if not scenario.container:
        return
    loop = asyncio.get_running_loop()
    while not stop.is_set():
        cpu, memory = await loop.run_in_executor(None, _docker_stats, scenario.container)
        scenario.cpu_samples_pct.append(cpu)
        scenario.memory_samples_bytes.append(memory)
        try:
            await asyncio.wait_for(stop.wait(), timeout=1)
        except TimeoutError:
            pass


async def _run_scenario(
    users: int,
    duration_s: int,
    base_url: str,
    container: str | None,
    memory_limit_mib: int,
    timeout_s: float,
) -> dict[str, Any]:
    scenario = Scenario(users, duration_s, base_url.rstrip("/"), container, memory_limit_mib, timeout_s)
    loop = asyncio.get_running_loop()
    deadline = time.monotonic() + duration_s
    stop_stats = asyncio.Event()
    stats_task = asyncio.create_task(_sample_container(scenario, stop_stats))

    async def user_work(user_number: int, executor: ThreadPoolExecutor) -> None:
        route_number = user_number
        while time.monotonic() < deadline:
            url = scenario.base_url + ROUTES[route_number % len(ROUTES)]
            route_number += users
            try:
                status, elapsed, error_message = await loop.run_in_executor(
                    executor, _request, url, timeout_s
                )
            except (urllib.error.URLError, TimeoutError, OSError) as error:
                status, elapsed = 0, 0.0
                error_message = f"{type(error).__name__}: {error}"
            scenario.requests += 1
            scenario.statuses[str(status)] = scenario.statuses.get(str(status), 0) + 1
            scenario.successes += status == 200
            if error_message:
                scenario.transport_errors[error_message] = (
                    scenario.transport_errors.get(error_message, 0) + 1
                )
            if elapsed:
                scenario.latencies_ms.append(elapsed)

    with ThreadPoolExecutor(max_workers=users) as executor:
        workers = [asyncio.create_task(user_work(user, executor)) for user in range(users)]
        await asyncio.gather(*workers)

    stop_stats.set()
    await stats_task
    latencies = scenario.latencies_ms
    result = {
        "users": users,
        "duration_s": duration_s,
        "requests": scenario.requests,
        "http_200": scenario.successes,
        "success_rate_pct": 100 * scenario.successes / scenario.requests if scenario.requests else 0,
        "statuses": scenario.statuses,
        "transport_errors": scenario.transport_errors,
        "latency_mean_ms": sum(latencies) / len(latencies) if latencies else None,
        "latency_p95_ms": _percentile(latencies, 0.95),
        "latency_p99_ms": _percentile(latencies, 0.99),
        "container_cpu_peak_pct": max(scenario.cpu_samples_pct, default=None),
        "container_memory_peak_mib": (
            max(scenario.memory_samples_bytes) / (1024**2)
            if scenario.memory_samples_bytes
            else None
        ),
        "container_memory_limit_mib": memory_limit_mib if container else None,
        "container_memory_peak_pct": (
            100 * max(scenario.memory_samples_bytes) / (memory_limit_mib * 1024**2)
            if scenario.memory_samples_bytes
            else None
        ),
        "docker_stats_samples": len(scenario.cpu_samples_pct),
    }
    return result


async def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--base-url", default="http://127.0.0.1:3000")
    parser.add_argument("--container", help="Container name or ID for docker stats sampling")
    parser.add_argument("--duration", type=int, default=30, help="Seconds per concurrency scenario")
    parser.add_argument("--users", type=int, nargs="+", default=[10, 30, 50])
    parser.add_argument("--memory-limit-mib", type=int, default=1024)
    parser.add_argument("--timeout", type=float, default=10)
    args = parser.parse_args()

    results = []
    for users in args.users:
        result = await _run_scenario(
            users,
            args.duration,
            args.base_url,
            args.container,
            args.memory_limit_mib,
            args.timeout,
        )
        results.append(result)
        print(json.dumps(result, ensure_ascii=False))

    print(json.dumps({"summary": results}, ensure_ascii=False, indent=2))


if __name__ == "__main__":
    asyncio.run(main())
