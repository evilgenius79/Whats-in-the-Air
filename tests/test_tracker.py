import unittest

from whatsintheair import tracker
from whatsintheair.tracker import Tracker


class Clock:
    def __init__(self):
        self.t = 1_000_000.0

    def __call__(self):
        return self.t


def thermo(temp, **extra):
    return {"model": "Acme-TH", "id": 7, "channel": 1, "temperature_C": temp,
            "freq": 433.92, "snr": 18.0, **extra}


class TrackerTest(unittest.TestCase):
    def setUp(self):
        self.clock = Clock()
        self.t = Tracker(clock=self.clock)

    def test_first_sighting_is_news_repeats_are_not(self):
        dev, ev = self.t.ingest(thermo(20.0))
        self.assertEqual(ev["change"], "new")
        self.assertEqual(dev["count"], 1)
        for _ in range(5):
            self.clock.t += 16
            dev, ev = self.t.ingest(thermo(20.0))
            self.assertIsNone(ev)
        self.assertEqual(dev["count"], 6)
        self.assertEqual(len(self.t.feed), 1)

    def test_reading_change_is_rate_limited(self):
        self.t.ingest(thermo(20.0))
        self.clock.t += 60
        _, ev = self.t.ingest(thermo(25.0))
        self.assertIsNone(ev, "changed, but too soon after the last line")
        self.clock.t += tracker.UPDATE_EVERY_S
        _, ev = self.t.ingest(thermo(25.0))
        self.assertEqual(ev["change"], "update")
        self.assertIn("was 68°F", ev["text"]["us"])

    def test_small_drift_is_not_news(self):
        self.t.ingest(thermo(20.0))
        self.clock.t += tracker.UPDATE_EVERY_S + 1
        _, ev = self.t.ingest(thermo(20.4))
        self.assertIsNone(ev)

    def test_back_after_silence(self):
        self.t.ingest(thermo(20.0))
        self.clock.t += tracker.BACK_AFTER_S + 1
        _, ev = self.t.ingest(thermo(20.0))
        self.assertEqual(ev["change"], "back")

    def test_button_burst_is_one_event(self):
        press = {"model": "Chrysler-CarRemote", "id": "401A7FED", "button_str": "Unlock"}
        _, ev = self.t.ingest(press)
        self.assertEqual(ev["change"], "action")
        self.clock.t += 0.3
        _, ev = self.t.ingest(press)
        self.assertIsNone(ev)
        self.clock.t += 30
        _, ev = self.t.ingest(press)
        self.assertEqual(ev["change"], "action")
        self.assertEqual(len(self.t.feed), 2)

    def test_door_sensor_only_reports_changes(self):
        closed = {"model": "Acme-Door", "id": 1, "contact_open": 0}
        opened = {"model": "Acme-Door", "id": 1, "contact_open": 1}
        _, ev = self.t.ingest(closed)
        self.assertIn("closed", ev["text"]["us"])
        self.clock.t += 600
        _, ev = self.t.ingest(closed)  # heartbeat
        self.assertIsNone(ev)
        self.clock.t += 5
        _, ev = self.t.ingest(opened)
        self.assertIn("open", ev["text"]["us"])

    def test_devices_are_kept_apart_by_id_and_channel(self):
        self.t.ingest(thermo(20.0))
        self.t.ingest({**thermo(21.0), "id": 8})
        self.t.ingest({**thermo(22.0), "channel": 2})
        self.assertEqual(len(self.t.devices), 3)

    def test_fsk_frequency_and_signal_are_recorded(self):
        dev, _ = self.t.ingest({"model": "AmbientWeather-WH31E", "id": 195, "temperature_C": 12.2,
                                "freq1": 914.984, "freq2": 914.916, "snr": 37.4})
        self.assertEqual(dev["freq_mhz"], 914.984)
        self.assertEqual(dev["snr"], 37.4)

    def test_rejects_things_that_are_not_device_messages(self):
        with self.assertRaises(ValueError):
            self.t.ingest({"time": "now"})

    def test_feed_is_bounded(self):
        t = Tracker(feed_size=5, clock=self.clock)
        for i in range(20):
            t.ingest({**thermo(20.0), "id": i})
        self.assertEqual(len(t.feed), 5)
        self.assertEqual(len(t.snapshot()["devices"]), 20)


if __name__ == "__main__":
    unittest.main()
