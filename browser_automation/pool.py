#!/usr/bin/env python3
"""
ConnectionPool - Thread-safe pool of Playwright browser connections over CDP.

Extracted from eam_server.py to separate concerns.
"""

import asyncio
import threading
import time
from typing import Optional, Tuple, Any


class CDPConnectionTimeout(Exception):
    """Raised when a CDP connection operation times out."""
    def __init__(self, operation: str, timeout: float, message: str = None):
        self.operation = operation
        self.timeout = timeout
        self.message = message or f"CDP {operation} timed out after {timeout}s"
        super().__init__(self.message)


class ConnectionPool:
    """Thread-safe pool of Playwright browser connections over CDP.

    Reuses a fixed number of browser connections to avoid the overhead and
    leak risk of creating a new Playwright instance per request.
    """

    def __init__(
        self,
        endpoint: str,
        max_connections: int = 3,
        acquire_timeout: float = 10.0,
        health_check_interval: float = 30.0,
        connection_timeout: float = 10.0,
    ):
        self._endpoint = endpoint
        self._max_connections = max_connections
        self._acquire_timeout = acquire_timeout
        self._health_check_interval = health_check_interval
        self._connection_timeout = connection_timeout
        self._pool: "asyncio.Queue[Tuple[Any, float]]" = asyncio.Queue(maxsize=max_connections)
        self._playwright = None
        self._lock = asyncio.Lock()
        self._closed = False
        self._health_check_task: Optional[asyncio.Task] = None

    async def _connect_with_timeout(self) -> "Any":
        """Create a new browser connection over CDP with timeout."""
        from playwright.async_api import async_playwright
        # Ensure playwright is started
        if self._playwright is None:
            self._playwright = await async_playwright().start()

        try:
            return await asyncio.wait_for(
                self._playwright.chromium.connect_over_cdp(self._endpoint),
                timeout=self._connection_timeout
            )
        except asyncio.TimeoutError:
            raise CDPConnectionTimeout("connect_over_cdp", self._connection_timeout)

    async def initialize(self) -> None:
        """Initialize the pool by starting Playwright and creating initial connections."""
        from playwright.async_api import async_playwright
        async with self._lock:
            if self._playwright is not None:
                return
            self._playwright = await async_playwright().start()
            # Pre-create connections up to max_connections
            for _ in range(self._max_connections):
                try:
                    browser = await self._connect_with_timeout()
                    await self._pool.put((browser, time.time()))
                except CDPConnectionTimeout:
                    # If we can't create initial connections, continue anyway
                    # acquire() will retry with timeout
                    pass
            # Start background health check
            self._health_check_task = asyncio.create_task(self._health_check_loop())

    async def _health_check_loop(self) -> None:
        """Periodically check connection health and replace stale ones."""
        while not self._closed:
            await asyncio.sleep(self._health_check_interval)
            if self._closed:
                break
            await self._health_check()

    async def _health_check(self) -> None:
        """Check all connections in the pool and replace any that are unhealthy."""
        from playwright.async_api import async_playwright
        async with self._lock:
            if self._closed or self._playwright is None:
                return
            # Drain and re-check all connections
            healthy = []
            while not self._pool.empty():
                try:
                    browser, created_at = self._pool.get_nowait()
                except asyncio.QueueEmpty:
                    break
                if await self._is_healthy(browser):
                    healthy.append((browser, created_at))
                else:
                    try:
                        await browser.close()
                    except Exception:
                        pass
                    # Create replacement with timeout
                    try:
                        new_browser = await self._connect_with_timeout()
                        healthy.append((new_browser, time.time()))
                    except CDPConnectionTimeout:
                        pass
            # Refill pool
            for item in healthy:
                await self._pool.put(item)
            while self._pool.qsize() < self._max_connections:
                try:
                    browser = await self._connect_with_timeout()
                    await self._pool.put((browser, time.time()))
                except CDPConnectionTimeout:
                    break
                except Exception:
                    break

    async def _is_healthy(self, browser: "Any") -> bool:
        """Check if a browser connection is still alive."""
        try:
            # Simple check: try to list contexts
            _ = browser.contexts
            return True
        except Exception:
            return False

    async def acquire(self) -> Tuple["Any", float]:
        """Acquire a browser connection from the pool.

        Returns (browser, created_at). Raises CDPConnectionTimeout if
        no connection is available within the acquire timeout, or if
        creating a fresh connection times out.
        """
        if self._closed:
            raise RuntimeError("Connection pool is closed")
        if self._playwright is None:
            await self.initialize()

        try:
            browser, created_at = await asyncio.wait_for(
                self._pool.get(), timeout=self._acquire_timeout
            )
        except asyncio.TimeoutError:
            raise CDPConnectionTimeout(
                "acquire_connection", self._acquire_timeout,
                f"Timed out waiting for browser connection (pool size: {self._max_connections}, timeout: {self._acquire_timeout}s)"
            )

        # Health check before returning
        if not await self._is_healthy(browser):
            try:
                await browser.close()
            except Exception:
                pass
            # Create fresh connection with timeout
            try:
                browser = await self._connect_with_timeout()
                created_at = time.time()
            except CDPConnectionTimeout:
                raise

        return browser, created_at

    async def release(self, browser: "Any", created_at: float) -> None:
        """Return a browser connection to the pool.

        If the pool is closed or the connection is unhealthy, close it instead.
        """
        if self._closed:
            try:
                await browser.close()
            except Exception:
                pass
            return

        if await self._is_healthy(browser):
            try:
                await self._pool.put((browser, created_at))
            except asyncio.QueueFull:
                # Pool is full (shouldn't happen), close the connection
                try:
                    await browser.close()
                except Exception:
                    pass
        else:
            try:
                await browser.close()
            except Exception:
                pass

    async def close(self) -> None:
        """Close all connections and stop Playwright."""
        async with self._lock:
            if self._closed:
                return
            self._closed = True

        if self._health_check_task:
            self._health_check_task.cancel()
            try:
                await self._health_check_task
            except asyncio.CancelledError:
                pass

        # Drain and close all connections
        while not self._pool.empty():
            try:
                browser, _ = self._pool.get_nowait()
                await browser.close()
            except Exception:
                pass

        if self._playwright:
            try:
                await self._playwright.stop()
            except Exception:
                pass
            self._playwright = None


# Global connection pool instance (lazy-initialized on first use)
_CONNECTION_POOL: Optional[ConnectionPool] = None
_POOL_LOCK = threading.Lock()


def get_connection_pool(
    endpoint: str = "http://127.0.0.1:9222",
    max_connections: int = 3,
    acquire_timeout: float = 10.0,
    connection_timeout: float = 10.0,
) -> ConnectionPool:
    """Get or create the global connection pool for the given endpoint.

    The pool is created on first call and reused for subsequent calls with
    the same endpoint. Different endpoints get separate pools.
    """
    global _CONNECTION_POOL
    with _POOL_LOCK:
        if _CONNECTION_POOL is None:
            _CONNECTION_POOL = ConnectionPool(
                endpoint=endpoint,
                max_connections=max_connections,
                acquire_timeout=acquire_timeout,
                connection_timeout=connection_timeout,
            )
        return _CONNECTION_POOL


async def close_connection_pool() -> None:
    """Close the global connection pool. Call on server shutdown."""
    global _CONNECTION_POOL
    with _POOL_LOCK:
        if _CONNECTION_POOL is not None:
            await _CONNECTION_POOL.close()
            _CONNECTION_POOL = None