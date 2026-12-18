import unittest
from video_preflight import inspect_probe


class PreflightTests(unittest.TestCase):
    def sample(self, width, height, **video_fields):
        return {"format": {"duration": "12.5"}, "streams": [
            {"codec_type": "video", "width": width, "height": height, **video_fields},
            {"codec_type": "audio", "codec_name": "aac"}]}

    def test_landscape(self):
        r = inspect_probe(self.sample(3840, 2160), "landscape")
        self.assertEqual(r["technical_gate"], "PASS")
        self.assertFalse(r["publish_ready"])

    def test_portrait(self):
        self.assertEqual(inspect_probe(self.sample(2160, 3840), "portrait")["technical_gate"], "PASS")

    def test_1080p(self):
        r = inspect_probe(self.sample(1920, 1080), "landscape")
        self.assertEqual(r["reasons"][0]["code"], "wrong_raster")

    def test_rotation_not_fake_4k(self):
        r = inspect_probe(self.sample(3840, 2160, tags={"rotate": "90"}), "landscape")
        self.assertEqual(r["reasons"][0]["code"], "rotation_metadata")

    def test_cover_art_is_not_video(self):
        r = inspect_probe(self.sample(3840, 2160, disposition={"attached_pic": 1}), "landscape")
        self.assertEqual(r["reasons"][0]["code"], "video_stream_count")

    def test_missing_audio(self):
        p = self.sample(2160, 3840)
        p["streams"].pop()
        self.assertEqual(inspect_probe(p, "portrait")["reasons"][0]["code"], "missing_audio_stream")

    def test_invalid_duration(self):
        p = self.sample(2160, 3840)
        p["format"]["duration"] = "inf"
        self.assertEqual(inspect_probe(p, "portrait")["reasons"][0]["code"], "duration_unreadable")

    def test_wrong_orientation(self):
        self.assertEqual(inspect_probe(self.sample(2160, 3840), "landscape")["technical_gate"], "FAIL")
