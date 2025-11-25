# -*- coding: utf-8 -*-
"""Collection of exceptions raised by requests-toolbelt."""
import datetime
import uuid


class ToolbeltException(Exception):
    """Base exception class for all requests-toolbelt exceptions.

    Attributes:
        request_id: Unique identifier for the request that caused the exception
        timestamp: Datetime when the exception occurred
        component: Name of the component that raised the exception
        message: Human-readable error message
    """
    def __init__(self, message, component=None):
        super(ToolbeltException, self).__init__(message)
        self.request_id = str(uuid.uuid4())
        self.timestamp = datetime.datetime.utcnow().isoformat() + 'Z'
        self.component = component or self.__class__.__module__
        self.message = message

    def to_dict(self):
        """Convert exception to a dictionary for serialization."""
        return {
            'request_id': self.request_id,
            'timestamp': self.timestamp,
            'component': self.component,
            'type': self.__class__.__name__,
            'message': self.message,
        }


class NetworkException(ToolbeltException):
    """Base exception class for network-related errors."""
    def __init__(self, message, url=None, retry_count=0, timeout_setting=None,
                 component=None):
        super(NetworkException, self).__init__(message, component)
        self.url = url
        self.retry_count = retry_count
        self.timeout_setting = timeout_setting

    def to_dict(self):
        """Convert exception to a dictionary for serialization."""
        data = super(NetworkException, self).to_dict()
        data.update({
            'url': self.url,
            'retry_count': self.retry_count,
            'timeout_setting': self.timeout_setting,
        })
        return data


class ConnectionTimeout(NetworkException):
    """Raised when a connection timeout occurs."""
    pass


class DNSFailure(NetworkException):
    """Raised when a DNS resolution failure occurs."""
    pass


class ConnectionError(NetworkException):
    """Raised when a general connection error occurs."""
    pass


class SSLCertificateError(NetworkException):
    """Raised when an SSL certificate error occurs."""
    pass


class SSLHostMismatchError(NetworkException):
    """Raised when an SSL host mismatch error occurs."""
    pass


class ConnectionTimeout(NetworkException):
    """Raised when a connection timeout occurs."""
    pass


class MaxRetriesExceeded(NetworkException):
    """Raised when the maximum number of retries is exceeded."""
    pass


class ResourceException(ToolbeltException):
    """Base exception class for resource-related errors."""
    pass


class StreamClosedError(ResourceException):
    """Raised when an attempt is made to read from a closed stream."""
    pass


class DiskFullError(ResourceException):
    """Raised when there is insufficient disk space."""
    pass


class PermissionDeniedError(ResourceException):
    """Raised when permission is denied for a file operation."""
    pass


class QuotaExceededError(ResourceException):
    """Raised when a service quota is exceeded."""
    def __init__(self, message, reset_time=None, component=None):
        super(QuotaExceededError, self).__init__(message, component)
        self.reset_time = reset_time

    def to_dict(self):
        """Convert exception to a dictionary for serialization."""
        data = super(QuotaExceededError, self).to_dict()
        data.update({
            'reset_time': self.reset_time,
        })
        return data


class ValidationException(ToolbeltException):
    """Base exception class for validation-related errors."""
    pass


class InvalidSourceAddress(ValidationException):
    """Raised when an invalid source address is provided."""
    pass


class InvalidParameter(ValidationException):
    """Raised when an invalid parameter is provided."""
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
