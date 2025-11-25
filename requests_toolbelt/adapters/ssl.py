# -*- coding: utf-8 -*-
"""

requests_toolbelt.ssl_adapter
=============================

This file contains an implementation of the SSLAdapter originally demonstrated
in this blog post:
https://lukasa.co.uk/2013/01/Choosing_SSL_Version_In_Requests/

"""
import ssl
import requests

from requests.adapters import HTTPAdapter
from requests.exceptions import SSLError as RequestsSSLError

from .._compat import poolmanager
from ..exceptions import SSLCertificateError, SSLHostMismatchError, ConnectionTimeout
from ..exception_monitor import monitor


class SSLAdapter(HTTPAdapter):
    """
    A HTTPS Adapter for Python Requests that allows the choice of the SSL/TLS
    version negotiated by Requests. This can be used either to enforce the
    choice of high-security TLS versions (where supported), or to work around
    misbehaving servers that fail to correctly negotiate the default TLS
    version being offered.

    Example usage:

        >>> import requests
        >>> import ssl
        >>> from requests_toolbelt import SSLAdapter
        >>> s = requests.Session()
        >>> s.mount('https://', SSLAdapter(ssl.PROTOCOL_TLSv1))

    You can replace the chosen protocol with any that are available in the
    default Python SSL module. All subsequent requests that match the adapter
    prefix will use the chosen SSL version instead of the default.

    This adapter will also attempt to change the SSL/TLS version negotiated by
    Requests when using a proxy. However, this may not always be possible:
    prior to Requests v2.4.0 the adapter did not have access to the proxy setup
    code. In earlier versions of Requests, this adapter will not function
    properly when used with proxies.
    """

    __attrs__ = HTTPAdapter.__attrs__ + ['ssl_version', 'ssl_timeout']

    def __init__(self, ssl_version=None, ssl_timeout=None, **kwargs):
        self.ssl_version = ssl_version
        self.ssl_timeout = ssl_timeout

        super(SSLAdapter, self).__init__(**kwargs)

    def init_poolmanager(self, connections, maxsize, block=False):
        self.poolmanager = poolmanager.PoolManager(
            num_pools=connections,
            maxsize=maxsize,
            block=block,
            ssl_version=self.ssl_version)

    def send(self, request, stream=False, timeout=None, verify=True, cert=None,
             proxies=None):
        """Send a request with SSL exception handling and timeout support.

        This method overrides the parent class send method to add:
        - SSL exception handling (converting generic SSLError to specific exceptions)
        - SSL handshake timeout support
        """
        # Merge SSL timeout with overall timeout
        if self.ssl_timeout is not None:
            if timeout is None:
                timeout = self.ssl_timeout
            elif isinstance(timeout, tuple):
                # timeout is (connect_timeout, read_timeout)
                timeout = (max(timeout[0], self.ssl_timeout), timeout[1])
            else:
                # timeout is a single value
                timeout = max(timeout, self.ssl_timeout)

        try:
            return super(SSLAdapter, self).send(
                request, stream=stream, timeout=timeout, verify=verify, cert=cert,
                proxies=proxies
            )
        except RequestsSSLError as e:
            # Convert generic SSLError to specific exceptions
            if hasattr(e, 'args') and len(e.args) > 0:
                ssl_error = e.args[0]
                if isinstance(ssl_error, ssl.SSLError):
                    if ssl_error.reason == 'CERTIFICATE_VERIFY_FAILED':
                        cert_error = SSLCertificateError(
                            "SSL certificate verification failed",
                            url=request.url,
                            timeout_setting=timeout,
                            component=self.__class__.__module__
                        )
                        monitor.notify(cert_error)
                        raise cert_error from e
                    elif ssl_error.reason == 'HOSTNAME_DOES_NOT_MATCH':
                        host_error = SSLHostMismatchError(
                            "SSL hostname mismatch",
                            url=request.url,
                            timeout_setting=timeout,
                            component=self.__class__.__module__
                        )
                        monitor.notify(host_error)
                        raise host_error from e
            # Re-raise if we can't convert to a specific exception
            monitor.notify(e)
            raise

    if requests.__build__ >= 0x020400:
        # Earlier versions of requests either don't have this method or, worse,
        # don't allow passing arbitrary keyword arguments. As a result, only
        # conditionally define this method.
        def proxy_manager_for(self, *args, **kwargs):
            kwargs['ssl_version'] = self.ssl_version
            return super(SSLAdapter, self).proxy_manager_for(*args, **kwargs)
