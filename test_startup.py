import unittest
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
