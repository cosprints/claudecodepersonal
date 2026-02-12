"""Zoom API importer for meeting transcripts and chat messages.

Uses Zoom's Server-to-Server OAuth app to pull cloud recordings
and their associated transcripts.

Setup:
1. Go to https://marketplace.zoom.us and create a Server-to-Server OAuth app
2. Add scopes: recording:read:admin, meeting:read:admin
3. Set ZOOM_ACCOUNT_ID, ZOOM_CLIENT_ID, ZOOM_CLIENT_SECRET in .env
"""

from __future__ import annotations

import base64
from datetime import datetime, timedelta

import httpx

from second_brain.config import ZoomConfig
from second_brain.importers.base import BaseImporter
from second_brain.models import Message, MessageRole, Source, ZoomTranscriptSegment

ZOOM_API_BASE = "https://api.zoom.us/v2"
ZOOM_AUTH_URL = "https://zoom.us/oauth/token"


class ZoomImporter(BaseImporter):
    def __init__(self, config: ZoomConfig) -> None:
        self._config = config
        self._access_token: str | None = None
        self._client = httpx.AsyncClient(timeout=60.0)

    @property
    def source_name(self) -> str:
        return "Zoom"

    def is_configured(self) -> bool:
        return self._config.is_configured

    async def _authenticate(self) -> str:
        """Get OAuth access token using Server-to-Server OAuth."""
        if self._access_token:
            return self._access_token

        credentials = base64.b64encode(
            f"{self._config.client_id}:{self._config.client_secret}".encode()
        ).decode()

        resp = await self._client.post(
            ZOOM_AUTH_URL,
            headers={"Authorization": f"Basic {credentials}"},
            data={
                "grant_type": "account_credentials",
                "account_id": self._config.account_id,
            },
        )
        resp.raise_for_status()
        self._access_token = resp.json()["access_token"]
        return self._access_token

    async def _api_get(self, path: str, params: dict | None = None) -> dict:
        token = await self._authenticate()
        resp = await self._client.get(
            f"{ZOOM_API_BASE}{path}",
            headers={"Authorization": f"Bearer {token}"},
            params=params,
        )
        resp.raise_for_status()
        return resp.json()

    async def fetch_messages(self, limit: int | None = None) -> list[Message]:
        """Fetch transcripts from recent Zoom cloud recordings."""
        meetings = await self._get_recordings(months_back=3)
        messages: list[Message] = []

        for meeting in meetings[: limit or 50]:
            transcript_segments = await self._get_transcript(meeting)
            messages.extend(seg.to_message() for seg in transcript_segments)

        return messages

    async def _get_recordings(self, months_back: int = 3) -> list[dict]:
        """Get list of cloud recordings from the past N months."""
        from_date = (datetime.utcnow() - timedelta(days=30 * months_back)).strftime("%Y-%m-%d")
        to_date = datetime.utcnow().strftime("%Y-%m-%d")

        data = await self._api_get(
            "/users/me/recordings",
            params={"from": from_date, "to": to_date, "page_size": 100},
        )

        meetings = []
        for meeting in data.get("meetings", []):
            # Look for meetings that have transcript files
            recording_files = meeting.get("recording_files", [])
            has_transcript = any(f.get("file_type") == "TRANSCRIPT" for f in recording_files)
            if has_transcript:
                meetings.append(meeting)

        return meetings

    async def _get_transcript(self, meeting: dict) -> list[ZoomTranscriptSegment]:
        """Download and parse a meeting transcript (VTT format)."""
        recording_files = meeting.get("recording_files", [])
        transcript_file = next(
            (f for f in recording_files if f.get("file_type") == "TRANSCRIPT"), None
        )
        if not transcript_file:
            return []

        download_url = transcript_file.get("download_url", "")
        if not download_url:
            return []

        token = await self._authenticate()
        resp = await self._client.get(
            download_url,
            headers={"Authorization": f"Bearer {token}"},
            follow_redirects=True,
        )
        resp.raise_for_status()
        vtt_content = resp.text

        meeting_id = str(meeting.get("id", ""))
        meeting_topic = meeting.get("topic", "Zoom Meeting")
        meeting_start = meeting.get("start_time", "")
        try:
            base_time = datetime.fromisoformat(meeting_start.replace("Z", "+00:00"))
        except (ValueError, AttributeError):
            base_time = datetime.utcnow()

        return self._parse_vtt(vtt_content, meeting_id, meeting_topic, base_time)

    @staticmethod
    def _parse_vtt(
        vtt: str, meeting_id: str, topic: str, base_time: datetime
    ) -> list[ZoomTranscriptSegment]:
        """Parse WebVTT transcript into structured segments."""
        segments: list[ZoomTranscriptSegment] = []
        lines = vtt.strip().split("\n")
        i = 0

        while i < len(lines):
            line = lines[i].strip()

            # Look for timestamp lines like "00:01:23.456 --> 00:01:25.789"
            if "-->" in line:
                parts = line.split("-->")
                if len(parts) == 2:
                    start_seconds = _vtt_time_to_seconds(parts[0].strip())
                    end_seconds = _vtt_time_to_seconds(parts[1].strip())

                    # Next line(s) are the text, possibly with speaker prefix
                    i += 1
                    text_lines = []
                    while i < len(lines) and lines[i].strip():
                        text_lines.append(lines[i].strip())
                        i += 1

                    full_text = " ".join(text_lines)
                    speaker = "Unknown"

                    # Zoom VTT format: "Speaker Name: text"
                    if ": " in full_text:
                        speaker, _, full_text = full_text.partition(": ")

                    if full_text:
                        segments.append(
                            ZoomTranscriptSegment(
                                meeting_id=meeting_id,
                                meeting_topic=topic,
                                speaker=speaker,
                                text=full_text,
                                start_time=start_seconds,
                                end_time=end_seconds,
                                timestamp=base_time + timedelta(seconds=start_seconds),
                            )
                        )
            i += 1

        return segments

    async def close(self) -> None:
        await self._client.aclose()


def _vtt_time_to_seconds(time_str: str) -> float:
    """Convert VTT timestamp (HH:MM:SS.mmm) to seconds."""
    time_str = time_str.strip()
    parts = time_str.split(":")
    try:
        if len(parts) == 3:
            h, m, s = parts
            return int(h) * 3600 + int(m) * 60 + float(s)
        if len(parts) == 2:
            m, s = parts
            return int(m) * 60 + float(s)
    except ValueError:
        pass
    return 0.0
