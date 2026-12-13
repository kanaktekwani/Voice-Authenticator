import json
import unittest
from unittest.mock import patch

import voice_server as server


class StatusTests(unittest.TestCase):
    def setUp(self):
        self.client = server.app.test_client()
        self.window = []
        window_patch = patch.object(server, "latest_probs", self.window)
        window_patch.start()
        self.addCleanup(window_patch.stop)

    def test_status_boundaries(self):
        for probs, expected in [
            ([], "uncertain"),
            ([0.8, 0.9], "uncertain"),
            ([0.8, server.THRESHOLD, 0.9], "uncertain"),
            ([0.7, 0.8, 0.9], "human"),
        ]:
            with self.subTest(probs=probs):
                self.window[:] = probs
                data = self.client.get("/api/status").get_json()
                self.assertEqual(data["status"], expected)
                self.assertEqual(data["probs"], probs)

    def test_status_and_stream_keep_the_classified_window(self):
        # Simulate the next reading arriving just before serialization.
        def tick():
            self.window[:] = [0.8, 0.9, 0.1]
            return 123.0

        for path in ("/api/status", "/stream"):
            with self.subTest(path=path):
                self.window[:] = [0.7, 0.8, 0.9]
                with patch.object(server, "time") as clock:
                    # The stream reads the connection start time first.
                    def timestamp():
                        if path == "/stream" and clock.time.call_count == 1:
                            return 100.0
                        return tick()

                    clock.time.side_effect = timestamp
                    with self.client.get(path) as response:
                        if path == "/stream":
                            event = next(iter(response.response)).decode()
                            data = json.loads(event.removeprefix("data: "))
                        else:
                            data = response.get_json()
                self.assertEqual(self.window[-1], 0.1)
                self.assertEqual(data["status"], "human")
                self.assertEqual(data["probs"], [0.7, 0.8, 0.9])
