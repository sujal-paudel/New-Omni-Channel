import asyncio
from collections import defaultdict

from fastapi import WebSocket, WebSocketDisconnect


class WebSocketManager:
    def __init__(self) -> None:
        self._connections: dict[str, set[WebSocket]] = defaultdict(set)
        self._lock = asyncio.Lock()

    async def connect(self, client_id: str, websocket: WebSocket) -> None:
        await websocket.accept()
        async with self._lock:
            self._connections[client_id].add(websocket)

    async def disconnect(self, client_id: str, websocket: WebSocket) -> None:
        async with self._lock:
            connections = self._connections.get(client_id)
            if connections is None:
                return
            connections.discard(websocket)
            if not connections:
                self._connections.pop(client_id, None)

    async def send_to_client(
        self, client_id: str, event: dict[str, object]
    ) -> bool:
        async with self._lock:
            connections = tuple(self._connections.get(client_id, ()))
        sent = await asyncio.gather(
            *(self._send(client_id, websocket, event) for websocket in connections)
        )
        return any(sent)

    async def broadcast(
        self, event: dict[str, object], client_ids: set[str] | None = None
    ) -> None:
        async with self._lock:
            targets = (
                {
                    client_id: tuple(connections)
                    for client_id, connections in self._connections.items()
                    if (
                        client_id in client_ids
                        if client_ids is not None
                        else not client_id.startswith("livechat:")
                    )
                }
            )
        await asyncio.gather(
            *(
                self._send(client_id, websocket, event)
                for client_id, connections in targets.items()
                for websocket in connections
            )
        )

    async def _send(
        self, client_id: str, websocket: WebSocket, event: dict[str, object]
    ) -> bool:
        try:
            await websocket.send_json(event)
        except WebSocketDisconnect:
            await self.disconnect(client_id, websocket)
            return False
        return True
