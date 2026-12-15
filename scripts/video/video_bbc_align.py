"""Refine BBC review clocks against the scheduled SG programme on a 1 ms grid."""

import av
import numpy as np
from video_bbc import WORK, audio
from video_sources import CATALOG, media_path, read_table, sources, write_table
from video_sync import features, reference


def measure(clip, data, origin, first, last):
    # Interleave 25 phases of the same 25 ms spectral features used in the survey.
    approx = float(clip["get_start_s"]) - float(clip["in_s"])
    start = int(np.floor(origin + approx)) - 2
    end = start + len(data) // 8000 + 5
    phases = []
    for ms in range(25):
        ref, spans = reference(start + ms / 1000, end + ms / 1000)
        if len(spans) != 1 or spans[0] != (
            start + ms / 1000,
            end + ms / 1000,
            clip["reference"],
        ):
            raise ValueError("Check SG boundary")
        phases.append(ref)
    bank = np.stack(phases, axis=2).reshape(ref.shape[0], -1)
    width = (160 - 1) * 25 + 1  # span of 160 spectral frames in milliseconds
    query = features(data)
    for t in range(first, last + 1):
        i = (t - origin - 2) * 40
        x = query[:, i : i + 160]
        j = round((t + approx - start - 2) * 1000) - 400
        # Four-second windows. Slide over the local neighbourhood of the broad match.
        block = bank[:, j : j + 800 + width]
        y = np.lib.stride_tricks.sliding_window_view(block, width, axis=1)[:, :, ::25]
        dot = np.einsum("ijk,ik->j", y, x)
        scores = dot / np.maximum(
            np.linalg.norm(x) * np.sqrt(np.einsum("ijk,ijk->j", y, y)), 1e-8
        )
        k = int(scores.argmax())
        if scores[k] >= 0.35 and 0 < k < 800:
            yield {
                "source": clip["source"],
                "file_s": t,
                "get_s": round(start + 2 + (j + k) / 1000, 3),
                "correlation": round(float(scores[k]), 5),
                "reference": clip["reference"],
            }


def refine():
    rows = []
    for clip in read_table(CATALOG / "bbc_review.tsv"):
        sid = clip["source"]
        if sid == "BBC-DA7265":
            origin, first, last = 990, 999, 1321
            cache = WORK / "eva980.npy"
            if not cache.exists():
                with av.open(str(media_path(sources()[sid]))) as f:
                    np.save(
                        cache,
                        np.concatenate(
                            [audio(f, t, False)[:, 0] for t in range(980, 1330, 10)]
                        ),
                    )
            data = np.load(cache)[10 * 8000 :]

        else:
            origin, first, last = {
                "BBC-H-LCA1137L-01": (1530, 1561, 1584),
                "BBC-DA7329": (1610, 1618, 1687),
            }[sid]
            data = np.load(WORK / f"pilot-{sid}.npy")[:, 0]
        points = list(measure(clip, data, origin, first, last))
        rows.extend(points)
        x, y = np.array([(r["file_s"], r["get_s"]) for r in points]).T
        m, c = np.polyfit(x, y, 1)
        err = y - m * x - c
        print(
            sid,
            len(x),
            x[0],
            x[-1],
            max(np.diff(x)),
            m,
            c,
            np.percentile(err, [0, 5, 50, 95, 100]),
            flush=True,
        )
        print(
            [(int(t), round(float(e), 3)) for t, e in zip(x, err) if abs(e) > 0.02][:20]
        )
    write_table(WORK / "bbc_alignment.tsv", rows)


if __name__ == "__main__":
    refine()
