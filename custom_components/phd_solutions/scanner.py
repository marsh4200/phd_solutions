"""Network discovery for PHD Solutions matrix switches.

This module has no Home Assistant imports, so it can be tested on its own.
"""

from __future__ import annotations

import asyncio
import ipaddress
import logging
import re
from dataclasses import dataclass
from typing import Callable, Iterable

_LOGGER = logging.getLogger(__name__)

# Ports these matrices (and the serial/IP gateways in front of them) commonly use.
COMMON_PORTS = [
    23, 22, 80, 8080, 8000, 8899, 5000, 4001, 4196,
    2000, 2001, 10001, 9761, 4999, 6000, 7000, 1234,
]
ALL_PORTS = list(range(1, 65536))
MAX_TARGETS = 300_000

WEB_PORTS = {80, 8000, 8080}
SSH_PORTS = {22}

# Harmless "read" command in the same language as "s in 1 av out 1!".
PROBE_COMMAND = b"r type!\r\n"

_MATRIX_HINT = re.compile(
    r"matrix|hdmi|phd|\b\d{1,2}\s*x\s*\d{1,2}\b|\bin\s*\d+\b|\bout\s*\d+\b",
    re.IGNORECASE,
)
_TITLE = re.compile(rb"<title[^>]*>(.*?)</title>", re.IGNORECASE | re.DOTALL)


@dataclass
class ScanResult:
    """One open port found during a scan."""

    host: str
    port: int
    response: str = ""
    score: int = 0

    @property
    def key(self) -> str:
        return f"{self.host}:{self.port}"

    @property
    def label(self) -> str:
        parts = [self.key]
        if self.score >= 3:
            parts.append("likely matrix")
        elif self.port == 23:
            parts.append("telnet open")
        if self.response:
            parts.append(self.response[:60])
        return " — ".join(parts)


def parse_ports(text: str) -> list[int]:
    """Parse '23,80,4000-4010' or 'all' into a sorted port list."""
    text = (text or "").strip().lower()
    if text in ("all", "*", "1-65535"):
        return ALL_PORTS
    ports: set[int] = set()
    for chunk in re.split(r"[,\s]+", text):
        if not chunk:
            continue
        if "-" in chunk:
            start_s, end_s = chunk.split("-", 1)
            start, end = int(start_s), int(end_s)
            if start > end:
                start, end = end, start
            ports.update(range(start, end + 1))
        else:
            ports.add(int(chunk))
    if not ports or min(ports) < 1 or max(ports) > 65535:
        raise ValueError("Ports must be between 1 and 65535")
    return sorted(ports)


def hosts_for(networks: Iterable[str], exclude: Iterable[str] = ()) -> list[str]:
    """Expand subnets or single IPs into a list of host addresses."""
    seen = set(exclude)
    hosts: list[str] = []
    for net_text in networks:
        net = ipaddress.ip_network(net_text.strip(), strict=False)
        if net.version != 4:
            raise ValueError("Only IPv4 is supported")
        if net.num_addresses > 1024:
            raise ValueError(f"{net} is too large; use /22 or smaller")
        for ip in net.hosts():
            addr = str(ip)
            if addr not in seen:
                seen.add(addr)
                hosts.append(addr)
    if not hosts:
        raise ValueError("No addresses to scan")
    return hosts


def clean_bytes(data: bytes, keep_lines: bool = False) -> str:
    """Strip telnet negotiation bytes and squash whitespace."""
    out = bytearray()
    i = 0
    while i < len(data):
        byte = data[i]
        if byte == 0xFF and i + 1 < len(data):
            cmd = data[i + 1]
            if cmd == 0xFF:
                out.append(0xFF)
                i += 2
            elif cmd in (0xFB, 0xFC, 0xFD, 0xFE):
                i += 3
            else:
                i += 2
            continue
        if byte >= 0x20 or byte in (0x09, 0x0A, 0x0D):
            out.append(byte)
        i += 1
    text = out.decode("utf-8", errors="ignore")
    if keep_lines:
        lines = (" ".join(line.split()) for line in text.replace("\r", "\n").split("\n"))
        return "\n".join(line for line in lines if line)
    return " ".join(text.split())


async def _read(reader: asyncio.StreamReader, timeout: float, size: int = 1024) -> bytes:
    try:
        return await asyncio.wait_for(reader.read(size), timeout)
    except (asyncio.TimeoutError, OSError):
        return b""


def _score(result: ScanResult) -> int:
    score = 0
    if result.port == 23:
        score += 2
    elif result.port not in WEB_PORTS | SSH_PORTS:
        score += 1
    if result.port not in SSH_PORTS and _MATRIX_HINT.search(result.response):
        score += 3
    return score


async def probe(host: str, port: int, timeout: float = 0.6) -> ScanResult | None:
    """Return a ScanResult if host:port is open, else None."""
    try:
        reader, writer = await asyncio.wait_for(
            asyncio.open_connection(host, port), timeout
        )
    except (OSError, asyncio.TimeoutError):
        return None

    result = ScanResult(host, port)
    try:
        if port in WEB_PORTS:
            writer.write(f"GET / HTTP/1.0\r\nHost: {host}\r\n\r\n".encode())
            await writer.drain()
            data = await _read(reader, 1.5, 4096)
            match = _TITLE.search(data)
            result.response = clean_bytes(match.group(1) if match else data.split(b"\r\n", 1)[0])
        elif port in SSH_PORTS:
            result.response = clean_bytes(await _read(reader, 1.0))
        else:
            banner = await _read(reader, 0.5)
            writer.write(PROBE_COMMAND)
            await writer.drain()
            reply = await _read(reader, 1.0)
            result.response = clean_bytes(banner + b" " + reply)
    except OSError:
        pass
    finally:
        writer.close()
        try:
            await asyncio.wait_for(writer.wait_closed(), 1)
        except Exception:  # noqa: BLE001 - closing a half-dead socket
            pass

    result.score = _score(result)
    return result


async def scan(
    hosts: list[str],
    ports: list[int],
    timeout: float = 0.6,
    concurrency: int = 256,
    progress: Callable[[float], None] | None = None,
) -> list[ScanResult]:
    """Check every host on every port, best matches first."""
    total = len(hosts) * len(ports)
    if total > MAX_TARGETS:
        raise ValueError("Scan too large")

    targets = ((h, p) for h in hosts for p in ports)
    results: list[ScanResult] = []
    done = 0

    async def worker() -> None:
        nonlocal done
        for host, port in targets:  # shared generator; next() never awaits
            found = await probe(host, port, timeout)
            if found:
                _LOGGER.debug("Open: %s", found.label)
                results.append(found)
            done += 1
            if progress and (done % 200 == 0 or done == total):
                progress(done / total)

    await asyncio.gather(*(worker() for _ in range(min(concurrency, total))))
    results.sort(key=lambda r: (-r.score, ipaddress.ip_address(r.host), r.port))
    return results
