import unittest
from unittest.mock import patch
import ssl
import bridge
from bridge import valid_private_ipv4, prompt_value, SetupSkipped

class StartupTests(unittest.TestCase):
    def test_private_only(self):
        for value in ("192.168.1.50","10.0.0.2","172.16.0.5"):
            self.assertTrue(valid_private_ipv4(value))
        for value in ("","garbage","8.8.8.8","127.0.0.1","::1","169.254.1.2"):
            self.assertFalse(valid_private_ipv4(value))

    def test_retry(self):
        responses=iter(["","bad input","192.168.1.50"])
        self.assertEqual(prompt_value("IP: ",valid_private_ipv4,"Invalid IP.",lambda _:next(responses)),"192.168.1.50")

    def test_skip(self):
        with self.assertRaises(SetupSkipped):
            prompt_value("IP: ",valid_private_ipv4,"Invalid IP.",lambda _:"SKIP")

    def test_eof(self):
        def closed(_):
            raise EOFError
        with self.assertRaises(SetupSkipped):
            prompt_value("IP: ",valid_private_ipv4,"Invalid IP.",closed)


class TLSProbeTests(unittest.TestCase):
    def test_retry_tls12(self):
        with patch("bridge.probe_certificate",side_effect=[bridge.PrinterConnectionError("TLS handshake failed: SSLError"),b"certificate"]) as probe:
            self.assertEqual(bridge.discover_certificate("192.168.1.50"),(b"certificate",True))
            self.assertEqual(probe.call_count,2)
            probe.assert_called_with("192.168.1.50",tls12=True)

    def test_tcp_failure_does_not_retry_tls(self):
        with patch("bridge.probe_certificate",side_effect=bridge.PrinterConnectionError("TCP connect failed: TimeoutError")) as probe:
            with self.assertRaises(bridge.PrinterConnectionError):
                bridge.discover_certificate("192.168.1.50")
            self.assertEqual(probe.call_count,1)

    def test_safe_error(self):
        self.assertEqual(bridge.safe_net_error(OSError(10060,"secret text")),"OSError errno=10060")
