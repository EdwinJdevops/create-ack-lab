"""Synthetic controls for watch disconnect attribution, not provider results."""
import ssl
import unittest

from dynamodb_experiment import watch_client_disconnect


class WatchTransportControls(unittest.TestCase):
    def test_established_watch_frontend_eof_is_client_disconnect(self):
        self.assertTrue(watch_client_disconnect(ssl.SSLEOFError(), True, 'frontend_write', 200))

    def test_backend_eof_remains_an_error(self):
        self.assertFalse(watch_client_disconnect(ssl.SSLEOFError(), True, 'backend_read', 200))

    def test_write_acknowledgment_eof_remains_an_error(self):
        self.assertFalse(watch_client_disconnect(ssl.SSLEOFError(), False, 'frontend_write', 200))

    def test_failed_watch_response_remains_an_error(self):
        self.assertFalse(watch_client_disconnect(ssl.SSLEOFError(), True, 'frontend_write', 500))

    def test_other_tls_failures_are_not_suppressed(self):
        self.assertFalse(watch_client_disconnect(ssl.SSLError('bad record'), True, 'frontend_write', 200))


if __name__ == '__main__':
    unittest.main()
