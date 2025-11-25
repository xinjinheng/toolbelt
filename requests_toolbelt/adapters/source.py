# -*- coding: utf-8 -*-
"""
requests_toolbelt.source_adapter
================================

This file contains an implementation of the SourceAddressAdapter originally
demonstrated on the Requests GitHub page.
"""
from requests.adapters import HTTPAdapter
import socket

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
        # 验证源地址格式
        if isinstance(source_address, basestring):
            self.source_address = (source_address, 0)
        elif isinstance(source_address, tuple):
            if len(source_address) != 2:
                raise exc.InvalidSourceAddress(
                    "source_address tuple must have exactly two elements: (ip, port)",
                    component='SourceAddressAdapter'
                )
            ip, port = source_address
            if not isinstance(ip, basestring):
                raise exc.InvalidSourceAddress(
                    "source_address IP must be a string",
                    component='SourceAddressAdapter'
                )
            if not isinstance(port, int) or port < 0 or port > 65535:
                raise exc.InvalidSourceAddress(
                    "source_address port must be an integer between 0 and 65535",
                    component='SourceAddressAdapter'
                )
            self.source_address = source_address
        else:
            raise exc.InvalidSourceAddress(
                "source_address must be IP address string or (ip, port) tuple",
                component='SourceAddressAdapter'
            )
        
        # 验证IP地址有效性
        try:
            socket.inet_aton(self.source_address[0])
        except socket.error:
            try:
                socket.inet_pton(socket.AF_INET6, self.source_address[0])
            except socket.error:
                raise exc.InvalidSourceAddress(
                    "source_address IP is not a valid IPv4 or IPv6 address",
                    component='SourceAddressAdapter'
                )

        super(SourceAddressAdapter, self).__init__(**kwargs)

    def init_poolmanager(self, connections, maxsize, block=False):
        try:
            self.poolmanager = poolmanager.PoolManager(
                num_pools=connections,
                maxsize=maxsize,
                block=block,
                source_address=self.source_address)
        except socket.error as e:
            if 'Address already in use' in str(e):
                raise exc.ResourceException(
                    "Source address already in use: %s. Try using a different port or address." % str(self.source_address),
                    component='SourceAddressAdapter'
                ) from e
            elif 'Permission denied' in str(e):
                raise exc.PermissionDeniedError(
                    "Permission denied to bind to source address: %s. Try using a port above 1024." % str(self.source_address),
                    component='SourceAddressAdapter'
                ) from e
            else:
                raise exc.ResourceException(
                    "Failed to bind to source address: %s. Error: %s" % (str(self.source_address), str(e)),
                    component='SourceAddressAdapter'
                ) from e

    def proxy_manager_for(self, *args, **kwargs):
        kwargs['source_address'] = self.source_address
        return super(SourceAddressAdapter, self).proxy_manager_for(
            *args, **kwargs)
