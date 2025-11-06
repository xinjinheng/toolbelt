# -*- coding: utf-8 -*-"""
多层级网络超时自适应治理框架
"""
import time
import hashlib
import threading
from collections import deque
from datetime import datetime
import requests.adapters

try:
    import psutil
except ImportError:
    psutil = None

class TimeoutAdapter(requests.adapters.HTTPAdapter):
    """超时自适应治理适配器"""
    
    def __init__(self, *args, **kwargs):
        super(TimeoutAdapter, self).__init__(*args, **kwargs)
        
        # 配置参数
        self.default_timeout = kwargs.get('default_timeout', 5.0)
        self.max_timeout = kwargs.get('max_timeout', 30.0)
        self.min_timeout = kwargs.get('min_timeout', 0.5)
        self.historical_window = kwargs.get('historical_window', 1000)  # 历史响应时间窗口大小
        self.circuit_breaker_threshold = kwargs.get('circuit_breaker_threshold', 50)  # 熔断阈值（错误率百分比）
        self.circuit_breaker_timeout = kwargs.get('circuit_breaker_timeout', 60)  # 熔断超时时间
        
        # 状态变量
        self.response_times = deque(maxlen=self.historical_window)
        self.error_count = 0
        self.success_count = 0
        self.circuit_breaker_open = False
        self.circuit_breaker_opened_time = None
        self.request_count = 0
        
        # 线程本地存储
        self.local = threading.local()
    
    def calculate_dynamic_timeout(self):
        """基于历史响应时间和服务负载计算动态超时值"""
        if not self.response_times:
            return self.default_timeout
        
        # 计算95%分位响应时间
        sorted_times = sorted(self.response_times)
        p95_index = int(len(sorted_times) * 0.95)
        p95_response_time = sorted_times[p95_index]
        
        # 获取服务负载（CPU和内存使用率）
        load_factor = 0.0
        if psutil is not None:
            try:
                cpu_usage = psutil.cpu_percent()
                memory_usage = psutil.virtual_memory().percent
                # 根据负载调整超时值
                load_factor = (cpu_usage + memory_usage) / 200  # 0-1之间的负载因子
            except Exception:
                pass  # 忽略psutil异常
        
        dynamic_timeout = p95_response_time * (1 + load_factor)
        
        # 确保超时值在合理范围内
        return max(self.min_timeout, min(self.max_timeout, dynamic_timeout))
    
    def is_request_idempotent(self, method):
        """判断请求是否幂等"""
        return method in ['GET', 'HEAD', 'OPTIONS', 'PUT', 'DELETE']
    
    def calculate_request_hash(self, request):
        """计算请求哈希值，用于判断请求是否相同"""
        hash_input = f"{request.method}:{request.url}:{request.body}"
        return hashlib.md5(hash_input.encode('utf-8')).hexdigest()
    
    def should_retry(self, method, status_code):
        """判断是否应该重试请求"""
        if not self.is_request_idempotent(method):
            return False
        
        # 服务健康度检查（错误率≤5%）
        total_requests = self.success_count + self.error_count
        if total_requests == 0:
            return True
        
        error_rate = (self.error_count / total_requests) * 100
        if error_rate > 5:
            return False
        
        # 可重试的状态码
        retry_status_codes = [500, 502, 503, 504, 408]
        return status_code in retry_status_codes
    
    def get_retry_delay(self, retry_count):
        """获取重试延迟（指数退避策略）"""
        return min(1 * (2 ** retry_count), 30)  # 指数退避，最大30秒
    
    def check_circuit_breaker(self):
        """检查熔断状态"""
        if not self.circuit_breaker_open:
            return False
        
        # 检查熔断是否应该关闭
        elapsed_time = time.time() - self.circuit_breaker_opened_time
        if elapsed_time >= self.circuit_breaker_timeout:
            self.circuit_breaker_open = False
            self.circuit_breaker_opened_time = None
            self.error_count = 0
            self.success_count = 0
            return False
        
        return True
    
    def trigger_circuit_breaker(self):
        """触发熔断"""
        self.circuit_breaker_open = True
        self.circuit_breaker_opened_time = time.time()
    
    def send(self, request, stream=False, timeout=None, verify=True, cert=None, proxies=None):
        """发送请求，实现超时治理逻辑"""
        # 检查熔断状态
        if self.check_circuit_breaker():
            raise requests.exceptions.Timeout("Circuit breaker is open")
        
        # 计算动态超时值
        if timeout is None:
            timeout = self.calculate_dynamic_timeout()
        
        retry_count = 0
        max_retries = 3
        
        while retry_count <= max_retries:
            try:
                start_time = time.time()
                response = super(TimeoutAdapter, self).send(
                    request, stream=stream, timeout=timeout, verify=verify, cert=cert, proxies=proxies
                )
                end_time = time.time()
                
                # 记录响应时间
                response_time = end_time - start_time
                self.response_times.append(response_time)
                
                # 更新统计信息
                if response.status_code < 400:
                    self.success_count += 1
                else:
                    self.error_count += 1
                
                # 检查是否需要触发熔断
                total_requests = self.success_count + self.error_count
                if total_requests >= 100:  # 至少100个请求后才检查熔断
                    error_rate = (self.error_count / total_requests) * 100
                    if error_rate >= self.circuit_breaker_threshold:
                        self.trigger_circuit_breaker()
                
                # 检查是否需要重试
                if self.should_retry(request.method, response.status_code):
                    retry_count += 1
                    time.sleep(self.get_retry_delay(retry_count))
                    continue
                
                return response
            
            except requests.exceptions.Timeout:
                end_time = time.time()
                response_time = end_time - start_time
                self.response_times.append(response_time)
                self.error_count += 1
                
                # 检查是否需要触发熔断
                total_requests = self.success_count + self.error_count
                if total_requests >= 100:
                    error_rate = (self.error_count / total_requests) * 100
                    if error_rate >= self.circuit_breaker_threshold:
                        self.trigger_circuit_breaker()
                
                # 检查是否需要重试
                if self.should_retry(request.method, 408):  # 408是超时状态码
                    retry_count += 1
                    time.sleep(self.get_retry_delay(retry_count))
                    continue
                
                raise
            
            except requests.exceptions.RequestException:
                self.error_count += 1
                
                # 检查是否需要触发熔断
                total_requests = self.success_count + self.error_count
                if total_requests >= 100:
                    error_rate = (self.error_count / total_requests) * 100
                    if error_rate >= self.circuit_breaker_threshold:
                        self.trigger_circuit_breaker()
                
                raise
    
    def __getstate__(self):
        """序列化对象"""
        state = super(TimeoutAdapter, self).__getstate__()
        state.update({
            'default_timeout': self.default_timeout,
            'max_timeout': self.max_timeout,
            'min_timeout': self.min_timeout,
            'historical_window': self.historical_window,
            'circuit_breaker_threshold': self.circuit_breaker_threshold,
            'circuit_breaker_timeout': self.circuit_breaker_timeout,
            'response_times': list(self.response_times),
            'error_count': self.error_count,
            'success_count': self.success_count,
            'circuit_breaker_open': self.circuit_breaker_open,
            'circuit_breaker_opened_time': self.circuit_breaker_opened_time,
            'request_count': self.request_count
        })
        return state
    
    def __setstate__(self, state):
        """反序列化对象"""
        super(TimeoutAdapter, self).__setstate__(state)
        self.default_timeout = state['default_timeout']
        self.max_timeout = state['max_timeout']
        self.min_timeout = state['min_timeout']
        self.historical_window = state['historical_window']
        self.circuit_breaker_threshold = state['circuit_breaker_threshold']
        self.circuit_breaker_timeout = state['circuit_breaker_timeout']
        self.response_times = deque(state['response_times'], maxlen=self.historical_window)
        self.error_count = state['error_count']
        self.success_count = state['success_count']
        self.circuit_breaker_open = state['circuit_breaker_open']
        self.circuit_breaker_opened_time = state['circuit_breaker_opened_time']
        self.request_count = state['request_count']
        self.local = threading.local()
