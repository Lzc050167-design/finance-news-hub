"""WebSocket endpoint for real-time news push notifications.

Architecture:
  - Each gunicorn worker runs a background Redis Pub/Sub subscriber.
  - The scheduler publishes to the "news:new" channel after collecting new articles.
  - Each subscriber receives the message and broadcasts to its connected WS clients.
  - This ensures all clients across all workers get the notification.
"""
import asyncio
import json
from typing import Optional

from fastapi import APIRouter, WebSocket, WebSocketDisconnect
from sqlalchemy import select

from app.core.cache import get_redis, cache_delete_pattern
from app.core.database import async_session_factory
from app.core.logging import logger
from app.core.security import decode_access_token
from app.models.user import User

router = APIRouter()

# Redis Pub/Sub channel name
NEWS_CHANNEL = "news:new"


class WSConnectionManager:
    """Manages WebSocket connections for a single worker process."""

    def __init__(self):
        self._connections: list[WebSocket] = []
        self._subscriber_task: Optional[asyncio.Task] = None

    @property
    def client_count(self) -> int:
        return len(self._connections)

    async def connect(self, ws: WebSocket):
        await ws.accept()
        self._connections.append(ws)
        logger.info("WS client connected (total={})", len(self._connections))

    def disconnect(self, ws: WebSocket):
        if ws in self._connections:
            self._connections.remove(ws)
        logger.info("WS client disconnected (total={})", len(self._connections))

    async def broadcast(self, message: dict):
        """Send a message to all connected clients. Remove dead connections."""
        dead = []
        payload = json.dumps(message, default=str)
        for ws in self._connections:
            try:
                await ws.send_text(payload)
            except Exception:
                dead.append(ws)
        for ws in dead:
            if ws in self._connections:
                self._connections.remove(ws)

    def start_subscriber(self):
        """Start the background Redis Pub/Sub subscriber (once per worker)."""
        if self._subscriber_task is None or self._subscriber_task.done():
            self._subscriber_task = asyncio.create_task(self._redis_subscriber())

    def stop_subscriber(self):
        if self._subscriber_task and not self._subscriber_task.done():
            self._subscriber_task.cancel()

    async def _redis_subscriber(self):
        """Subscribe to Redis Pub/Sub and broadcast incoming messages."""
        while True:
            try:
                r = await get_redis()
                if r is None:
                    logger.warning("WS subscriber: Redis unavailable, retrying in 30s")
                    await asyncio.sleep(30)
                    continue

                pubsub = r.pubsub()
                await pubsub.subscribe(NEWS_CHANNEL)
                logger.info("WS subscriber: listening on channel '{}'", NEWS_CHANNEL)

                async for message in pubsub.listen():
                    if message["type"] == "message":
                        try:
                            data = json.loads(message["data"])
                            # Invalidate cached news list (first page is stale now)
                            await cache_delete_pattern("news:list:1:*")
                            # Broadcast to connected WS clients
                            await self.broadcast({
                                "type": "new_news",
                                "data": data,
                            })
                            logger.debug("WS broadcast: new_news ({} clients)", len(self._connections))
                        except Exception as exc:
                            logger.error("WS subscriber: error processing message: {}", exc)

            except asyncio.CancelledError:
                logger.info("WS subscriber: stopped")
                break
            except Exception as exc:
                logger.error("WS subscriber: error, reconnecting in 10s: {}", exc)
                await asyncio.sleep(10)


async def _authenticate_ws(ws: WebSocket) -> Optional[User]:
    """Validate the token query parameter and return the user, or None."""
    token = ws.query_params.get("token")
    if not token:
        await ws.close(code=4001, reason="Missing token")
        return None

    try:
        payload = decode_access_token(token)
    except Exception:
        await ws.close(code=4001, reason="Invalid token")
        return None

    user_id_str: str | None = payload.get("sub")
    if not user_id_str:
        await ws.close(code=4001, reason="Invalid token payload")
        return None

    try:
        user_id = int(user_id_str)
    except (ValueError, TypeError):
        await ws.close(code=4001, reason="Invalid token payload")
        return None

    async with async_session_factory() as session:
        stmt = select(User).where(User.id == user_id)
        result = await session.execute(stmt)
        user = result.scalar_one_or_none()

    if user is None or not user.is_active:
        await ws.close(code=4001, reason="User not found or disabled")
        return None

    return user


# Singleton per worker process
manager = WSConnectionManager()


@router.websocket("/ws/news")
async def ws_news(ws: WebSocket):
    """WebSocket endpoint: clients receive real-time news push notifications.
    Requires authentication via ?token=<jwt> query parameter."""
    # Authenticate before accepting the connection
    user = await _authenticate_ws(ws)
    if user is None:
        return

    await manager.connect(ws)
    # Ensure the Redis subscriber is running in this worker
    manager.start_subscriber()
    try:
        while True:
            # Keep connection alive; handle client pings/messages
            data = await ws.receive_text()
            # Clients can send "ping", respond with "pong"
            if data == "ping":
                await ws.send_text(json.dumps({"type": "pong"}))
    except WebSocketDisconnect:
        manager.disconnect(ws)
    except Exception:
        # Catch any other exception (e.g. connection reset) and clean up
        manager.disconnect(ws)
