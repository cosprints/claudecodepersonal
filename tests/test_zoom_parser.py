"""Tests for the Zoom VTT transcript parser."""

from datetime import datetime

from second_brain.importers.zoom import ZoomImporter


SAMPLE_VTT = """WEBVTT

1
00:00:01.000 --> 00:00:04.500
Alice: Good morning everyone, let's get started.

2
00:00:05.000 --> 00:00:08.200
Bob: Sure, I have updates on the backend.

3
00:00:09.000 --> 00:00:15.000
Alice: Great, go ahead. We need to finalize the API design today.
"""


def test_parse_vtt():
    base_time = datetime(2025, 3, 10, 9, 0, 0)
    segments = ZoomImporter._parse_vtt(SAMPLE_VTT, "meeting-1", "Standup", base_time)

    assert len(segments) == 3
    assert segments[0].speaker == "Alice"
    assert "get started" in segments[0].text
    assert segments[1].speaker == "Bob"
    assert segments[2].speaker == "Alice"
    assert "API design" in segments[2].text


def test_parse_vtt_timestamps():
    base_time = datetime(2025, 3, 10, 9, 0, 0)
    segments = ZoomImporter._parse_vtt(SAMPLE_VTT, "m1", "Test", base_time)

    assert segments[0].start_time == 1.0
    assert segments[0].end_time == 4.5
    assert segments[1].start_time == 5.0


def test_segment_to_message():
    base_time = datetime(2025, 3, 10, 9, 0, 0)
    segments = ZoomImporter._parse_vtt(SAMPLE_VTT, "m1", "Test", base_time)

    msg = segments[0].to_message()
    assert msg.source.value == "zoom"
    assert msg.sender_name == "Alice"
    assert msg.chat_name == "Test"
