import unittest
from eco.security.ratelimit import FailureLimiter


class LimiterTests(unittest.TestCase):
    def test_blocks_after_max_failures_then_recovers(self):
        t = [0.0]
        lim = FailureLimiter(max_failures=3, window_seconds=60, clock=lambda: t[0])
        for _ in range(3):
            self.assertFalse(lim.is_blocked("k"))
            lim.record_failure("k")
        self.assertTrue(lim.is_blocked("k"))
        self.assertFalse(lim.is_blocked("other"))
        t[0] = 61
        self.assertFalse(lim.is_blocked("k"))

    def test_reset_clears(self):
        lim = FailureLimiter(max_failures=1)
        lim.record_failure("k")
        self.assertTrue(lim.is_blocked("k"))
        lim.reset("k")
        self.assertFalse(lim.is_blocked("k"))

    def test_key_table_is_bounded(self):
        lim = FailureLimiter(max_keys=3)
        for i in range(10):
            lim.record_failure(str(i))
        self.assertLessEqual(len(lim._failures), 3)


if __name__ == "__main__":
    unittest.main()
