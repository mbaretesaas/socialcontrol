import pytest
import asyncio
from unittest.mock import MagicMock
from socialcontrol.farm.device_queue import DeviceCommandQueue, DeviceQueueManager


class TestDeviceQueue:

    @pytest.mark.asyncio
    async def test_queue_executes_sequential_commands(self):
        queue = DeviceCommandQueue("test-device-1")
        queue.start()
        
        execution_order = []
        
        async def task_1():
            await asyncio.sleep(0.05)
            execution_order.append(1)
            return "result1"
            
        async def task_2():
            execution_order.append(2)
            return "result2"
            
        # Enqueue both tasks
        fut1 = await queue.enqueue(task_1)
        fut2 = await queue.enqueue(task_2)
        
        # Await results
        res1 = await fut1
        res2 = await fut2
        
        assert res1 == "result1"
        assert res2 == "result2"
        assert execution_order == [1, 2]
        
        await queue.stop()

    @pytest.mark.asyncio
    async def test_queue_propagates_exceptions(self):
        queue = DeviceCommandQueue("test-device-2")
        queue.start()
        
        async def failing_task():
            raise ValueError("Test error in queue execution")
            
        fut = await queue.enqueue(failing_task)
        
        with pytest.raises(ValueError, match="Test error in queue execution"):
            await fut
            
        await queue.stop()

    @pytest.mark.asyncio
    async def test_manager_global_actions_concurrency(self):
        mock_adb = MagicMock()
        manager = DeviceQueueManager(mock_adb)
        
        executed_devices = []
        
        async def mock_global_cmd(device_serial):
            await asyncio.sleep(0.05)
            executed_devices.append(device_serial)
            return f"ok-{device_serial}"
            
        devices = ["device-A", "device-B", "device-C"]
        
        # Run global command
        results = await manager.run_global_command(devices, mock_global_cmd)
        
        assert len(results) == 3
        assert set(results) == {"ok-device-A", "ok-device-B", "ok-device-C"}
        assert set(executed_devices) == {"device-A", "device-B", "device-C"}
        
        await manager.close_all()
