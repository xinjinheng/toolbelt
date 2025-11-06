# -*- coding: utf-8 -*-"""
复杂数据结构序列化/反序列化空值安全处理引擎
"""
import json
import xml.etree.ElementTree as ET
from collections import Mapping, Sequence

try:
    import google.protobuf.json_format as protobuf_json
    import google.protobuf.message as protobuf_message
except ImportError:
    protobuf_json = None
    protobuf_message = None

class NullSafeSerializer:
    """空值安全序列化/反序列化引擎"""
    
    def __init__(self):
        # 序列化空值策略矩阵
        self.serialize_strategies = {
            'basic_type': {
                'required': 'raise',  # 必填基本类型为空时抛出异常
                'optional': 'default'  # 可选基本类型为空时填充默认值
            },
            'collection': {
                'required': 'empty',  # 必填集合为空时转换为空集合
                'optional': 'ignore'  # 可选集合为空时忽略
            },
            'object': {
                'required': 'default',  # 必填对象为空时使用默认实例
                'optional': 'ignore'  # 可选对象为空时忽略
            }
        }
        
        # 反序列化空值校验链
        self.deserialize_checks = [
            self._check_syntax_integrity,  # 语法校验
            self._check_semantic_integrity,  # 语义校验
            self._check_business_rules  # 业务规则校验
        ]
        
        # 空值溯源记录
        self.null_value_logs = []
    
    def _get_data_type(self, data):
        """获取数据类型"""
        if isinstance(data, (str, int, float, bool, type(None))):
            return 'basic_type'
        elif isinstance(data, Sequence) and not isinstance(data, str):
            return 'collection'
        elif isinstance(data, Mapping):
            return 'object'
        else:
            return 'unknown'
    
    def _get_default_value(self, data_type):
        """获取默认值"""
        if data_type == 'basic_type':
            return None
        elif data_type == 'collection':
            return []
        elif data_type == 'object':
            return {}
        else:
            return None
    
    def serialize(self, data, format='json', business_tags=None):
        """序列化数据"""
        business_tags = business_tags or {}
        self.null_value_logs = []
        
        # 应用空值处理策略
        processed_data = self._apply_serialize_strategy(data, business_tags)
        
        # 执行序列化
        if format == 'json':
            return json.dumps(processed_data), self.null_value_logs
        elif format == 'xml':
            return self._to_xml(processed_data), self.null_value_logs
        elif format == 'protobuf':
            if protobuf_json is None or protobuf_message is None:
                raise ImportError("Protocol Buffers support requires the 'google.protobuf' library")
            return self._to_protobuf(processed_data), self.null_value_logs
        else:
            raise ValueError(f"Unsupported format: {format}")
    
    def _apply_serialize_strategy(self, data, business_tags, path=''):
        """应用序列化空值策略"""
        if data is None:
            # 记录空值位置
            self.null_value_logs.append({
                'path': path,
                'source': 'original_data',
                'strategy': 'processed',
                'data_type': 'unknown'
            })
            return None
        
        data_type = self._get_data_type(data)
        is_required = business_tags.get(path, {}).get('required', False)
        
        # 获取策略
        if data_type in self.serialize_strategies:
            strategy = self.serialize_strategies[data_type]['required' if is_required else 'optional']
        else:
            strategy = 'default'
        
        # 应用策略
        if strategy == 'raise':
            if data is None:
                raise ValueError(f"Required field {path} is null")
            return data
        elif strategy == 'default':
            if data is None:
                default_value = self._get_default_value(data_type)
                self.null_value_logs.append({
                    'path': path,
                    'source': 'original_data',
                    'strategy': 'default_value',
                    'data_type': data_type,
                    'default_value': default_value
                })
                return default_value
            return data
        elif strategy == 'empty':
            if data is None or (data_type == 'collection' and len(data) == 0):
                empty_value = [] if data_type == 'collection' else {}
                self.null_value_logs.append({
                    'path': path,
                    'source': 'original_data',
                    'strategy': 'empty_value',
                    'data_type': data_type,
                    'empty_value': empty_value
                })
                return empty_value
            return data
        elif strategy == 'ignore':
            if data is None:
                self.null_value_logs.append({
                    'path': path,
                    'source': 'original_data',
                    'strategy': 'ignore',
                    'data_type': data_type
                })
                return None
            return data
        else:
            return data
    
    def _to_xml(self, data, root_tag='root'):
        """转换为XML格式"""
        root = ET.Element(root_tag)
        self._build_xml_element(root, data)
        return ET.tostring(root, encoding='utf-8').decode('utf-8')
    
    def _build_xml_element(self, parent, data):
        """构建XML元素"""
        if isinstance(data, Mapping):
            for key, value in data.items():
                element = ET.SubElement(parent, key)
                self._build_xml_element(element, value)
        elif isinstance(data, Sequence) and not isinstance(data, str):
            for item in data:
                element = ET.SubElement(parent, 'item')
                self._build_xml_element(element, item)
        else:
            parent.text = str(data)
    
    def _to_protobuf(self, data):
        """转换为Protocol Buffers格式"""
        if not isinstance(data, protobuf_message.Message):
            raise ValueError("Data must be a Protocol Buffers message")
        return protobuf_json.MessageToJson(data), self.null_value_logs
    
    def deserialize(self, data, format='json', schema=None, business_rules=None):
        """反序列化数据"""
        business_rules = business_rules or []
        self.null_value_logs = []
        
        # 执行反序列化校验链
        for check in self.deserialize_checks:
            check(data, format, schema)
        
        # 执行反序列化
        if format == 'json':
            deserialized_data = json.loads(data)
        elif format == 'xml':
            deserialized_data = self._from_xml(data)
        elif format == 'protobuf':
            if protobuf_json is None or protobuf_message is None:
                raise ImportError("Protocol Buffers support requires the 'google.protobuf' library")
            deserialized_data = self._from_protobuf(data, schema)
        else:
            raise ValueError(f"Unsupported format: {format}")
        
        # 应用空值兼容转换
        processed_data = self._apply_deserialize_strategy(deserialized_data)
        
        return processed_data, self.null_value_logs
    
    def _check_syntax_integrity(self, data, format, schema):
        """语法校验"""
        if format == 'json':
            try:
                json.loads(data)
            except json.JSONDecodeError:
                raise ValueError("Invalid JSON syntax")
        elif format == 'xml':
            try:
                ET.fromstring(data)
            except ET.ParseError:
                raise ValueError("Invalid XML syntax")
        # Protobuf语法校验由库自动处理
    
    def _check_semantic_integrity(self, data, format, schema):
        """语义校验"""
        # 简单的非空字段存在性检查
        if format == 'json' and schema:
            parsed_data = json.loads(data)
            for field in schema.get('required_fields', []):
                if field not in parsed_data:
                    raise ValueError(f"Required field {field} is missing")
    
    def _check_business_rules(self, data, format, schema):
        """业务规则校验"""
        # 可以扩展自定义业务规则
        pass
    
    def _from_xml(self, data):
        """从XML格式转换为Python对象"""
        root = ET.fromstring(data)
        return self._parse_xml_element(root)
    
    def _parse_xml_element(self, element):
        """解析XML元素"""
        if len(element) == 0:
            return element.text
        
        result = {}
        for child in element:
            child_data = self._parse_xml_element(child)
            if child.tag in result:
                if not isinstance(result[child.tag], list):
                    result[child.tag] = [result[child.tag]]
                result[child.tag].append(child_data)
            else:
                result[child.tag] = child_data
        
        return result
    
    def _from_protobuf(self, data, schema):
        """从Protocol Buffers格式转换为Python对象"""
        if not schema or not isinstance(schema, type) or not issubclass(schema, protobuf_message.Message):
            raise ValueError("Valid Protobuf schema is required")
        
        message = schema()
        protobuf_json.Parse(data, message)
        return message
    
    def _apply_deserialize_strategy(self, data, path=''):
        """应用反序列化空值策略"""
        if data is None:
            # 记录空值位置
            self.null_value_logs.append({
                'path': path,
                'source': 'deserialized_data',
                'strategy': 'null_to_safe',
                'data_type': 'unknown'
            })
            return None
        
        data_type = self._get_data_type(data)
        
        # 空值兼容转换
        if data_type == 'basic_type':
            return data
        elif data_type == 'collection':
            if data is None:
                safe_value = []
                self.null_value_logs.append({
                    'path': path,
                    'source': 'deserialized_data',
                    'strategy': 'null_to_empty_list',
                    'data_type': 'collection',
                    'safe_value': safe_value
                })
                return safe_value
            return data
        elif data_type == 'object':
            if data is None:
                safe_value = {}
                self.null_value_logs.append({
                    'path': path,
                    'source': 'deserialized_data',
                    'strategy': 'null_to_empty_dict',
                    'data_type': 'object',
                    'safe_value': safe_value
                })
                return safe_value
            
            # 递归处理对象的属性
            for key, value in data.items():
                new_path = f"{path}.{key}" if path else key
                data[key] = self._apply_deserialize_strategy(value, new_path)
            
            return data
        else:
            return data
