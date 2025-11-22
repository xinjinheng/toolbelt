# -*- coding: utf-8 -*-
"""Collection of exceptions raised by requests-toolbelt."""
import datetime
import uuid


class ToolbeltException(Exception):
    """Base exception class for all requests-toolbelt exceptions.

    Attributes:
        request_id: Unique identifier for the request
        timestamp: Timestamp when the exception occurred
        component: Component where the exception occurred
        message: Exception message
    """
    def __init__(self, message, component=None, request_id=None, **kwargs):
        super(ToolbeltException, self).__init__(message)
        self.request_id = request_id or str(uuid.uuid4())
        self.timestamp = datetime.datetime.utcnow().isoformat() + 'Z'
        self.component = component
        self.message = message
        self.kwargs = kwargs

    def with_traceback(self, tb):
        """Preserve the original traceback."""
        self.__traceback__ = tb
        return self

    def to_dict(self):
        """Convert exception to dictionary for structured logging."""
        return {
            'request_id': self.request_id,
            'timestamp': self.timestamp,
            'component': self.component,
            'message': self.message,
            'type': type(self).__name__,
            **self.kwargs
        }

    def __str__(self):
        return f"[{self.request_id}] {self.message}"


class NetworkException(ToolbeltException):
    """Base exception class for network-related errors."""
    pass


class ResourceException(ToolbeltException):
    """Base exception class for resource-related errors."""
    pass


class ValidationException(ToolbeltException):
    """Base exception class for validation errors."""
    pass


# Network Exceptions
class ConnectionTimeout(NetworkException):
    """Raised when a connection timeout occurs."""
    pass


class DNSFailure(NetworkException):
    """Raised when a DNS resolution fails."""
    pass


class StreamClosedError(NetworkException):
    """Raised when a stream is closed unexpectedly."""
    pass


class SSLCertificateError(NetworkException):
    """Raised when an SSL certificate error occurs."""
    pass


class SSLHostMismatchError(NetworkException):
    """Raised when an SSL host mismatch error occurs."""
    pass


class MaxRetriesExceeded(NetworkException):
    """Raised when maximum number of retries is exceeded."""
    pass


class QuotaExceededError(NetworkException):
    """Raised when a service quota is exceeded."""
    pass


# Resource Exceptions
class DiskFullError(ResourceException):
    """Raised when disk space is full."""
    pass


class PermissionDeniedError(ResourceException):
    """Raised when permission is denied."""
    pass


class ResourceLeakError(ResourceException):
    """Raised when a resource leak is detected."""
    pass


# Validation Exceptions
class InvalidSourceAddress(ValidationException):
    """Raised when an invalid source address is provided."""
    pass


class InvalidParameter(ValidationException):
    """Raised when an invalid parameter is provided."""
    pass


class PathTraversalError(ValidationException):
    """Raised when a path traversal attack is detected."""
    pass


# Existing exceptions (maintained for backward compatibility)
class StreamingError(NetworkException):
    """Used in :mod:`requests_toolbelt.downloadutils.stream`."""
    pass


class VersionMismatchError(ValidationException):
    """Used to indicate a version mismatch in the version of requests required.

    The feature in use requires a newer version of Requests to function
    appropriately but the version installed is not sufficient.
    """
    pass


class RequestsVersionTooOld(Warning):
    """Used to indicate that the Requests version is too old.

    If the version of Requests is too old to support a feature, we will issue
    this warning to the user.
    """
    pass
