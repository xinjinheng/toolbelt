# -*- coding: utf-8 -*-
"""

requests_toolbelt.ssl_adapter
=============================

This file contains an implementation of the SSLAdapter originally demonstrated
in this blog post:
https://lukasa.co.uk/2013/01/Choosing_SSL_Version_In_Requests/

"""
import requests
import ssl
import time
import uuid
from typing import Optional

from requests.adapters import HTTPAdapter
from requests.exceptions import SSLError as RequestsSSLError

from .._compat import poolmanager
from .. import exceptions as exc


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

    def __init__(self, ssl_version=None, ssl_timeout=5.0, **kwargs):
        if ssl_version is not None and not isinstance(ssl_version, int):
            raise exc.InvalidSSLProtocolError(
                f'Invalid SSL protocol version: {ssl_version}',
                component='adapters.ssl'
            )
        self.ssl_version = ssl_version
        self.ssl_timeout = ssl_timeout

        super(SSLAdapter, self).__init__(**kwargs)

    def init_poolmanager(self, connections, maxsize, block=False):
        try:
            self.poolmanager = poolmanager.PoolManager(
                num_pools=connections,
                maxsize=maxsize,
                block=block,
                ssl_version=self.ssl_version)
        except Exception as e:
            raise exc.SSLConfigurationError(
                f'Failed to initialize PoolManager: {str(e)}',
                component='adapters.ssl'
            ).with_traceback(e.__traceback__)

    def send(self, request, stream=False, timeout=None, verify=True, cert=None,
             proxies=None):
        """Send a request with enhanced SSL error handling."""
        request_id = str(uuid.uuid4())
        start_time = time.monotonic()

        try:
            # Set SSL handshake timeout if not provided
            if timeout is None:
                timeout = (self.ssl_timeout, self.ssl_timeout)
            elif isinstance(timeout, (int, float)):
                timeout = (timeout, timeout)

            response = super(SSLAdapter, self).send(
                request, stream=stream, timeout=timeout, verify=verify, cert=cert,
                proxies=proxies
            )
            return response
        except RequestsSSLError as e:
            # Handle specific SSL errors
            ssl_error = e.args[0]
            if hasattr(ssl_error, 'reason'):
                ssl_error = ssl_error.reason

            if isinstance(ssl_error, ssl.SSLCertVerificationError):
                if ssl_error.verify_code == ssl.V_ERR_CERT_DATE_INVALID:
                    raise exc.SSLCertificateExpiredError(
                        'SSL certificate has expired',
                        component='adapters.ssl',
                        url=request.url,
                        ssl_error=str(ssl_error),
                        request_id=request_id
                    ).with_traceback(e.__traceback__)
                elif ssl_error.verify_code == ssl.V_ERR_CERT_COMMON_NAME_INVALID:
                    raise exc.SSLHostMismatchError(
                        'SSL certificate hostname mismatch',
                        component='adapters.ssl',
                        url=request.url,
                        ssl_error=str(ssl_error),
                        request_id=request_id
                    ).with_traceback(e.__traceback__)
                else:
                    raise exc.SSLCertificateError(
                        f'SSL certificate verification failed: {str(ssl_error)}',
                        component='adapters.ssl',
                        url=request.url,
                        ssl_error=str(ssl_error),
                        request_id=request_id
                    ).with_traceback(e.__traceback__)
            elif isinstance(ssl_error, ssl.SSLEOFError):
                raise exc.SSLConnectionClosedError(
                    'SSL connection closed unexpectedly',
                    component='adapters.ssl',
                    url=request.url,
                    ssl_error=str(ssl_error),
                    request_id=request_id
                ).with_traceback(e.__traceback__)
            elif isinstance(ssl_error, ssl.SSLZeroReturnError):
                raise exc.SSLConnectionClosedError(
                    'SSL connection closed by peer',
                    component='adapters.ssl',
                    url=request.url,
                    ssl_error=str(ssl_error),
                    request_id=request_id
                ).with_traceback(e.__traceback__)
            elif isinstance(ssl_error, ssl.SSLHandshakeError):
                raise exc.SSLHandshakeError(
                    'SSL handshake failed',
                    component='adapters.ssl',
                    url=request.url,
                    ssl_error=str(ssl_error),
                    request_id=request_id
                ).with_traceback(e.__traceback__)
            else:
                raise exc.SSLError(
                    f'SSL error occurred: {str(e)}',
                    component='adapters.ssl',
                    url=request.url,
                    ssl_error=str(e),
                    request_id=request_id
                ).with_traceback(e.__traceback__)
        except Exception as e:
            # Convert timeout exceptions to SSLTimeoutError
            if hasattr(e, 'timeout') or 'timeout' in str(e).lower():
                raise exc.SSLTimeoutError(
                    'SSL operation timed out',
                    component='adapters.ssl',
                    url=request.url,
                    timeout=timeout,
                    request_id=request_id,
                    elapsed_time=time.monotonic() - start_time
                ).with_traceback(e.__traceback__)
            raise

    if requests.__build__ >= 0x020400:
        # Earlier versions of requests either don't have this method or, worse,
        # don't allow passing arbitrary keyword arguments. As a result, only
        # conditionally define this method.
        def proxy_manager_for(self, *args, **kwargs):
            kwargs['ssl_version'] = self.ssl_version
            try:
                return super(SSLAdapter, self).proxy_manager_for(*args, **kwargs)
            except Exception as e:
                raise exc.SSLConfigurationError(
                    f'Failed to create ProxyManager: {str(e)}',
                    component='adapters.ssl'
                ).with_traceback(e.__traceback__)
