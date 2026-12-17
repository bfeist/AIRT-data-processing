"""Stage Apollo 15 web audio from the mapped, normalized stage-08 deliveries.

Run from the processing repository with uv run python scripts/airt15/media.py.
Requires FFmpeg with libmp3lame and ffprobe on PATH. One sequential reader
feeds bounded encoders (allow ~1 GB of RAM per worker). Safe to resume.
"""

import argparse
from pathlib import Path

from _mission import APOLLO
from airt import mocr
from airt.mocr import current as current, waveform as waveform
from tail105 import delivery

SOURCE = Path("D:/Apollo_15_30-Track/final")
OUTPUT = APOLLO.media / "MOCR_audio"


def channels(source):
    return mocr.channels(source, APOLLO)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    mocr.add_arguments(parser, final=SOURCE, media=OUTPUT)
    mocr.stage(parser.parse_args(), APOLLO, delivery=delivery, first_tracks=(8, 14, 15, 20))


if __name__ == "__main__":
    main()
