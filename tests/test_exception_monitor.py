import pytest
import time
from requests_toolbelt import exception_monitor
from requests_toolbelt.exceptions import ToolbeltException, NetworkException

class TestExceptionMonitor:
    def test_register_callback(self):
        # 测试注册回调函数
        def callback(exception):
            callback.called = True
            callback.exception = exception
        callback.called = False
        callback.exception = None
        
        exception_monitor.register_callback(callback)
        
        # 触发异常
        try:
            raise ToolbeltException("Test exception", component="test")
        except ToolbeltException as e:
            exception_monitor.record_exception(e)
        
        # 验证回调被调用
        assert callback.called
        assert callback.exception is not None
        assert callback.exception.message == "Test exception"
        assert callback.exception.component == "test"
        
        # 清理回调
        exception_monitor._callbacks.remove(callback)
    
    def test_exception_statistics(self):
        # 测试异常统计功能
        # 清除现有统计
        exception_monitor._statistics.clear()
        
        # 触发多个异常
        for i in range(5):
            try:
                raise NetworkException(f"Test network exception {i}", component="test")
            except NetworkException as e:
                exception_monitor.record_exception(e)
        
        # 验证统计
        stats = exception_monitor.get_statistics()
        assert stats["NetworkException"]["test"] == 5
        assert sum(sum(component.values()) for component in stats.values()) == 5
    
    def test_sampling(self):
        # 测试采样机制
        # 清除现有统计
        exception_monitor._statistics.clear()
        
        # 设置采样率为50%
        exception_monitor.set_sampling_rate(0.5)
        
        # 触发多个异常
        for i in range(100):
            try:
                raise ToolbeltException(f"Test exception {i}", component="test")
            except ToolbeltException as e:
                exception_monitor.record_exception(e)
        
        # 验证采样后统计数量在40-60之间（考虑随机性）
        stats = exception_monitor.get_statistics()
        count = stats["ToolbeltException"]["test"]
        assert 40 <= count <= 60, f"Expected 40-60 exceptions, got {count}"
        
        # 恢复默认采样率
        exception_monitor.set_sampling_rate(1.0)
    
    def test_exception_with_request_id(self):
        # 测试带有request_id的异常
        try:
            raise ToolbeltException("Test exception", component="test", request_id="test-123")
        except ToolbeltException as e:
            exception_monitor.record_exception(e)
        
        # 验证异常信息
        assert e.request_id == "test-123"
        assert e.timestamp is not None
        assert e.to_dict() == {
            'message': 'Test exception',
            'request_id': 'test-123',
            'timestamp': e.timestamp,
            'component': 'test',
            'type': 'ToolbeltException'
        }
    
    def test_exception_chain(self):
        # 测试异常链
        try:
            raise ValueError("Original error")
        except ValueError as e:
            try:
                raise ToolbeltException("Wrapped exception", component="test").with_traceback(e.__traceback__)
            except ToolbeltException as te:
                exception_monitor.record_exception(te)
        
        # 验证异常链
        assert te.__cause__ is None
        assert te.__context__ is not None
        assert isinstance(te.__context__, ValueError)
        assert str(te.__context__) == "Original error"