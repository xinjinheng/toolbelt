"""Module containing the SessionThread class."""
import threading
import uuid
import time
from typing import Dict, Optional

import requests.exceptions as exc

from .._compat import queue
from .. import exceptions as toolbelt_exc
from .. import exception_monitor
from .pool import RetryContext


class SessionThread(object):
    def __init__(self, initialized_session, job_queue, response_queue,
                 exception_queue, retry_strategy=None):
        self._session = initialized_session
        self._jobs = job_queue
        self._create_worker()
        self._responses = response_queue
        self._exceptions = exception_queue
        self._retry_strategy = retry_strategy or {}

    def _create_worker(self):
        self._worker = threading.Thread(
            target=self._make_request,
            name=uuid.uuid4(),
        )
        self._worker.daemon = True
        self._worker.start()

    def _validate_request_kwargs(self, kwargs: Dict) -> Dict:
        """Validate and sanitize request kwargs to prevent None values.

        :param kwargs: Request kwargs
        :type kwargs: Dict
        :returns: Sanitized request kwargs
        :rtype: Dict
        """
        # Ensure required keys exist and are not None
        kwargs.setdefault('method', 'GET')
        if kwargs.get('url') is None:
            raise toolbelt_exc.InvalidParameter(
                'URL is required',
                component='threaded',
                parameter='url'
            )

        # Sanitize optional parameters
        kwargs.setdefault('params', {})
        kwargs.setdefault('data', {})
        kwargs.setdefault('json', None)
        kwargs.setdefault('headers', {})
        kwargs.setdefault('cookies', {})
        kwargs.setdefault('files', {})
        kwargs.setdefault('auth', None)
        kwargs.setdefault('timeout', None)
        kwargs.setdefault('allow_redirects', True)
        kwargs.setdefault('proxies', {})
        kwargs.setdefault('hooks', {})
        kwargs.setdefault('stream', False)
        kwargs.setdefault('verify', True)
        kwargs.setdefault('cert', None)
        kwargs.setdefault('json', None)

        return kwargs

    def _handle_request(self, kwargs):
        try:
            # Validate and sanitize request kwargs
            sanitized_kwargs = self._validate_request_kwargs(kwargs)
            request_id = str(uuid.uuid4())
            sanitized_kwargs.setdefault('headers', {})
            sanitized_kwargs['headers'].setdefault('X-Request-ID', request_id)

            # Create retry context
            with RetryContext(**self._retry_strategy) as retry_ctx:
                while True:
                    try:
                        start_time = time.time()
                        response = self._session.request(**sanitized_kwargs)
                        duration = time.time() - start_time

                        retry_ctx.record_attempt(
                            response=response,
                            duration=duration
                        )

                        if not retry_ctx.should_retry(response=response):
                            self._responses.put((kwargs, response))
                            break

                    except Exception as e:
                        duration = time.time() - start_time
                        retry_ctx.record_attempt(
                            exception=e,
                            duration=duration
                        )

                        if not retry_ctx.should_retry(exception=e):
                            # Convert to toolbelt exception if needed
                            if not isinstance(e, toolbelt_exc.ToolbeltException):
                                if isinstance(e, exc.Timeout):
                                    e = toolbelt_exc.ConnectionTimeout(
                                        str(e),
                                        component='threaded',
                                        url=sanitized_kwargs.get('url'),
                                        timeout_setting=sanitized_kwargs.get('timeout'),
                                        request_id=request_id
                                    ).with_traceback(e.__traceback__)
                                elif isinstance(e, exc.ConnectionError):
                                    e = toolbelt_exc.NetworkException(
                                        str(e),
                                        component='threaded',
                                        url=sanitized_kwargs.get('url'),
                                        request_id=request_id
                                    ).with_traceback(e.__traceback__)
                                else:
                                    e = toolbelt_exc.ToolbeltException(
                                        str(e),
                                        component='threaded',
                                        url=sanitized_kwargs.get('url'),
                                        request_id=request_id
                                    ).with_traceback(e.__traceback__)

                            self._exceptions.put((kwargs, e))
                            # Record the exception
                            exception_monitor.record_exception(e)
                            break

                    # Wait before next retry
                    retry_ctx.wait()

        except Exception as e:
            # Catch any unhandled exceptions to ensure task_done() is called
            if not isinstance(e, toolbelt_exc.ToolbeltException):
                e = toolbelt_exc.ToolbeltException(
                    str(e),
                    component='threaded'
                ).with_traceback(e.__traceback__)
            self._exceptions.put((kwargs, e))
            # Record the exception
            exception_monitor.record_exception(e)
        finally:
            self._jobs.task_done()

    def _make_request(self):
        while True:
            try:
                kwargs = self._jobs.get_nowait()
            except queue.Empty:
                break
            except Exception as e:
                # Catch any exceptions when getting from queue
                self._exceptions.put(({}, e))
                break

            self._handle_request(kwargs)

    def is_alive(self):
        """Proxy to the thread's ``is_alive`` method."""
        return self._worker.is_alive()

    def join(self):
        """Join this thread to the master thread."""
        self._worker.join()
