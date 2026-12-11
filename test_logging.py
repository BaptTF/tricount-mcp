"""Vérifie que les logs du client HTTP n'écrivent pas la clé de partage."""

import io
import logging
import unittest
from unittest import mock

import server


class HttpLogTests(unittest.TestCase):
    def test_main_silences_httpx_request_logs(self):
        stream = io.StringIO()
        handler = logging.StreamHandler(stream)
        loggers = [logging.getLogger(n) for n in ("httpx", "httpcore")]
        saved = [(lg.level, lg.handlers[:], lg.propagate) for lg in loggers]
        try:
            for lg in loggers:
                lg.setLevel(logging.INFO)
                lg.handlers[:] = [handler]
                lg.propagate = False
            with mock.patch.object(server.server, "run"):
                server.main()
            for lg in loggers:
                lg.info('HTTP Request: GET https://api.tricount.bunq.com/v1/user/1/registry?public_identifier_token=tSecretKey')
            self.assertNotIn("tSecretKey", stream.getvalue())
        finally:
            for lg, (level, handlers, propagate) in zip(loggers, saved):
                lg.setLevel(level)
                lg.handlers[:] = handlers
                lg.propagate = propagate
