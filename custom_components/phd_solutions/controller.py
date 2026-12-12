import asyncio
import logging

_LOGGER = logging.getLogger(__name__)


class PHDController:
    def __init__(self, host, port=23, debug=False):
        self.host = host
        self.port = int(port) if port else 23
        self.debug = debug

    async def async_test_connection(self, timeout: float = 2.0):
        """Try to connect to host:port. Raise if it fails."""
        try:
            reader, writer = await asyncio.wait_for(
                asyncio.open_connection(self.host, self.port),
                timeout=timeout,
            )
            writer.close()
            await writer.wait_closed()

            if self.debug:
                _LOGGER.debug(
                    "Connection test succeeded to %s:%s",
                    self.host,
                    self.port,
                )
            return True

        except (OSError, asyncio.TimeoutError) as err:
            _LOGGER.warning(
                "Connection test failed to %s:%s — %s",
                self.host,
                self.port,
                err,
            )
            raise ConnectionError(f"Cannot connect to {self.host}:{self.port}") from err

    async def send_command(self, cmd: str, timeout: float = 2.0):
        if not self.host:
            raise ValueError("Host not configured")

        try:
            reader, writer = await asyncio.wait_for(
                asyncio.open_connection(self.host, self.port),
                timeout=timeout,
            )
            message = cmd + "\r\n"

            if self.debug:
                _LOGGER.debug(
                    "Sending to %s:%s -> %s",
                    self.host,
                    self.port,
                    message.strip(),
                )

            writer.write(message.encode("utf-8"))
            await writer.drain()

            try:
                data = await asyncio.wait_for(reader.read(512), timeout=timeout)
                resp = data.decode("utf-8", errors="ignore").strip() if data else ""
                if self.debug:
                    _LOGGER.debug("Received response: %s", resp)
            except asyncio.TimeoutError:
                resp = ""
                if self.debug:
                    _LOGGER.debug("No response received (timeout)")

            writer.close()
            await writer.wait_closed()
            return resp

        except Exception as err:
            _LOGGER.error("Send failed to %s:%s -> %s", self.host, self.port, err)
            raise