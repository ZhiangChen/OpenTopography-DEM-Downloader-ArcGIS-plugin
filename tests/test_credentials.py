import os
import unittest
from unittest.mock import patch
import uuid

from otdem import credentials


class CredentialValidationTests(unittest.TestCase):
    def test_reject_invalid_keys_before_windows_api(self):
        for key in ["", "abcd", "abc def", "a" * 2000]:
            with self.subTest(key_length=len(key)), self.assertRaises(credentials.CredentialError):
                credentials.save_key(key)


@unittest.skipUnless(os.name == "nt" and os.environ.get("OTDEM_TEST_CREDENTIALS") == "1",
                     "Set OTDEM_TEST_CREDENTIALS=1 to test a disposable Windows credential.")
class WindowsCredentialTests(unittest.TestCase):
    def test_roundtrip_isolated_target(self):
        with patch.object(credentials, "TARGET", "OpenTopographyDEMDownloader/test/" + uuid.uuid4().hex):
            try:
                with self.assertRaises(credentials.CredentialError):
                    credentials.read_key()
                credentials.save_key("test-key-alpha")
                self.assertEqual(credentials.read_key(), "test-key-alpha")
                credentials.save_key("test-key-beta")
                self.assertEqual(credentials.read_key(), "test-key-beta")
                credentials.remove_key()
                credentials.remove_key()
                with self.assertRaises(credentials.CredentialError):
                    credentials.read_key()
            finally:
                credentials.remove_key()


if __name__ == "__main__":
    unittest.main()
