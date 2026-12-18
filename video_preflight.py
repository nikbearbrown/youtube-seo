"""Local, read-only 4K/audio gate. PASS never means ready to publish."""
import argparse
import json
import math
import subprocess
from pathlib import Path

TARGETS = {"landscape": (3840, 2160), "portrait": (2160, 3840)}


def inspect_probe(probe, orientation):
    target = TARGETS[orientation]
    reasons = []
    streams = probe.get("streams", [])
    videos = [s for s in streams if s.get("codec_type") == "video"
              and not s.get("disposition", {}).get("attached_pic")]
    audio = any(s.get("codec_type") == "audio" and s.get("codec_name")
                and s.get("codec_name") != "unknown" for s in streams)
    observed = None
    if len(videos) != 1:
        reasons.append({"code": "video_stream_count", "found": len(videos)})
    else:
        s = videos[0]
        observed = [s.get("width"), s.get("height")]
        if tuple(observed) != target:
            reasons.append({"code": "wrong_raster", "expected": list(target), "found": observed})
        rotations = [s.get("tags", {}).get("rotate", 0)]
        rotations += [x["rotation"] for x in s.get("side_data_list", []) if "rotation" in x]
        try:
            if any(not math.isfinite(float(x)) or float(x) % 360 for x in rotations):
                reasons.append({"code": "rotation_metadata"})
        except (ValueError, TypeError):
            reasons.append({"code": "unknown_rotation"})
        if s.get("sample_aspect_ratio") not in (None, "N/A", "1:1"):
            reasons.append({"code": "non_square_pixels"})
    if not audio:
        reasons.append({"code": "missing_audio_stream"})
    try:
        duration = float(probe.get("format", {}).get("duration", "nan"))
        if not math.isfinite(duration) or duration <= 0:
            raise ValueError
    except (ValueError, TypeError):
        duration = None
        reasons.append({"code": "duration_unreadable"})
    return {"technical_gate": "FAIL" if reasons else "PASS",
            "orientation": orientation, "observed_raster": observed,
            "duration_seconds": duration, "reasons": reasons,
            "unverified": ["audible_mix", "detail_and_visual_qc", "transcript_review",
                           "rights_and_disclosures", "youtube_4k_processing"],
            "publish_ready": False}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("video", type=Path)
    parser.add_argument("--orientation", choices=TARGETS, required=True)
    args = parser.parse_args()
    try:
        video = args.video.resolve(strict=True)
        if not video.is_file():
            raise OSError("not a regular file")
        p = subprocess.run(
            ["ffprobe", "-v", "error", "-show_streams", "-show_format", "-of", "json", str(video)],
            capture_output=True, text=True, check=True, timeout=45)
        result = inspect_probe(json.loads(p.stdout), args.orientation)
    except (OSError, subprocess.SubprocessError, ValueError):
        result = {"technical_gate": "HOLD", "publish_ready": False,
                  "reasons": [{"code": "probe_unavailable_or_failed"}]}
    print(json.dumps(result, indent=2, allow_nan=False))
    return {"PASS": 0, "FAIL": 1, "HOLD": 2}[result["technical_gate"]]


if __name__ == "__main__":
    raise SystemExit(main())
