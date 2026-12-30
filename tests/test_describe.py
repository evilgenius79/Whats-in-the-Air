"""The wording is tested on real rtl_433 output, not hand-written messages.

tests/samples/decodes.jsonl holds decodes of recordings from the public
rtl_433_tests collection (see tools/make_samples.py).
"""

import json
import unittest
from pathlib import Path

from whatsintheair import describe

SAMPLES = Path(__file__).with_name("samples") / "decodes.jsonl"


def samples():
    with SAMPLES.open(encoding="utf-8") as f:
        return [json.loads(line) for line in f if line.strip()]


def first(model):
    for row in samples():
        if row["msg"]["model"] == model:
            return row["msg"]
    raise KeyError(model)


class ClassifyTest(unittest.TestCase):
    EXPECTED = {
        "Acurite-5n1": "weather",
        "Acurite-Atlas": "weather",
        "Bresser-5in1": "weather",
        "Acurite-Tower": "thermometer",
        "Ambientweather-F007TH": "thermometer",
        "AmbientWeather-WH31E": "thermometer",
        "Toyota": "tire",
        "Ford": "tire",
        "Schrader": "tire",
        "Chrysler-CarRemote": "remote",
        "Neptune-R900": "meter",
    }

    def test_every_sample_is_classified(self):
        for row in samples():
            msg = row["msg"]
            self.assertEqual(describe.classify(msg), self.EXPECTED[msg["model"]], row["source"])

    def test_thermometer_is_not_a_meter(self):
        # "Meter" inside "Thermometer" must not trip the utility-meter rule.
        self.assertEqual(describe.classify({"model": "Acme-Thermometer", "temperature_C": 20}),
                         "thermometer")
        self.assertEqual(describe.classify({"model": "ESIC-PowerMeter"}), "meter")

    def test_unknown_gadget(self):
        self.assertEqual(describe.classify({"model": "Mystery-Box", "id": 3}), "other")

    def test_contact_sensor(self):
        self.assertEqual(describe.classify({"model": "Acme-Sensor", "contact_open": 1}), "contact")


class WordsTest(unittest.TestCase):
    def test_thermometer_us_and_metric(self):
        msg = first("Acurite-Tower")
        self.assertEqual(msg["temperature_C"], 26.7)
        self.assertEqual(describe.headline(msg, "thermometer", "new", "us"),
                         "Found a thermometer: 80°F, 74% humidity.")
        self.assertEqual(describe.headline(msg, "thermometer", "new", "metric"),
                         "Found a thermometer: 26.7°C, 74% humidity.")

    def test_fahrenheit_input_is_converted(self):
        r = describe.readings({"model": "X", "temperature_F": 212.0})
        self.assertAlmostEqual(r.temp_c, 100.0)

    def test_tire_pressure_units(self):
        r = describe.readings({"model": "Toyota", "type": "TPMS", "pressure_PSI": 34.0})
        self.assertAlmostEqual(r.tire_kpa, 234.42, places=1)
        self.assertEqual(describe.reading_text(r, "us"), "34 psi")
        self.assertEqual(describe.reading_text(r, "metric"), "234 kPa")
        r = describe.readings({"model": "Toyota", "type": "TPMS", "pressure_kPa": 234.422})
        self.assertEqual(describe.reading_text(r, "us"), "34 psi")

    def test_tire_label_says_type_not_car(self):
        msg = first("Toyota")
        self.assertTrue(describe.label(msg, "tire").startswith("Toyota type, ID "))

    def test_weather_station_wind_and_rain(self):
        msg = first("Acurite-5n1")
        text = describe.headline(msg, "weather", "new", "us")
        self.assertIn("Found a weather station: wind 3 mph from the north-northwest", text)

    def test_remote_button(self):
        msg = first("Chrysler-CarRemote")
        text = describe.headline(msg, "remote", "action", "us")
        self.assertEqual(text, f"Someone pressed {msg['button_str']} on a car remote.")

    def test_water_meter(self):
        msg = first("Neptune-R900")
        self.assertEqual(describe.headline(msg, "meter", "new", "us"),
                         "Found a water meter: reading 404,986.")

    def test_low_battery_mentioned_once(self):
        msg = {"model": "Acme-TH", "temperature_C": 20.0, "battery_ok": 0}
        self.assertIn("Its battery is low.", describe.headline(msg, "thermometer", "new"))
        self.assertNotIn("battery", describe.headline(msg, "thermometer", "update"))

    def test_update_mentions_previous_temperature(self):
        before = describe.readings({"model": "Acme-TH", "temperature_C": 20.0})
        text = describe.headline({"model": "Acme-TH", "temperature_C": 25.0},
                                 "thermometer", "update", "metric", before)
        self.assertEqual(text, "A thermometer now reads 25.0°C (was 20.0°C).")

    def test_compass(self):
        self.assertEqual(describe.compass(0), "north")
        self.assertEqual(describe.compass(337.5), "north-northwest")
        self.assertEqual(describe.compass(359.9), "north")
        self.assertEqual(describe.compass(180), "south")

    def test_every_sample_produces_a_sentence(self):
        for row in samples():
            msg = row["msg"]
            kind = describe.classify(msg)
            for units in ("us", "metric"):
                text = describe.headline(msg, kind, "new", units)
                self.assertTrue(text.endswith("."), text)
                self.assertNotIn("None", text)
                self.assertNotIn(": .", text)


if __name__ == "__main__":
    unittest.main()
