"""Read-only: run the project's NARA IRIG-B decoder (nara_irig.decode_stream) on an excerpt.

  uv run python research/a17_796_irig/try_decode.py FILE START_S DURATION_S [channel]
"""
import sys
from collections import Counter
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[2] / 'scripts/sg-audio/01_sg-nara'))
import nara_irig  # noqa: E402


def main():
    path, start, dur = sys.argv[1], float(sys.argv[2]), float(sys.argv[3])
    ch = int(sys.argv[4]) if len(sys.argv) > 4 else 0
    frames, total = nara_irig.decode_stream(path, ch, 48000, start_s=start, duration_s=dur)
    strict = [f for f in frames if f.strict]
    print(f'{len(frames)} candidates, {len(strict)} strict in {total - start:.0f} s')
    print('marks histogram', sorted(Counter(f.marks for f in frames).items()))
    for f in strict[:8] + strict[-3:]:
        print(f'  t={f.t:10.3f}  day {f.day:3d} {f.hours:02d}:{f.minutes:02d}:{f.seconds:02d}  q={f.quality:.2f}')


if __name__ == '__main__':
    main()
