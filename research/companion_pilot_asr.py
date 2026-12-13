"""Experimental transcript leads from raw pilot speech, never used for production ASR."""

from pathlib import Path
import re
import sys

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts/30-track"))
import one_tape as runner

ROOT = Path("F:/30-track-development/companion-pilot")
AUDIO = ROOT / "work/orig_concatenated/A7_T120"


def main(denoised=False):
    from faster_whisper import WhisperModel, BatchedInferencePipeline

    model = BatchedInferencePipeline(
        WhisperModel(
            str(
                next(
                    (
                        Path.home()
                        / ".cache/huggingface/hub/models--distil-whisper--distil-large-v3.5-ct2/snapshots"
                    ).iterdir()
                )
            ),
            device="cuda",
            local_files_only=True,
        )
    )
    for path in sorted(
        (ROOT / "work/denoised/A7_T120").glob("CH*/CH*.wav")
        if denoised
        else AUDIO.glob("*.wav"),
        key=lambda p: ("PAO" not in p.name, "FD_OPS" not in p.name, p.name),
    ):
        if denoised:
            ch = int(path.stem[2:])
            tape = runner.Tape(ROOT/"meta","A7_T120")
            source = tape.receipts("denoised") / path.stem / "denoised.json"
            receipt = runner.read(source if source.exists() else path.parent / "denoised.json")
            if receipt["audio"]["sha256"] != runner.digest(path):
                raise ValueError("Changed v2 denoised channel")
            dest = ROOT / "denoised-leads" / f"CH{ch:02}.json"
        else:
            ch = int(re.search(r"_CH(\d+)_", path.name)[1])
            dest = ROOT / f"leads/CH{ch:02}.json"
        if dest.exists():
            continue
        import soundfile as sf
        from scipy.signal import resample_poly

        audio, rate = sf.read(path, dtype="float32")
        segments, _ = model.transcribe(
            resample_poly(audio, 16000, rate),
            language="en",
            batch_size=32,
            beam_size=1,
            word_timestamps=True,
            vad_filter=True,
            vad_parameters=dict(threshold=0.12, min_silence_duration_ms=300)
            if denoised
            else dict(threshold=0.25, min_silence_duration_ms=450),
        )
        words = [(w.word, w.start) for s in segments for w in s.words]
        runner.put(dest, runner.encoded(dict(sha256=runner.digest(path), words=words)))
        print(ch, len(words), flush=True)


if __name__ == "__main__":
    main("--denoised" in sys.argv[1:])
