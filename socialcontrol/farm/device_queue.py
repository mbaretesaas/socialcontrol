import asyncio
import inspect
from typing import Callable, List, Dict, Any
import structlog

logger = structlog.get_logger(__name__)


class DeviceCommandQueue:
    """Queue manager for serializing asynchronous commands to a single Android device."""

    def __init__(self, device_serial: str, maxsize: int = 20):
        self.device_serial = device_serial
        self._queue: asyncio.Queue = asyncio.Queue(maxsize=maxsize)
        self._worker_task: asyncio.Task | None = None

    def start(self):
        """Starts the background queue execution worker task."""
        if self._worker_task is None or self._worker_task.done():
            self._worker_task = asyncio.create_task(self._worker())

    async def stop(self):
        """Stops the queue execution worker task, cancelling pending commands."""
        if self._worker_task and not self._worker_task.done():
            self._worker_task.cancel()
            try:
                await self._worker_task
            except asyncio.CancelledError:
                pass
            self._worker_task = None

    async def enqueue(self, command: Callable, *args, **kwargs) -> asyncio.Future:
        """Enqueues a command (callable/coroutine) and returns a Future to await its result."""
        loop = asyncio.get_running_loop()
        future = loop.create_future()
        await self._queue.put((command, args, kwargs, future))
        return future

    async def _worker(self):
        """Background loop executing enqueued tasks sequentially."""
        try:
            while True:
                command, args, kwargs, future = await self._queue.get()
                try:
                    if future.cancelled():
                        continue

                    # Execute command (check if coroutine or standard callable)
                    if inspect.iscoroutinefunction(command):
                        res = await command(*args, **kwargs)
                    else:
                        res = command(*args, **kwargs)

                    if not future.done() and not future.cancelled():
                        future.set_result(res)
                except Exception as e:
                    logger.error("queue_command_failed", device=self.device_serial, error=str(e))
                    if not future.done() and not future.cancelled():
                        future.set_exception(e)
                finally:
                    self._queue.task_done()
        except asyncio.CancelledError:
            # Drain queue and cancel outstanding futures on shutdown
            while not self._queue.empty():
                _, _, _, future = self._queue.get_nowait()
                if not future.done() and not future.cancelled():
                    future.cancel()
                self._queue.task_done()
            raise


class DeviceQueueManager:
    """Manages active DeviceCommandQueue instances for all connected serial numbers."""

    def __init__(self, adb_client):
        self.adb_client = adb_client
        self._queues: Dict[str, DeviceCommandQueue] = {}
        self._lock = asyncio.Lock()

    async def get_queue(self, device_serial: str) -> DeviceCommandQueue:
        """Dynamically retrieves or creates a command queue for a device serial."""
        async with self._lock:
            if device_serial not in self._queues:
                queue = DeviceCommandQueue(device_serial)
                queue.start()
                self._queues[device_serial] = queue
            return self._queues[device_serial]

    async def enqueue_command(self, device_serial: str, command: Callable, *args, **kwargs) -> asyncio.Future:
        """Enqueues a command for a specific device serial and returns a Future."""
        queue = await self.get_queue(device_serial)
        return await queue.enqueue(command, *args, **kwargs)

    async def run_global_command(self, devices: List[str], command: Callable, *args, **kwargs) -> List[Any]:
        """Executes a command concurrently on all provided devices using asyncio.gather."""
        futures = []
        for serial in devices:
            fut = await self.enqueue_command(serial, command, serial, *args, **kwargs)
            futures.append(fut)
        
        # Gather all command executions
        return await asyncio.gather(*futures, return_exceptions=True)

    async def close_all(self):
        """Stops all active queues."""
        async with self._lock:
            for queue in self._queues.values():
                await queue.stop()
            self._queues.clear()
