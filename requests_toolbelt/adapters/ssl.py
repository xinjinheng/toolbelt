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

from requests.adapters import HTTPAdapter
from requests.exceptions import SSLError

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
    ""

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
        """Send a request with SSL exception handling and timeout control."""
        # 合并SSL超时和请求超时
        total_timeout = timeout
        if self.ssl_timeout is not None:
            if isinstance(timeout, tuple):
                total_timeout = (max(self.ssl_timeout, timeout[0]), timeout[1])
            elif timeout is None:
                total_timeout = self.ssl_timeout
        
        try:
            return super(SSLAdapter, self).send(request, stream=stream,
                                                timeout=total_timeout,
                                                verify=verify, cert=cert,
                                                proxies=proxies)
        except SSLError as e:
            # 处理SSL异常细分场景
            if hasattr(e, 'reason'):
                if isinstance(e.reason, ssl.CertificateError):
                    raise exc.SSLCertificateError(
                        "SSL certificate error: %s" % str(e.reason),
                        component='SSLAdapter',
                        url=request.url,
                        timeout_setting=total_timeout
                    ) from e
                elif isinstance(e.reason, ssl.CertificateError) and \
                     'hostname' in str(e.reason).lower():
                    raise exc.SSLHostMismatchError(
                        "SSL hostname mismatch: %s" % str(e.reason),
                        component='SSLAdapter',
                        url=request.url,
                        timeout_setting=total_timeout
                    ) from e
            # 重新抛出其他SSL异常
            raise

    if requests.__build__ >= 0x020400:
        # Earlier versions of requests either don't have this method or, worse,
        # don't allow passing arbitrary keyword arguments. As a result, only
        # conditionally define this method.
        def proxy_manager_for(self, *args, **kwargs):
            kwargs['ssl_version'] = self.ssl_version
            return super(SSLAdapter, self).proxy_manager_for(*args, **kwargs)
