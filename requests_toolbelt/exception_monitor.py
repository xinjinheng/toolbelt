# -*- coding: utf-8 -*-
"""Exception monitoring and reporting for requests-toolbelt."""
import time
import random
from collections import defaultdict, deque
from threading import Lock


class ExceptionMonitor(object):
    """Exception monitoring and reporting class.

    This class provides a centralized way to monitor exceptions raised by
    requests-toolbelt components. It supports:
    - Exception callbacks
    - Exception statistics aggregation
    - Exception sampling to prevent log storms

    Example usage:
        >>> from requests_toolbelt import exception_monitor
        >>> monitor = exception_monitor.ExceptionMonitor()
        >>> 
        >>> def callback(exc):
        ...     print(f"Exception occurred: {exc.message}")
        ...     print(f"Request ID: {exc.request_id}")
        ... 
        >>> monitor.register_callback(callback)
        >>> 
        >>> # Later, in some component:
        >>> try:
        ...     # Some code that might raise an exception
        ... except Exception as e:
        ...     monitor.notify(e)
    """
    _instance = None
    _lock = Lock()

    def __new__(cls):
        """Singleton pattern implementation."""
        if not cls._instance:
            with cls._lock:
                if not cls._instance:
                    cls._instance = super(ExceptionMonitor, cls).__new__(cls)
                    cls._instance._init()
        return cls._instance

    def _init(self):
        """Initialize the monitor."""
        self._callbacks = []
        self._stats = defaultdict(lambda: defaultdict(int))
        self._stats_lock = Lock()
        self._sample_rate = 1.0  # 100% sampling by default
        self._time_window = 60  # 1 minute time window for stats
        self._stats_history = deque(maxlen=60)  # Store 60 minutes of history

    def register_callback(self, callback):
        """Register a callback to be called when an exception occurs.

        Args:
            callback: A function that takes an exception object as its only
                parameter.
        """
        if not callable(callback):
            raise TypeError("Callback must be callable")
        self._callbacks.append(callback)

    def unregister_callback(self, callback):
        """Unregister a previously registered callback.

        Args:
            callback: The callback function to unregister.
        """
        if callback in self._callbacks:
            self._callbacks.remove(callback)

    def set_sample_rate(self, rate):
        """Set the exception sampling rate.

        Args:
            rate: A float between 0.0 and 1.0 indicating the percentage of
                exceptions to sample. For example, 0.1 means 10% of exceptions
                will be sampled.
        """
        if not 0.0 <= rate <= 1.0:
            raise ValueError("Sample rate must be between 0.0 and 1.0")
        self._sample_rate = rate

    def set_time_window(self, seconds):
        """Set the time window for exception statistics.

        Args:
            seconds: The number of seconds in the time window.
        """
        if seconds <= 0:
            raise ValueError("Time window must be positive")
        self._time_window = seconds
        # Adjust history length to keep one entry per time window
        self._stats_history = deque(maxlen=int(3600 / seconds))  # 1 hour history

    def notify(self, exc):
        """Notify the monitor of an exception.

        Args:
            exc: The exception object to notify about.
        """
        # Check if we should sample this exception
        if random.random() > self._sample_rate:
            return

        # Update statistics
        self._update_stats(exc)

        # Call registered callbacks
        for callback in self._callbacks:
            try:
                callback(exc)
            except Exception:
                # Don't let callback exceptions propagate
                pass

    def _update_stats(self, exc):
        """Update exception statistics.

        Args:
            exc: The exception object to update statistics for.
        """
        with self._stats_lock:
            # Update current stats
            exc_type = type(exc).__name__
            component = getattr(exc, 'component', 'unknown')
            self._stats[exc_type][component] += 1

            # Add current stats to history if time window has passed
            current_time = time.time()
            if not self._stats_history or \
               current_time - self._stats_history[-1][0] >= self._time_window:
                self._stats_history.append((current_time, dict(self._stats)))
                # Reset current stats
                self._stats = defaultdict(lambda: defaultdict(int))

    def get_stats(self, time_window=None):
        """Get exception statistics.

        Args:
            time_window: The number of seconds to get statistics for. If None,
                all available statistics are returned.

        Returns:
            A dictionary containing exception statistics aggregated by
            exception type and component.
        """
        with self._stats_lock:
            if not time_window:
                # Return all available stats
                all_stats = defaultdict(lambda: defaultdict(int))
                for timestamp, stats in self._stats_history:
                    for exc_type, components in stats.items():
                        for component, count in components.items():
                            all_stats[exc_type][component] += count
                # Add current stats
                for exc_type, components in self._stats.items():
                    for component, count in components.items():
                        all_stats[exc_type][component] += count
                return dict(all_stats)
            else:
                # Return stats for the specified time window
                current_time = time.time()
                window_stats = defaultdict(lambda: defaultdict(int))
                for timestamp, stats in self._stats_history:
                    if current_time - timestamp < time_window:
                        for exc_type, components in stats.items():
                            for component, count in components.items():
                                window_stats[exc_type][component] += count
                # Add current stats if within time window
                if not self._stats_history or \
                   current_time - self._stats_history[-1][0] < time_window:
                    for exc_type, components in self._stats.items():
                        for component, count in components.items():
                            window_stats[exc_type][component] += count
                return dict(window_stats)

    def clear_stats(self):
        """Clear all exception statistics."""
        with self._stats_lock:
            self._stats = defaultdict(lambda: defaultdict(int))
            self._stats_history.clear()


# Create a global instance for convenience
monitor = ExceptionMonitor()

__all__ = ['ExceptionMonitor', 'monitor']
