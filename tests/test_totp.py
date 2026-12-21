import unittest

from app.totp import totp

SECRET = "GEZDGNBVGY3TQOJQGEZDGNBVGY3TQOJQ"


class TotpTest(unittest.TestCase):
    def test_rfc6238_sha1_vectors(self):
        vectors = {
            59: "287082",
            1111111109: "081804",
            1111111111: "050471",
            1234567890: "005924",
            2000000000: "279037",
        }
        for at_time, expected in vectors.items():
            with self.subTest(at_time=at_time):
                self.assertEqual(totp(SECRET, at_time=at_time), expected)

    def test_lowercase_and_spaces_accepted(self):
        self.assertEqual(
            totp("gezdgnbv gy3tqojqgezdgnbvgy3tqojq", at_time=59),
            totp(SECRET, at_time=59),
        )

    def test_code_is_six_digits(self):
        self.assertEqual(len(totp(SECRET, at_time=59)), 6)


if __name__ == "__main__":
    unittest.main()
