"""Reusable AiRT exports. Mission numbers are unpadded in data and public paths."""

from dataclasses import dataclass
from datetime import datetime, timezone
import json
from pathlib import Path


@dataclass(frozen=True)
class Mission:
    number: int
    repo: Path = Path(__file__).resolve().parents[2]

    def __post_init__(self):
        if type(self.number) is not int or self.number <= 0:
            raise ValueError("Expected a positive Apollo mission number")

    @property
    def prefix(self):
        return f"A{self.number}"

    @property
    def data(self):
        return self.repo / "MISSION_DATA" / str(self.number)

    @property
    def catalog(self):
        return self.data / "catalog"

    @property
    def local(self):
        return self.repo / ".local" / f"airt{self.number}"

    @property
    def public(self):
        return self.repo.parent / "AiRT2/public" / str(self.number)

    @property
    def media(self):
        return Path("N:/Projects/Apollo/media.apolloinrealtime.org") / self.prefix

    @property
    def video(self):
        return Path("N:/Projects/Apollo/video.apolloinrealtime.org") / self.prefix

    def range_zero(self):
        """Read the documented 30-track calibration without changing it."""
        path = self.catalog / "range-zero.json"
        record = json.loads(path.read_bytes())
        utc = record["utc"]
        epoch = datetime.fromisoformat(utc.removesuffix("Z") + "+00:00")
        seconds = (epoch - datetime(epoch.year, 1, 1, tzinfo=timezone.utc)).total_seconds()
        if (record["mission"] != f"Apollo_{self.number:02}" or not record["source"]
                or not utc.endswith("Z") or seconds != record["range_zero_s"]):
            raise ValueError(f"Inconsistent mission or UTC calibration in {path}")
        return utc
