# -*- coding: utf-8 -*-
"""
requests_toolbelt.exception_monitor
==================================

This module provides an exception monitoring system for the requests-toolbelt
library. It allows users to register callbacks for exception events, collect
statistics on exceptions, and sample exceptions to avoid log storms.
"""
import time
import threading
import collections
import random
from typing import Callable, Dict, List, Optional, Tuple, Any
from datetime import datetime, timedelta

from . import exceptions as exc


class ExceptionMonitor:
    """
    Exception monitoring system for requests-toolbelt.

    This class provides a centralized way to monitor exceptions occurring in
    the requests-toolbelt library. It supports:
    - Registering callbacks to be notified when exceptions occur
    - Collecting statistics on exception occurrences
    - Sampling exceptions to avoid log storms
    - Filtering exceptions based on component, type, or other criteria

    Example usage:

        >>> from requests_toolbelt import exception_monitor
        >>> monitor = exception_monitor.ExceptionMonitor()
        >>> 
        >>> def my_callback(exception, context):
        ...     print(f"Exception occurred: {exception}")
        ...     print(f"Context: {context}")
        >>> 
        >>> monitor.register_callback(my_callback)
        >>> 
        >>> # Enable monitoring
        >>> exception_monitor.enable(monitor)
        >>> 
        >>> # Later, disable monitoring
        >>> exception_monitor.disable()
    """

    def __init__(self, sample_rate: float = 1.0, max_stats_size: int = 1000):
        """
        Initialize the ExceptionMonitor.

        Args:
            sample_rate: The rate at which to sample exceptions (0.0 to 1.0).
                1.0 means all exceptions are processed, 0.0 means no exceptions.
            max_stats_size: The maximum number of exception statistics to keep.
        """
        self.sample_rate = sample_rate
        self.max_stats_size = max_stats_size
        self._callbacks = []
        self._stats = collections.deque(maxlen=max_stats_size)
        self._lock = threading.Lock()
        self._enabled = False

    def register_callback(self, callback: Callable[[Exception, Dict[str, Any]], None]):
        """
        Register a callback to be called when an exception occurs.

        Args:
            callback: A function that takes two arguments: the exception object
                and a context dictionary containing additional information.
        """
        with self._lock:
            self._callbacks.append(callback)

    def unregister_callback(self, callback: Callable[[Exception, Dict[str, Any]], None]):
        """
        Unregister a previously registered callback.

        Args:
            callback: The callback function to unregister.
        """
        with self._lock:
            if callback in self._callbacks:
                self._callbacks.remove(callback)

    def clear_callbacks(self):
        """Clear all registered callbacks."""
        with self._lock:
            self._callbacks.clear()

    def record_exception(self, exception: Exception, context: Optional[Dict[str, Any]] = None):
        """
        Record an exception and notify registered callbacks.

        Args:
            exception: The exception object to record.
            context: Additional context information about the exception.
        """
        if not self._enabled:
            return

        # Apply sampling
        if random.random() > self.sample_rate:
            return

        # Ensure context is a dictionary
        context = context or {}

        # Add default context information
        timestamp = datetime.utcnow()
        context.setdefault('timestamp', timestamp.isoformat())
        context.setdefault('exception_type', type(exception).__name__)
        
        # Add toolbelt-specific context if available
        if hasattr(exception, 'request_id'):
            context.setdefault('request_id', exception.request_id)
        if hasattr(exception, 'component'):
            context.setdefault('component', exception.component)
        if hasattr(exception, 'url'):
            context.setdefault('url', exception.url)

        # Record statistics
        stat = {
            'timestamp': timestamp,
            'exception_type': type(exception).__name__,
            'component': context.get('component'),
            'url': context.get('url'),
            'request_id': context.get('request_id')
        }

        with self._lock:
            self._stats.append(stat)

            # Notify callbacks
            for callback in self._callbacks:
                try:
                    callback(exception, context.copy())
                except Exception:
                    # Don't let callback errors propagate
                    pass

    def get_stats(self, 
                 start_time: Optional[datetime] = None, 
                 end_time: Optional[datetime] = None,
                 component: Optional[str] = None,
                 exception_type: Optional[str] = None) -> List[Dict[str, Any]]:
        """
        Get exception statistics filtered by time range, component, and/or exception type.

        Args:
            start_time: Only include exceptions occurring on or after this time.
            end_time: Only include exceptions occurring on or before this time.
            component: Only include exceptions from this component.
            exception_type: Only include exceptions of this type.

        Returns:
            A list of exception statistics dictionaries.
        """
        with self._lock:
            stats = list(self._stats)

        # Apply filters
        filtered_stats = []
        for stat in stats:
            if start_time and stat['timestamp'] < start_time:
                continue
            if end_time and stat['timestamp'] > end_time:
                continue
            if component and stat['component'] != component:
                continue
            if exception_type and stat['exception_type'] != exception_type:
                continue
            filtered_stats.append(stat)

        return filtered_stats

    def get_summary_stats(self, 
                        time_window: Optional[timedelta] = None) -> Dict[str, Any]:
        """
        Get summary statistics of exceptions.

        Args:
            time_window: Only include exceptions occurring within this time window
                before the current time.

        Returns:
            A dictionary containing summary statistics.
        """
        stats = self.get_stats(
            start_time=datetime.utcnow() - time_window if time_window else None
        )

        summary = {
            'total_exceptions': len(stats),
            'exception_types': collections.defaultdict(int),
            'components': collections.defaultdict(int),
            'time_window': time_window.total_seconds() if time_window else None
        }

        for stat in stats:
            summary['exception_types'][stat['exception_type']] += 1
            if stat['component']:
                summary['components'][stat['component']] += 1

        return summary

    def clear_stats(self):
        """Clear all exception statistics."""
        with self._lock:
            self._stats.clear()

    def enable(self):
        """Enable exception monitoring."""
        with self._lock:
            self._enabled = True

    def disable(self):
        """Disable exception monitoring."""
        with self._lock:
            self._enabled = False

    def is_enabled(self) -> bool:
        """Check if exception monitoring is enabled."""
        with self._lock:
            return self._enabled


