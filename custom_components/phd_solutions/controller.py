"""Talks to the matrix over telnet: commands end with '!', replies are text lines."""

from __future__ import annotations

import asyncio
import logging

from .scanner import clean_bytes

_LOGGER = logging.getLogger(__name__)


class PHDController:
    def __init__(self, host, port=23, debug=False):
        self.host = host
        self.port = int(port) if port else 23
        self.debug = debug
        self._lock = asyncio.Lock()  # one conversation with the matrix at a time

    async def async_test_connection(self, timeout: float = 2.0):
        """Try to connect to host:port. Raise if it fails."""
        try:
            reader, writer = await asyncio.wait_for(
                asyncio.open_connection(self.host, self.port), timeout=timeout
            )
            writer.close()
            await writer.wait_closed()
            return True
        except (OSError, asyncio.TimeoutError) as err:
            _LOGGER.warning("Connection test failed to %s:%s — %s", self.host, self.port, err)
            raise ConnectionError(f"Cannot connect to {self.host}:{self.port}") from err

    async def exchange(
        self, cmds: list[str], timeout: float = 3.0, quiet: float = 0.15
    ) -> list[str]:
        """Send each command on one connection and return each reply."""
        if not self.host:
            raise ValueError("Host not configured")

        async with self._lock:
            reader, writer = await asyncio.wait_for(
                asyncio.open_connection(self.host, self.port), timeout=timeout
            )
            try:
                await self._read_until_quiet(reader, 0.2, 0.5)  # discard any welcome text
                replies = []
                for cmd in cmds:
                    writer.write((cmd + "\r\n").encode("utf-8"))
                    await writer.drain()
                    # Reads always answer; set commands (CEC, serial) are often silent, so don't wait long.
                    first_wait = min(timeout, 1.5) if cmd.startswith("r ") else 0.4
                    reply = await self._read_until_quiet(reader, quiet, first_wait)
                    _LOGGER.debug("%s:%s  %s  ->  %r", self.host, self.port, cmd, reply)
                    replies.append(reply)
                return replies
            finally:
                writer.close()
                try:
                    await asyncio.wait_for(writer.wait_closed(), 1)
                except Exception:  # noqa: BLE001
                    pass

    async def send_command(self, cmd: str, timeout: float = 3.0) -> str:
        return (await self.exchange([cmd], timeout=timeout))[0]

    @staticmethod
    async def _read_until_quiet(reader, quiet: float, first_wait: float) -> str:
        """Wait up to first_wait for a reply, then collect until quiet for `quiet` seconds."""
        data = b""
        wait = first_wait
        while True:
            try:
                chunk = await asyncio.wait_for(reader.read(4096), wait)
            except asyncio.TimeoutError:
                break
            if not chunk:
                break
            data += chunk
            if len(data) > 65536:
                break
            wait = quiet
        return clean_bytes(data, keep_lines=True)
