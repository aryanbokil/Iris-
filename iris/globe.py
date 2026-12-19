"""Local WebSocket bridge between IRIS and the Earth-616 browser dashboard."""

import asyncio
import json
import re

from websockets.asyncio.server import serve

_connected_browsers = set()


async def _handle_browser(websocket):
    _connected_browsers.add(websocket)
    try:
        # The dashboard only needs to receive commands. Keep the connection open.
        await websocket.wait_closed()
    finally:
        _connected_browsers.discard(websocket)


async def start_globe_server(host: str = "127.0.0.1", port: int = 8765):
    """Start the WebSocket server; the caller owns and must close the returned server."""
    return await serve(
        _handle_browser,
        host,
        port,
        ping_interval=20,
        ping_timeout=20,
        max_size=64 * 1024,
        origins=[re.compile(r"^https?://(localhost|127\\.0\\.0\\.1)(:\\d+)?$")],
    )


async def broadcast_globe_action(payload: dict) -> int:
    """Broadcast one JSON command to all currently connected dashboard browsers."""
    if not _connected_browsers:
        return 0

    message = json.dumps(payload, separators=(",", ":"), ensure_ascii=False)
    browsers = tuple(_connected_browsers)
    results = await asyncio.gather(
        *(browser.send(message) for browser in browsers),
        return_exceptions=True,
    )

    sent = 0
    for browser, result in zip(browsers, results):
        if isinstance(result, Exception):
            _connected_browsers.discard(browser)
        else:
            sent += 1
    return sent
