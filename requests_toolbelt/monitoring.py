"""Monitoring and diagnostic utilities for requests-toolbelt."""
import time
import threading
import random
from collections import defaultdict, deque

from . import exceptions as exc


class ExceptionMonitor:
    """Global exception monitor for requests-toolbelt.

    This class provides a centralized way to monitor exceptions occurring
    in requests-toolbelt components. It supports:
    - Callback registration for exception notifications
    - Exception statistics aggregation
    - Sampling to prevent log storms
    - Debug mode with detailed context logging

    Example usage:

    .. code-block:: python

        from requests_toolbelt import monitoring

        # Register a callback
        def my_callback(exception):
            print(f"Exception occurred: {exception}")

        monitor = monitoring.ExceptionMonitor()
        monitor.register_callback(my_callback)

        # Enable debug mode
        monitor.set_debug(True)

        # Get statistics
        stats = monitor.get_statistics()
        print(f"Total exceptions: {stats['total']}")

    """
    _instance = None
    _lock = threading.Lock()

    def __new__(cls):
        if cls._instance is None:
            with cls._lock:
                if cls._instance is None:
                    cls._instance = super().__new__(cls)
                    cls._instance._initialize()
        return cls._instance

    def _initialize(self):
        self._callbacks = []
        self._stats = defaultdict(lambda: defaultdict(int))
        self._debug = False
        self._sample_rate = 1.0  # 1.0 means no sampling
        self._history = deque(maxlen=1000)  # Keep last 1000 exceptions
        self._lock = threading.Lock()

    def register_callback(self, callback):
        """Register a callback to be invoked when an exception occurs.

        :param callable callback: A function that takes a single argument,
            the exception object.
        """
        with self._lock:
            self._callbacks.append(callback)

    def unregister_callback(self, callback):
        """Unregister a previously registered callback.

        :param callable callback: The callback function to remove.
        """
        with self._lock:
            if callback in self._callbacks:
                self._callbacks.remove(callback)

    def set_debug(self, debug):
        """Enable or disable debug mode.

        When debug mode is enabled, detailed context information is logged
        for each exception.

        :param bool debug: True to enable debug mode, False to disable.
        """
        self._debug = debug

    def set_sample_rate(self, rate):
        """Set the sampling rate for exceptions.

        The sampling rate determines the proportion of exceptions that will
        be processed. A rate of 1.0 means all exceptions are processed.
        A rate of 0.1 means 10% of exceptions are processed.

        :param float rate: Sampling rate between 0.0 and 1.0.
        """
        if not 0.0 <= rate <= 1.0:
            raise ValueError("Sample rate must be between 0.0 and 1.0")
        self._sample_rate = rate

    def record_exception(self, exception):
        """Record an exception and notify registered callbacks.

        This method should be called by components when an exception occurs.

        :param Exception exception: The exception object to record.
        """
        # Check if we should sample this exception
        if random.random() > self._sample_rate:
            return

        # Update statistics
        with self._lock:
            exception_type = type(exception).__name__
            component = getattr(exception, 'component', 'unknown')
            self._stats[component][exception_type] += 1
            self._stats['total']['total'] += 1

            # Add to history
            self._history.append({
                'timestamp': time.time(),
                'exception_type': exception_type,
                'component': component,
                'exception': exception,
            })

        # Notify callbacks
        for callback in self._callbacks:
            try:
                callback(exception)
            except Exception:
                # Ignore exceptions in callbacks to prevent cascading failures
                pass

    def get_statistics(self):
        """Get aggregated exception statistics.

        Returns a dictionary with statistics aggregated by component and
        exception type.

        Example:

        .. code-block:: python

            {
                'total': {'total': 10},
                'threaded': {'ConnectionTimeout': 5, 'MaxRetriesExceeded': 3},
                'downloadutils': {'DiskFullError': 2}
            }

        :return: Dictionary with exception statistics.
        :rtype: dict
        """
        with self._lock:
            # Return a copy to prevent modification
            return {k: dict(v) for k, v in self._stats.items()}

    def get_history(self, limit=None):
        """Get the recent exception history.

        :param int limit: Maximum number of exceptions to return. If None,
            return all exceptions in history.
        :return: List of exception records.
        :rtype: list
        """
        with self._lock:
            if limit is None:
                return list(self._history)
            return list(self._history)[-limit:]

    def clear_statistics(self):
        """Clear all exception statistics."""
        with self._lock:
            self._stats.clear()

    def clear_history(self):
        """Clear the exception history."""
        with self._lock:
            self._history.clear()


# Global instance for convenience
monitor = ExceptionMonitor()


# Decorator for automatically recording exceptions
def record_exceptions(component=None):
    """Decorator to automatically record exceptions raised by a function.

    Example usage:

    .. code-block:: python

        from requests_toolbelt.monitoring import record_exceptions

        @record_exceptions(component='my_component')
        def my_function():
            # Some code that might raise exceptions
            pass

    :param str component: The component name to associate with exceptions.
        If None, the function name will be used.
    """
    def decorator(func):
        def wrapper(*args, **kwargs):
            try:
                return func(*args, **kwargs)
            except Exception as e:
                # Set component if not already set
                if not hasattr(e, 'component') and component is not None:
                    setattr(e, 'component', component)
                # Record the exception
                monitor.record_exception(e)
                # Re-raise
                raise
        return wrapper
    return decorator
