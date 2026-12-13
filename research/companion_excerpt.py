"""Reproducible Apollo 9 excerpt survey. No production selections or edits."""

import re
import zipfile
from companion_pilot_asr import ROOT, runner
from pathlib import Path
import soundfile as sf
from scipy import signal
import nara_irig
import verified_irig
import irig_diagnostics
import irig_motion
import irig_waveform

BASE = ROOT / "alternate"


def clock(root, source):
    path = root / "survey.json"
    duration = sf.info(source).duration
    if not path.exists():
        frames, _ = nara_irig.decode_stream(source, None, 8000)
        strict = [f.row() for f in frames if f.strict]
        runner.put(
            path,
            runner.encoded(
                dict(
                    sha256=runner.digest(source),
                    channel=30,
                    decoded_s=duration,
                    strict=len(strict),
                    frames=strict,
                    decoder_sha256=runner.digest(Path(nara_irig.__file__)),
                )
            ),
        )
    # This diagnostic registers only the isolated timecode fragment to its own first sample.
    row = dict(
        bytes=source.stat().st_size,
        mtime_ns=source.stat().st_mtime_ns,
        channel=30,
        path=str(source),
        sample_rate=8000,
        frames=sf.info(source).frames,
        start_seconds=0,
        end_seconds=duration,
    )
    root = root / "clock-v2"
    origin = root / "fragment.json"
    runner.put(origin, runner.encoded(row))
    inv = dict(
        tape=root.name,
        channels=[row],
        duration_seconds=duration,
        alignment=dict(path=str(origin)),
    )
    irig_motion.build(inv, path, root / "seed")
    irig_waveform.build(root / "seed", root / "waveform", 4)
    irig_diagnostics.generate(root / "waveform", root / "diagnostic")
    corrected = root / "diagnostic/CH30_waveform_corrected.wav"
    frames, _ = nara_irig.decode_stream(corrected, None, 8000)
    strict = [
        [f["t"], f["clock"], f["quality"]]
        for f in (r.row() for r in frames)
        if f["strict"]
    ]
    report = verified_irig.check_frames(
        dict(frames=strict, strict=len(strict)),
        runner.read(root / "waveform/evidence.json"),
        include_bounds=True,
    )
    runner.put(root / "verified.json", runner.encoded(report))
    print(root, report, flush=True)


def stage():
    import shutil

    if shutil.disk_usage(ROOT).free < 10 * 2**30:
        raise ValueError("Need 10 GiB excerpt workspace")
    for tape, n in [("A9_T307", 0), ("A9_T306", 10)]:
        root = BASE / tape
        with zipfile.ZipFile(runner.INCOMING / f"Hansen-Audio-{tape}.zip") as z:
            for member in z.namelist():
                m = re.search(r"_CH(\d+)_.*-" + str(n) + r"\.wav$", member)
                if m:
                    path = root / f"CH{int(m[1]):02}.wav"
                    if not path.exists():
                        runner.put(path, z.read(member))
                    runner.put(
                        path.with_suffix(".source.json"),
                        runner.encoded(
                            dict(
                                member=member,
                                crc=z.getinfo(member).CRC,
                                sha256=runner.digest(path),
                            )
                        ),
                    )
    for root in BASE.glob("A9_T???"):
        clock(root, root / "CH30.wav")


def transcribe():
    from faster_whisper import WhisperModel, BatchedInferencePipeline

    snapshot = next(
        (
            Path.home()
            / ".cache/huggingface/hub/models--distil-whisper--distil-large-v3.5-ct2/snapshots"
        ).iterdir()
    )
    model = BatchedInferencePipeline(
        WhisperModel(str(snapshot), device="cuda", local_files_only=True)
    )
    for path in sorted(BASE.glob("A9_T*/CH*.wav")):
        dest = path.with_suffix(".words.json")
        if dest.exists() or path.stem == "CH30":
            continue
        x, sr = sf.read(path, dtype="float32")
        x = signal.sosfilt(
            signal.butter(5, [350, 3200], fs=sr, btype="bandpass", output="sos"), x
        )
        x = signal.resample_poly(x.astype("f"), 16000, sr)
        segments, _ = model.transcribe(
            x,
            language="en",
            beam_size=1,
            batch_size=16,
            word_timestamps=True,
            vad_filter=True,
            vad_parameters=dict(threshold=0.14),
        )
        tokens = [(w.word, w.start) for s in segments for w in s.words]
        runner.put(dest, runner.encoded(tokens))
        print(path, len(tokens), flush=True)


if __name__ == "__main__":
    stage()
    transcribe()
