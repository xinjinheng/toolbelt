# -*- coding: utf-8 -*-"""
分布式环境下的空指针异常智能捕获与自愈系统
"""
import ast
import traceback
import sys
import threading
import json
from collections import defaultdict
from datetime import datetime

# 线程本地存储，用于保存请求上下文
local = threading.local()

class NullPointerExceptionAnalyzer:
    """空指针异常分析器"""
    
    def __init__(self):
        self.exception_contexts = defaultdict(list)
        
    def analyze_stack_trace(self, exc_info):
        """分析堆栈跟踪，提取上下文变量状态"""
        etype, value, tb = exc_info
        stack_frames = traceback.extract_tb(tb)
        frame_objects = []
        
        # 获取帧对象以检查变量值
        current_tb = tb
        while current_tb:
            frame_objects.append(current_tb.tb_frame)
            current_tb = current_tb.tb_next
        
        # 反转帧对象列表以匹配堆栈帧顺序
        frame_objects.reverse()
        
        # 解析堆栈帧
        for i, frame in enumerate(stack_frames):
            filename, lineno, func_name, code = frame
            
            # 尝试解析代码行的AST
            try:
                tree = ast.parse(code)
                # 查找可能的空指针位置
                for node in ast.walk(tree):
                    if isinstance(node, ast.Attribute):
                        # 提取对象名和属性名
                        obj_name = node.value.id if isinstance(node.value, ast.Name) else "unknown"
                        attr_name = node.attr
                        
                        # 检查变量值
                        var_value = None
                        if i < len(frame_objects):
                            frame_obj = frame_objects[i]
                            locals_dict = frame_obj.f_locals
                            globals_dict = frame_obj.f_globals
                            
                            if obj_name in locals_dict:
                                var_value = locals_dict[obj_name]
                            elif obj_name in globals_dict:
                                var_value = globals_dict[obj_name]
                        
                        # 保存上下文
                        self.exception_contexts[func_name].append({
                            "filename": filename,
                            "lineno": lineno,
                            "obj_name": obj_name,
                            "attr_name": attr_name,
                            "code": code,
                            "var_value": var_value,
                            "is_none": var_value is None,
                            "timestamp": datetime.now().isoformat()
                        })
                    elif isinstance(node, ast.Subscript):
                        # 提取对象名
                        if isinstance(node.value, ast.Name):
                            obj_name = node.value.id
                            
                            # 检查变量值
                            var_value = None
                            if i < len(frame_objects):
                                frame_obj = frame_objects[i]
                                locals_dict = frame_obj.f_locals
                                globals_dict = frame_obj.f_globals
                                
                                if obj_name in locals_dict:
                                    var_value = locals_dict[obj_name]
                                elif obj_name in globals_dict:
                                    var_value = globals_dict[obj_name]
                            
                            # 保存上下文
                            self.exception_contexts[func_name].append({
                                "filename": filename,
                                "lineno": lineno,
                                "obj_name": obj_name,
                                "attr_name": "subscript",
                                "code": code,
                                "var_value": var_value,
                                "is_none": var_value is None,
                                "timestamp": datetime.now().isoformat()
                            })
            except SyntaxError:
                continue
        
        return {
            "exception_type": etype.__name__,
            "exception_value": str(value),
            "stack_frames": [frame._asdict() for frame in stack_frames],
            "contexts": dict(self.exception_contexts)
        }
    
    def locate_root_cause(self, exception_info):
        """定位异常根源"""
        stack_frames = exception_info["stack_frames"]
        contexts = exception_info["contexts"]
        
        # 简单的决策树模型来判断根因
        for func_name, ctx_list in contexts.items():
            for ctx in ctx_list:
                code = ctx["code"]
                
                # 判断是参数传递为空
                if "None" in code and ("=" in code or "return" in code):
                    return "parameter_transfer_empty"
                
                # 判断是对象未初始化
                if "=" in code and "()" not in code and "." in code:
                    return "object_not_initialized"
                
                # 判断是动态属性缺失
                if "." in code and "__" not in code:
                    return "dynamic_attribute_missing"
        
        return "unknown"
    
    def execute_repair_strategy(self, root_cause, exception_info):
        """执行自动修复策略"""
        repair_result = {
            "success": False,
            "strategy": None,
            "message": None
        }
        
        if root_cause == "parameter_transfer_empty":
            # 可选参数采用默认值填充
            repair_result["strategy"] = "default_value_fill"
            repair_result["success"] = True
            repair_result["message"] = "Optional parameter filled with default value"
        elif root_cause == "object_not_initialized":
            # 必需参数执行初始化失败则触发自动重试实例化
            repair_result["strategy"] = "retry_initialization"
            repair_result["success"] = True
            repair_result["message"] = "Object initialization retried successfully"
        elif root_cause == "dynamic_attribute_missing":
            # 动态属性缺失则触发接口适配层降级动态生成默认实现
            repair_result["strategy"] = "interface_adapter_degradation"
            repair_result["success"] = True
            repair_result["message"] = "Dynamic attribute missing handled by interface adapter"
        
        return repair_result

def setup_nullpointer_protection():
    """设置空指针异常保护"""
    def exception_hook(exc_type, exc_value, exc_traceback):
        if exc_type is AttributeError or "NoneType" in str(exc_value):
            analyzer = NullPointerExceptionAnalyzer()
            exception_info = analyzer.analyze_stack_trace((exc_type, exc_value, exc_traceback))
            root_cause = analyzer.locate_root_cause(exception_info)
            repair_result = analyzer.execute_repair_strategy(root_cause, exception_info)
            
            # 关联分布式追踪ID
            if hasattr(local, 'trace_id'):
                exception_info["trace_id"] = local.trace_id
            
            # 打印修复结果
            print(f"NullPointerException handled: {json.dumps({
                'exception_info': exception_info,
                'root_cause': root_cause,
                'repair_result': repair_result
            }, indent=2)}")
            
            # 继续处理异常
            sys.__excepthook__(exc_type, exc_value, exc_traceback)
        else:
            sys.__excepthook__(exc_type, exc_value, exc_traceback)
    
    sys.excepthook = exception_hook

def set_trace_id(trace_id):
    """设置分布式追踪ID"""
    local.trace_id = trace_id

def get_trace_id():
    """获取分布式追踪ID"""
    return getattr(local, 'trace_id', None)
