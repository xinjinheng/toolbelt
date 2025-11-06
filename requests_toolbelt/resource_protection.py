# -*- coding: utf-8 -*-"""
跨线程/进程的资源释放异常防护系统
"""
import threading
import multiprocessing
import time
import traceback
import os
import socket
import fcntl
import struct
from collections import defaultdict, deque

class ResourceWrapper:
    """资源包装器基类，用于追踪资源生命周期"""
    
    def __init__(self, resource, resource_type, **kwargs):
        self.resource = resource
        self.resource_type = resource_type
        self.creation_time = time.time()
        self.thread_id = threading.get_ident()
        self.process_id = os.getpid()
        self.call_stack = traceback.extract_stack()[:-1]  # 排除当前构造函数
        self.released = False
        self.release_time = None
        
        # 注册资源
        ResourceManager.register_resource(self)
    
    def release(self):
        """释放资源"""
        if not self.released:
            try:
                if hasattr(self.resource, 'close'):
                    self.resource.close()
                elif hasattr(self.resource, 'release'):
                    self.resource.release()
                # 其他资源类型的释放逻辑
            except Exception:
                pass
            finally:
                self.released = True
                self.release_time = time.time()
                ResourceManager.unregister_resource(self)
    
    def __enter__(self):
        """上下文管理器进入"""
        return self.resource
    
    def __exit__(self, exc_type, exc_val, exc_tb):
        """上下文管理器退出，自动释放资源"""
        self.release()
    
    def __del__(self):
        """对象被垃圾回收时释放资源"""
        self.release()

class NetworkConnectionWrapper(ResourceWrapper):
    """网络连接资源包装器"""
    
    def __init__(self, resource, **kwargs):
        super(NetworkConnectionWrapper, self).__init__(resource, 'network_connection', **kwargs)
    
    def release(self):
        """优雅关闭网络连接"""
        if not self.released:
            try:
                # 发送FIN包优雅关闭连接
                if hasattr(self.resource, 'shutdown'):
                    self.resource.shutdown(socket.SHUT_RDWR)
            except Exception:
                pass
            finally:
                super(NetworkConnectionWrapper, self).release()

class FileHandleWrapper(ResourceWrapper):
    """文件句柄资源包装器"""
    
    def __init__(self, resource, **kwargs):
        super(FileHandleWrapper, self).__init__(resource, 'file_handle', **kwargs)
    
    def release(self):
        """强制关闭文件句柄"""
        if not self.released:
            try:
                # 强制关闭文件句柄
                if hasattr(self.resource, 'fileno'):
                    fd = self.resource.fileno()
                    # 使用操作系统底层API关闭文件句柄
                    os.close(fd)
            except Exception:
                pass
            finally:
                super(FileHandleWrapper, self).release()

class LockWrapper(ResourceWrapper):
    """锁资源包装器"""
    
    def __init__(self, resource, **kwargs):
        super(LockWrapper, self).__init__(resource, 'lock', **kwargs)
        self.timeout = kwargs.get('timeout', 30)  # 默认30秒超时
    
    def release(self):
        """超时自动释放锁"""
        if not self.released:
            try:
                # 尝试释放锁
                if hasattr(self.resource, 'release'):
                    self.resource.release()
            except Exception:
                pass
            finally:
                super(LockWrapper, self).release()

class ResourceManager:
    """资源管理器，用于追踪和管理所有资源"""
    
    # 类级别的资源跟踪
    resources = defaultdict(list)
    lock = threading.Lock()
    
    # 泄漏检测配置
    leak_detection_threshold = 30  # 默认30秒
    leak_detection_interval = 60  # 每60秒检查一次
    sliding_window_size = 100  # 滑动窗口大小
    
    # 资源使用统计
    resource_usage_stats = defaultdict(lambda: {
        'total_created': 0,
        'total_released': 0,
        'leaked': 0,
        'avg_holding_time': 0.0
    })
    
    # 泄漏检测线程
    detection_thread = None
    detection_running = False
    
    @classmethod
    def register_resource(cls, resource_wrapper):
        """注册资源"""
        with cls.lock:
            resource_id = id(resource_wrapper)
            cls.resources[resource_id] = resource_wrapper
            
            # 更新统计信息
            stats = cls.resource_usage_stats[resource_wrapper.resource_type]
            stats['total_created'] += 1
    
    @classmethod
    def unregister_resource(cls, resource_wrapper):
        """注销资源"""
        with cls.lock:
            resource_id = id(resource_wrapper)
            if resource_id in cls.resources:
                del cls.resources[resource_id]
                
                # 更新统计信息
                stats = cls.resource_usage_stats[resource_wrapper.resource_type]
                stats['total_released'] += 1
                
                # 计算平均持有时间
                holding_time = resource_wrapper.release_time - resource_wrapper.creation_time
                stats['avg_holding_time'] = (stats['avg_holding_time'] * (stats['total_released'] - 1) + holding_time) / stats['total_released']
    
    @classmethod
    def detect_leaks(cls):
        """检测资源泄漏"""
        with cls.lock:
            current_time = time.time()
            leaked_resources = []
            
            for resource_id, resource_wrapper in cls.resources.items():
                holding_time = current_time - resource_wrapper.creation_time
                if holding_time > cls.leak_detection_threshold:
                    leaked_resources.append(resource_wrapper)
                    
                    # 更新泄漏统计
                    stats = cls.resource_usage_stats[resource_wrapper.resource_type]
                    stats['leaked'] += 1
            
            return leaked_resources
    
    @classmethod
    def force_release_leaked_resources(cls):
        """强制释放泄漏的资源"""
        leaked_resources = cls.detect_leaks()
        
        for resource_wrapper in leaked_resources:
            try:
                resource_wrapper.release()
            except Exception:
                pass
        
        return len(leaked_resources)
    
    @classmethod
    def start_leak_detection(cls):
        """启动泄漏检测线程"""
        if not cls.detection_running:
            cls.detection_running = True
            cls.detection_thread = threading.Thread(target=cls._detection_loop, daemon=True)
            cls.detection_thread.start()
    
    @classmethod
    def stop_leak_detection(cls):
        """停止泄漏检测线程"""
        cls.detection_running = False
        if cls.detection_thread:
            cls.detection_thread.join()
    
    @classmethod
    def _detection_loop(cls):
        """泄漏检测循环"""
        while cls.detection_running:
            cls.force_release_leaked_resources()
            time.sleep(cls.leak_detection_interval)
    
    @classmethod
    def generate_usage_report(cls):
        """生成资源使用报告"""
        with cls.lock:
            report = {
                'timestamp': time.time(),
                'resource_stats': dict(cls.resource_usage_stats),
                'total_resources': len(cls.resources),
                'leak_detection_threshold': cls.leak_detection_threshold,
                'leak_detection_interval': cls.leak_detection_interval
            }
            
            # 生成热力图数据
            heatmap_data = defaultdict(int)
            for resource_id, resource_wrapper in cls.resources.items():
                # 使用调用栈的前几行作为热力图的键
                if resource_wrapper.call_stack:
                    stack_key = tuple(traceback.format_stack(frame) for frame in resource_wrapper.call_stack[:2])
                    heatmap_data[stack_key] += 1
            
            report['heatmap'] = dict(heatmap_data)
            
            return report
    
    @classmethod
    def configure(cls, **kwargs):
        """配置资源管理器"""
        with cls.lock:
            if 'leak_detection_threshold' in kwargs:
                cls.leak_detection_threshold = kwargs['leak_detection_threshold']
            if 'leak_detection_interval' in kwargs:
                cls.leak_detection_interval = kwargs['leak_detection_interval']
            if 'sliding_window_size' in kwargs:
                cls.sliding_window_size = kwargs['sliding_window_size']

def wrap_network_connection(connection):
    """包装网络连接"""
    return NetworkConnectionWrapper(connection)

def wrap_file_handle(file_obj):
    """包装文件句柄"""
    return FileHandleWrapper(file_obj)

def wrap_lock(lock_obj, timeout=30):
    """包装锁"""
    return LockWrapper(lock_obj, timeout=timeout)

def start_resource_protection():
    """启动资源保护系统"""
    ResourceManager.start_leak_detection()

def stop_resource_protection():
    """停止资源保护系统"""
    ResourceManager.stop_leak_detection()

def get_resource_usage_report():
    """获取资源使用报告"""
    return ResourceManager.generate_usage_report()

def configure_resource_protection(**kwargs):
    """配置资源保护系统"""
    ResourceManager.configure(**kwargs)
