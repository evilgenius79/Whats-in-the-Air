import os
import sys
import time
import unittest
from pathlib import Path
from unittest import mock

from whatsintheair import bands, receiver

FAKE = str(Path(__file__).with_name("fake_rtl433.py"))
PLAN = [
    bands.Band("433", 433.92, "250k", 1, "433 MHz", "sensors"),
    bands.Band("315", 315.0, "250k", 1, "315 MHz", "tire sensors"),
]


def fake_command(binary, band, device=None, log_output=True):
    real = receiver_command(binary, band, device, log_output)
    return [sys.executable, FAKE, *real[1:]]


receiver_command = receiver.command


class CommandTest(unittest.TestCase):
    def test_log_output_only_when_supported(self):
        new = receiver.command("rtl_433", bands.US[0], log_output=True)
        old = receiver.command("rtl_433", bands.US[0], log_output=False)
        self.assertEqual(new[:5], ["rtl_433", "-F", "json", "-F", "log"])
        self.assertNotIn("log", old)
        self.assertEqual(old[-4:], ["-f", "433.92M", "-s", "250k"])

    def test_device_option(self):
        cmd = receiver.command("rtl_433", bands.US[0], device="1")
        self.assertEqual(cmd[cmd.index("-d") + 1], "1")


class ReceiverTest(unittest.TestCase):
    def run_receiver(self, mode, seconds, plan=PLAN):
        messages, statuses = [], []
        patches = [
            mock.patch.object(receiver, "find_rtl433", return_value=FAKE),
            mock.patch.object(receiver, "supports_log_output", return_value=True),
            mock.patch.object(receiver, "command", fake_command),
            mock.patch.object(receiver, "SETTLE_S", 0.2),
            mock.patch.object(receiver, "RETRY_S", 0.3),
            mock.patch.dict(os.environ, {"FAKE_MODE": mode}),
        ]
        for p in patches:
            p.start()
        try:
            rx = receiver.Receiver(plan, messages.append, statuses.append)
            rx.start()
            time.sleep(seconds)
            rx.stop()
            rx.join(timeout=10)
            self.assertFalse(rx.is_alive(), "receiver thread did not stop")
        finally:
            for p in patches:
                p.stop()
        return messages, statuses

    def test_takes_turns_between_bands(self):
        messages, statuses = self.run_receiver("ok", 4.5)
        listened = [s["band"] for s in statuses if s["state"] == "listening"]
        self.assertGreaterEqual(len(listened), 2)
        self.assertEqual(listened[:2], ["433", "315"])
        self.assertEqual({m["freq"] for m in messages}, {433.92, 315.0})

    def test_single_band_never_hops(self):
        messages, statuses = self.run_receiver("ok", 2.5, plan=PLAN[:1])
        listened = [s["band"] for s in statuses if s["state"] == "listening"]
        self.assertEqual(listened, ["433"])
        self.assertGreater(len(messages), 10)

    def test_no_dongle_is_explained(self):
        _, statuses = self.run_receiver("nodongle", 1.0)
        self.assertTrue(statuses)
        self.assertTrue(all(s["state"] == "no_dongle" for s in statuses), statuses)
        self.assertIn("Plug in", statuses[0]["message"])

    def test_no_dongle_message_on_stdout(self):
        # rtl_433 25.12 writes "-F log" lines to stdout, not stderr.
        _, statuses = self.run_receiver("logstdout", 1.0)
        self.assertTrue(statuses)
        self.assertEqual(statuses[0]["state"], "no_dongle")

    def test_missing_decoder_is_explained(self):
        statuses = []
        with mock.patch.object(receiver, "find_rtl433", return_value=None), \
                mock.patch.object(receiver, "RETRY_S", 0.2):
            rx = receiver.Receiver(PLAN, lambda m: None, statuses.append)
            rx.start()
            time.sleep(0.5)
            rx.stop()
            rx.join(timeout=5)
        self.assertEqual(statuses[0]["state"], "no_decoder")


class HandleLineTest(unittest.TestCase):
    def setUp(self):
        self.messages = []
        self.rx = receiver.Receiver(PLAN, self.messages.append, lambda s: None)

    def test_json_decode_is_passed_on(self):
        self.rx.handle_line('{"model": "Acurite-Tower", "id": 1}\n')
        self.assertEqual(self.messages, [{"model": "Acurite-Tower", "id": 1}])

    def test_noise_is_ignored(self):
        for line in ("", "rtl_433 version 25.12", "{not json", '{"no_model": 1}', "[1, 2]"):
            self.rx.handle_line(line)
        self.assertEqual(self.messages, [])


class DemoTest(unittest.TestCase):
    def test_demo_replays_real_decodes(self):
        messages, statuses = [], []
        rx = receiver.DemoReceiver(bands.US, messages.append, statuses.append,
                                   pace=(0.0, 0.01), seed=1)
        rx.start()
        time.sleep(0.6)
        rx.stop()
        rx.join(timeout=5)
        self.assertGreater(len(messages), 10)
        self.assertTrue(all("model" in m for m in messages))
        self.assertEqual(statuses[0]["state"], "demo")


if __name__ == "__main__":
    unittest.main()
