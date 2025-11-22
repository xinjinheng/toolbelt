# -*- coding: utf-8 -*-
"""
requests_toolbelt.source_adapter
================================

This file contains an implementation of the SourceAddressAdapter originally
demonstrated on the Requests GitHub page.
"""
import socket
import time
import uuid
from requests.adapters import HTTPAdapter
from requests.exceptions import ConnectionError as RequestsConnectionError

from .._compat import poolmanager, basestring
from .. import exceptions as exc


class SourceAddressAdapter(HTTPAdapter):
    """
    A Source Address Adapter for Python Requests that enables you to choose the
    local address to bind to. This allows you to send your HTTP requests from a
    specific interface and IP address.

    Two address formats are accepted. The first is a string: this will set the
    local IP address to the address given in the string, and will also choose a
    semi-random high port for the local port number.

    The second is a two-tuple of the form (ip address, port): for example,
    ``('10.10.10.10', 8999)``. This will set the local IP address to the first
    element, and the local port to the second element. If ``0`` is used as the
    port number, a semi-random high port will be selected.

    .. warning:: Setting an explicit local port can have negative interactions
                 with connection-pooling in Requests: in particular, it risks
                 the possibility of getting "Address in use" errors. The
                 string-only argument is generally preferred to the tuple-form.

    Example usage:

    .. code-block:: python

        import requests
        from requests_toolbelt.adapters.source import SourceAddressAdapter

        s = requests.Session()
        s.mount('http://', SourceAddressAdapter('10.10.10.10'))
        s.mount('https://', SourceAddressAdapter(('10.10.10.10', 8999)))
    """
    def __init__(self, source_address, **kwargs):
        if isinstance(source_address, basestring):
            if not self._is_valid_ip(source_address):
                raise exc.InvalidSourceAddressError(
                    'Invalid IP address',
                    component='adapters.source',
                    source_address=source_address
                )
            self.source_address = (source_address, 0)
        elif isinstance(source_address, tuple):
            if len(source_address) != 2:
                raise exc.InvalidSourceAddressError(
                    'Source address tuple must contain IP and port',
                    component='adapters.source',
                    source_address=source_address
                )
            ip, port = source_address
            if not self._is_valid_ip(ip):
                raise exc.InvalidSourceAddressError(
                    'Invalid IP address',
                    component='adapters.source',
                    source_address=source_address
                )
            if not self._is_valid_port(port):
                raise exc.InvalidSourceAddressError(
                    'Invalid port number',
                    component='adapters.source',
                    source_address=source_address
                )
            self.source_address = source_address
        else:
            raise exc.InvalidSourceAddressError(
                'Source address must be IP address string or (ip, port) tuple',
                component='adapters.source',
                source_address=source_address
            )

        super(SourceAddressAdapter, self).__init__(**kwargs)

    def init_poolmanager(self, connections, maxsize, block=False):
        try:
            self.poolmanager = poolmanager.PoolManager(
                num_pools=connections,
                maxsize=maxsize,
                block=block,
                source_address=self.source_address)
        except Exception as e:
            raise exc.SourceAddressError(
                f'Failed to initialize PoolManager with source address: {str(e)}',
                component='adapters.source',
                source_address=self.source_address
            ).with_traceback(e.__traceback__)

    def send(self, request, stream=False, timeout=None, verify=True, cert=None,
             proxies=None):
        """Send a request with enhanced source address error handling."""
        request_id = str(uuid.uuid4())
        start_time = time.monotonic()

        try:
            response = super(SourceAddressAdapter, self).send(
                request, stream=stream, timeout=timeout, verify=verify, cert=cert,
                proxies=proxies
            )
            return response
        except RequestsConnectionError as e:
            # Handle specific connection errors related to source address
            error_msg = str(e)
            if 'Cannot assign requested address' in error_msg or \
               'Address not available' in error_msg:
                raise exc.SourceAddressUnavailableError(
                    'Source address is not available',
                    component='adapters.source',
                    url=request.url,
                    source_address=self.source_address,
                    error_message=error_msg,
                    request_id=request_id
                ).with_traceback(e.__traceback__)
            elif 'Address already in use' in error_msg:
                raise exc.SourceAddressInUseError(
                    'Source address is already in use',
                    component='adapters.source',
                    url=request.url,
                    source_address=self.source_address,
                    error_message=error_msg,
                    request_id=request_id
                ).with_traceback(e.__traceback__)
            else:
                raise exc.ConnectionError(
                    f'Connection error: {error_msg}',
                    component='adapters.source',
                    url=request.url,
                    source_address=self.source_address,
                    request_id=request_id
                ).with_traceback(e.__traceback__)
        except Exception as e:
            # Convert timeout exceptions
            if hasattr(e, 'timeout') or 'timeout' in str(e).lower():
                raise exc.TimeoutError(
                    'Request timed out',
                    component='adapters.source',
                    url=request.url,
                    source_address=self.source_address,
                    timeout=timeout,
                    request_id=request_id,
                    elapsed_time=time.monotonic() - start_time
                ).with_traceback(e.__traceback__)
            raise

    def proxy_manager_for(self, *args, **kwargs):
        kwargs['source_address'] = self.source_address
        try:
            return super(SourceAddressAdapter, self).proxy_manager_for(
                *args, **kwargs)
        except Exception as e:
            raise exc.SourceAddressError(
                f'Failed to create ProxyManager with source address: {str(e)}',
                component='adapters.source',
                source_address=self.source_address
            ).with_traceback(e.__traceback__)

    @staticmethod
    def _is_valid_ip(ip):
        """Check if an IP address is valid."""
        try:
            socket.inet_aton(ip)
            return True
        except socket.error:
            try:
                socket.inet_pton(socket.AF_INET6, ip)
                return True
            except socket.error:
                return False

    @staticmethod
    def _is_valid_port(port):
        """Check if a port number is valid."""
        return isinstance(port, int) and 0 <= port <= 65535
