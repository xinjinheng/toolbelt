# -*- coding: utf-8 -*-
"""
requests-toolbelt
=================

See https://toolbelt.readthedocs.io/ for documentation

:copyright: (c) 2014 by Ian Cordasco and Cory Benfield
:license: Apache v2.0, see LICENSE for more details
"""

from .adapters import SSLAdapter, SourceAddressAdapter, TimeoutAdapter
from .auth.guess import GuessAuth
from .multipart import (
    MultipartEncoder, MultipartEncoderMonitor, MultipartDecoder,
    ImproperBodyPartContentException, NonMultipartContentTypeException
    )
from .streaming_iterator import StreamingIterator
from .utils.user_agent import user_agent
from .nullpointer import setup_nullpointer_protection, set_trace_id, get_trace_id
from .nullsafe_serializer import NullSafeSerializer
from .resource_protection import (
    wrap_network_connection, wrap_file_handle, wrap_lock,
    start_resource_protection, stop_resource_protection,
    get_resource_usage_report, configure_resource_protection
)
from .degradation import create_degradation_framework, configure_degradation_framework

__title__ = 'requests-toolbelt'
__authors__ = 'Ian Cordasco, Cory Benfield'
__license__ = 'Apache v2.0'
__copyright__ = 'Copyright 2014 Ian Cordasco, Cory Benfield'
__version__ = '1.0.0'
__version_info__ = tuple(int(i) for i in __version__.split('.'))

__all__ = [
    'GuessAuth', 'MultipartEncoder', 'MultipartEncoderMonitor',
    'MultipartDecoder', 'SSLAdapter', 'SourceAddressAdapter', 'TimeoutAdapter',
    'StreamingIterator', 'user_agent', 'ImproperBodyPartContentException',
    'NonMultipartContentTypeException', '__title__', '__authors__',
    '__license__', '__copyright__', '__version__', '__version_info__',
    'setup_nullpointer_protection', 'set_trace_id', 'get_trace_id',
    'NullSafeSerializer',
    'wrap_network_connection', 'wrap_file_handle', 'wrap_lock',
    'start_resource_protection', 'stop_resource_protection',
    'get_resource_usage_report', 'configure_resource_protection',
    'create_degradation_framework', 'configure_degradation_framework'
]
