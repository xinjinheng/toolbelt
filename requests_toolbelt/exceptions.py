# -*- coding: utf-8 -*-
"""Collection of exceptions raised by requests-toolbelt."""
import time
import uuid


class ToolbeltException(Exception):
    """Base exception class for all requests-toolbelt exceptions.

    Attributes:
        request_id (str): Unique identifier for the request
        timestamp (float): Unix timestamp when the exception occurred
        component (str): Name of the component where the exception occurred
        message (str): Human-readable error message
    """
    def __init__(self, message, component=None, request_id=None, **kwargs):
        super(ToolbeltException, self).__init__(message)
        self.request_id = request_id or str(uuid.uuid4())
        self.timestamp = time.time()
        self.component = component
        self.message = message
        self.kwargs = kwargs

    def to_dict(self):
        """Convert exception to a dictionary for logging or serialization."""
        data = {
            'request_id': self.request_id,
            'timestamp': self.timestamp,
            'component': self.component,
            'message': self.message,
            'type': self.__class__.__name__,
        }
        data.update(self.kwargs)
        return data


class NetworkException(ToolbeltException):
    """Base exception class for network-related errors."""
    pass


class ConnectionTimeout(NetworkException):
    """Raised when a connection times out."""
    pass


class DNSFailure(NetworkException):
    """Raised when DNS resolution fails."""
    pass


class SSLCertificateError(NetworkException):
    """Raised when an SSL certificate error occurs."""
    pass


class SSLHostMismatchError(NetworkException):
    """Raised when SSL hostname verification fails."""
    pass


class MaxRetriesExceeded(NetworkException):
    """Raised when maximum number of retries is exceeded."""
    pass


class ResourceException(ToolbeltException):
    """Base exception class for resource-related errors."""
    pass


class StreamClosedError(ResourceException):
    """Raised when a stream is closed unexpectedly."""
    pass


class DiskFullError(ResourceException):
    """Raised when disk space is full."""
    pass


class PermissionDeniedError(ResourceException):
    """Raised when permission is denied for a file operation."""
    pass


class ValidationException(ToolbeltException):
    """Base exception class for validation errors."""
    pass


class InvalidSourceAddress(ValidationException):
    """Raised when an invalid source address is provided."""
    pass


class QuotaExceededError(ResourceException):
    """Raised when an API quota is exceeded."""
    pass


class StreamingError(ResourceException):
    """Used in :mod:`requests_toolbelt.downloadutils.stream`."""
    pass


class VersionMismatchError(ToolbeltException):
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
