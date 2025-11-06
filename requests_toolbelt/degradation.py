# -*- coding: utf-8 -*-"""
依赖服务不可用场景下的异常退化与恢复框架
"""
import time
import threading
import queue
import statistics
from collections import deque, defaultdict
import requests.exceptions

class ServiceHealthEvaluator:
    """服务健康度评估器"""
    
    def __init__(self, service_name, **kwargs):
        self.service_name = service_name
        
        # 配置参数
        self.metrics_window = kwargs.get('metrics_window', 100)  # 指标滑动窗口大小
        self.ewma_alpha = kwargs.get('ewma_alpha', 0.1)  # EWMA平滑系数
        self.health_check_interval = kwargs.get('health_check_interval', 5)  # 健康检查间隔
        
        # 指标数据
        self.connection_successes = deque(maxlen=self.metrics_window)
        self.response_times = deque(maxlen=self.metrics_window)
        self.error_codes = defaultdict(int)
        
        # EWMA健康分
        self.current_health_score = 100.0  # 初始健康分100
        
        # 线程本地存储
        self.local = threading.local()
    
    def record_metric(self, success, response_time=None, error_code=None):
        """记录服务调用指标"""
        self.connection_successes.append(success)
        if response_time:
            self.response_times.append(response_time)
        if error_code:
            self.error_codes[error_code] += 1
        
        # 更新健康分
        self._update_health_score()
    
    def _update_health_score(self):
        """使用EWMA算法更新健康分"""
        if not self.connection_successes:
            return
        
        # 计算连接成功率
        success_rate = sum(self.connection_successes) / len(self.connection_successes)
        
        # 计算平均响应时间
        avg_response_time = statistics.mean(self.response_times) if self.response_times else 0
        
        # 计算错误码分布
        total_errors = sum(self.error_codes.values())
        error_rate = total_errors / len(self.connection_successes) if self.connection_successes else 0
        
        # 综合计算健康分
        # 连接成功率权重60%，响应时间权重20%，错误率权重20%
        # 响应时间归一化处理（假设正常响应时间为1秒）
        response_time_score = max(0, 100 - (avg_response_time / 1.0) * 50)  # 超过2秒得0分
        
        new_score = (success_rate * 60) + (response_time_score * 20) + ((1 - error_rate) * 20)
        
        # 使用EWMA平滑
        self.current_health_score = self.ewma_alpha * new_score + (1 - self.ewma_alpha) * self.current_health_score
    
    def get_health_score(self):
        """获取当前健康分"""
        return self.current_health_score
    
    def reset_metrics(self):
        """重置指标"""
        self.connection_successes.clear()
        self.response_times.clear()
        self.error_codes.clear()
        self.current_health_score = 100.0

class DegradationStrategy:
    """退化策略"""
    
    def __init__(self, **kwargs):
        self.strategies = {
            'normal': self._normal_strategy,
            'cache_degradation': self._cache_degradation_strategy,
            'function_degradation': self._function_degradation_strategy,
            'circuit_break': self._circuit_break_strategy
        }
        
        # 配置参数
        self.cache = kwargs.get('cache', {})
        self.default_response = kwargs.get('default_response', {})
        self.base_data_response = kwargs.get('base_data_response', {})
    
    def _normal_strategy(self, request_func, *args, **kwargs):
        """正常调用策略"""
        return request_func(*args, **kwargs)
    
    def _cache_degradation_strategy(self, request_func, *args, **kwargs):
        """缓存降级策略"""
        # 尝试从缓存获取数据
        cache_key = f"{request_func.__name__}:{args}:{kwargs}"
        if cache_key in self.cache:
            return self.cache[cache_key]
        
        # 缓存不存在则调用正常策略
        try:
            response = request_func(*args, **kwargs)
            self.cache[cache_key] = response
            return response
        except Exception:
            # 调用失败则返回默认响应
            return self.default_response
    
    def _function_degradation_strategy(self, request_func, *args, **kwargs):
        """功能降级策略"""
        try:
            response = request_func(*args, **kwargs)
            return response
        except Exception:
            # 调用失败则返回基础数据
            return self.base_data_response
    
    def _circuit_break_strategy(self, request_func, *args, **kwargs):
        """熔断策略"""
        # 直接返回预设兜底响应
        return self.default_response
    
    def get_strategy(self, health_score):
        """根据健康分选择策略"""
        if health_score >= 80:
            return self.strategies['normal']
        elif 60 <= health_score < 80:
            return self.strategies['cache_degradation']
        elif 40 <= health_score < 60:
            return self.strategies['function_degradation']
        else:
            return self.strategies['circuit_break']
    
    def update_cache(self, key, value):
        """更新缓存"""
        self.cache[key] = value
    
    def clear_cache(self):
        """清除缓存"""
        self.cache.clear()

class RecoveryMechanism:
    """恢复重试机制"""
    
    def __init__(self, **kwargs):
        # 配置参数
        self.retry_interval = kwargs.get('retry_interval', 1)  # 初始重试间隔
        self.max_retry_interval = kwargs.get('max_retry_interval', 30)  # 最大重试间隔
        self.health_score_increase_threshold = kwargs.get('health_score_increase_threshold', 5)  # 健康分增长阈值
        self.consecutive_health_increases = kwargs.get('consecutive_health_increases', 3)  # 连续健康分增长次数
        
        # 状态变量
        self.retry_count = 0
        self.last_health_score = 100.0
        self.consecutive_increases = 0
    
    def get_retry_delay(self):
        """使用斐波那契数列计算重试间隔"""
        # 简单实现斐波那契数列重试间隔
        a, b = 0, 1
        for _ in range(min(self.retry_count, 10)):  # 限制最大斐波那契数
            a, b = b, a + b
        
        delay = min(a * self.retry_interval, self.max_retry_interval)
        self.retry_count += 1
        return delay
    
    def should_recover(self, current_health_score):
        """判断是否应该恢复服务"""
        # 检查健康分是否连续增长
        if current_health_score > self.last_health_score + self.health_score_increase_threshold:
            self.consecutive_increases += 1
        else:
            self.consecutive_increases = 0
        
        self.last_health_score = current_health_score
        
        return self.consecutive_increases >= self.consecutive_health_increases
    
    def reset_recovery_state(self):
        """重置恢复状态"""
        self.retry_count = 0
        self.last_health_score = 100.0
        self.consecutive_increases = 0

class DependencyIsolator:
    """依赖隔离"""
    
    def __init__(self, **kwargs):
        # 配置参数
        self.thread_pool_size = kwargs.get('thread_pool_size', 10)  # 线程池大小
        self.queue_size = kwargs.get('queue_size', 100)  # 队列大小
        
        # 创建线程池和队列
        self.request_queue = queue.Queue(maxsize=self.queue_size)
        self.threads = []
        self.running = False
    
    def start(self):
        """启动依赖隔离线程池"""
        if not self.running:
            self.running = True
            for _ in range(self.thread_pool_size):
                thread = threading.Thread(target=self._process_queue, daemon=True)
                self.threads.append(thread)
                thread.start()
    
    def stop(self):
        """停止依赖隔离线程池"""
        self.running = False
        for thread in self.threads:
            thread.join()
        self.threads = []
    
    def _process_queue(self):
        """处理请求队列"""
        while self.running:
            try:
                request_func, args, kwargs, callback = self.request_queue.get(timeout=1)
                try:
                    result = request_func(*args, **kwargs)
                    callback(True, result)
                except Exception as e:
                    callback(False, e)
                finally:
                    self.request_queue.task_done()
            except queue.Empty:
                continue
    
    def submit_request(self, request_func, *args, **kwargs):
        """提交请求到隔离线程池"""
        result_queue = queue.Queue()
        
        def callback(success, result):
            result_queue.put((success, result))
        
        try:
            self.request_queue.put((request_func, args, kwargs, callback), timeout=1)
            success, result = result_queue.get(timeout=5)
            if success:
                return result
            else:
                raise result
        except queue.Full:
            raise requests.exceptions.Timeout("Request queue is full")
        except queue.Empty:
            raise requests.exceptions.Timeout("Request processing timed out")

class DegradationFramework:
    """异常退化与恢复框架"""
    
    def __init__(self, service_name, **kwargs):
        self.service_name = service_name
        
        # 初始化各个组件
        self.health_evaluator = ServiceHealthEvaluator(service_name, **kwargs)
        self.degradation_strategy = DegradationStrategy(**kwargs)
        self.recovery_mechanism = RecoveryMechanism(**kwargs)
        self.dependency_isolator = DependencyIsolator(**kwargs)
        
        # 状态变量
        self.circuit_broken = False
        self.last_circuit_break_time = None
    
    def call_service(self, request_func, *args, **kwargs):
        """调用服务，应用退化与恢复策略"""
        start_time = time.time()
        
        try:
            # 检查熔断状态
            if self.circuit_broken:
                # 检查是否应该恢复
                health_score = self.health_evaluator.get_health_score()
                if self.recovery_mechanism.should_recover(health_score):
                    self.circuit_broken = False
                    self.recovery_mechanism.reset_recovery_state()
                else:
                    # 熔断状态下直接返回兜底响应
                    return self.degradation_strategy.strategies['circuit_break'](request_func, *args, **kwargs)
            
            # 获取当前健康分
            health_score = self.health_evaluator.get_health_score()
            
            # 选择退化策略
            strategy = self.degradation_strategy.get_strategy(health_score)
            
            # 使用依赖隔离提交请求
            response = self.dependency_isolator.submit_request(strategy, request_func, *args, **kwargs)
            
            # 记录成功指标
            response_time = time.time() - start_time
            self.health_evaluator.record_metric(True, response_time)
            
            return response
        
        except Exception as e:
            # 记录失败指标
            response_time = time.time() - start_time
            error_code = getattr(e, 'response', None)
            error_code = error_code.status_code if error_code else 500
            self.health_evaluator.record_metric(False, response_time, error_code)
            
            # 检查是否需要熔断
            health_score = self.health_evaluator.get_health_score()
            if health_score < 40:
                self.circuit_broken = True
                self.last_circuit_break_time = time.time()
            
            # 重试逻辑
            if isinstance(e, (requests.exceptions.ConnectionError, requests.exceptions.Timeout)):
                retry_delay = self.recovery_mechanism.get_retry_delay()
                time.sleep(retry_delay)
                return self.call_service(request_func, *args, **kwargs)
            
            raise
    
    def start(self):
        """启动框架"""
        self.dependency_isolator.start()
    
    def stop(self):
        """停止框架"""
        self.dependency_isolator.stop()
    
    def get_health_score(self):
        """获取当前健康分"""
        return self.health_evaluator.get_health_score()
    
    def update_cache(self, key, value):
        """更新缓存"""
        self.degradation_strategy.update_cache(key, value)
    
    def clear_cache(self):
        """清除缓存"""
        self.degradation_strategy.clear_cache()
    
    def reset(self):
        """重置框架状态"""
        self.health_evaluator.reset_metrics()
        self.recovery_mechanism.reset_recovery_state()
        self.circuit_broken = False
        self.last_circuit_break_time = None

def create_degradation_framework(service_name, **kwargs):
    """创建异常退化与恢复框架实例"""
    framework = DegradationFramework(service_name, **kwargs)
    framework.start()
    return framework

def configure_degradation_framework(framework, **kwargs):
    """配置异常退化与恢复框架"""
    # 可以扩展配置逻辑
    pass