# Global exception monitor instance
_global_monitor = ExceptionMonitor()


def enable(monitor: Optional[ExceptionMonitor] = None):
    """
    Enable exception monitoring with the given monitor.

    Args:
        monitor: The ExceptionMonitor instance to use. If None, the global
            monitor instance will be used.
    """
    global _global_monitor
    if monitor is not None:
        _global_monitor = monitor
    _global_monitor.enable()


def disable():
    """Disable exception monitoring."""
    _global_monitor.disable()


def is_enabled() -> bool:
    """Check if exception monitoring is enabled."""
    return _global_monitor.is_enabled()


def register_callback(callback: Callable[[Exception, Dict[str, Any]], None]):
    """Register a callback with the global exception monitor."""
    _global_monitor.register_callback(callback)


def unregister_callback(callback: Callable[[Exception, Dict[str, Any]], None]):
    """Unregister a callback from the global exception monitor."""
    _global_monitor.unregister_callback(callback)


def record_exception(exception: Exception, context: Optional[Dict[str, Any]] = None):
    """Record an exception with the global exception monitor."""
    _global_monitor.record_exception(exception, context)


def get_stats(**kwargs) -> List[Dict[str, Any]]:
    """Get statistics from the global exception monitor."""
    return _global_monitor.get_stats(**kwargs)


def get_summary_stats(**kwargs) -> Dict[str, Any]:
    """Get summary statistics from the global exception monitor."""
    return _global_monitor.get_summary_stats(**kwargs)


def clear_stats():
    """Clear statistics from the global exception monitor."""
    _global_monitor.clear_stats()


# Patch the exception classes to automatically record exceptions

def _patch_exception_init():
    """Patch the __init__ method of ToolbeltException to automatically record exceptions."""
    original_init = exc.ToolbeltException.__init__

    def patched_init(self, *args, **kwargs):
        original_init(self, *args, **kwargs)
        # Record the exception
        record_exception(self)

    exc.ToolbeltException.__init__ = patched_init


# Apply the patch when the module is imported
_patch_exception_init()
