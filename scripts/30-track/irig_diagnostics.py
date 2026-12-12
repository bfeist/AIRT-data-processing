"""Optional matched original-track correction and synthesized clock for listening."""
from pathlib import Path
import tempfile

import numpy as np
import soundfile as sf

from irig_samples import SR, interval, unpack
from irig_waveform import CYCLE, PULSE, read_positions, symbols
from shared_tape import load_tape_plan
from tape_metadata import digest, encoded, put, read


def generate(folder, output):
    _, plan, data = load_tape_plan(folder)
    evidence = read(folder/"evidence.json")
    channel = evidence["channel"]
    row = next(r for r in plan["inventory"]["channels"] if r["channel"] == channel)
    begin, end = interval(data, plan["map"], row)
    prefix = f"CH{channel:02}"
    corrected = prefix+"_waveform_corrected.wav"
    reference = prefix+"_synthesized_IRIG.wav"
    binding = dict(plan_sha256=digest(folder/"plan.json"), first_tick=begin,
                   frames=end-begin, implementation_sha256=digest(Path(__file__)))
    if output.exists():
        saved = read(output/"diagnostics.json")
        if (saved["binding"] != binding or
                any(digest(output/name) != saved["audio"][name] for name in (corrected, reference))):
            raise ValueError("Different diagnostic edition")
        return
    code = symbols(np.arange(evidence["first_clock"], evidence["stop_clock"])).ravel()
    code[evidence["optional_ones"]] = 5
    carrier = np.cos(2*np.pi*np.arange(CYCLE)/CYCLE+evidence["phase"])
    first = evidence["first_tick"]
    output.parent.mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory(dir=output.parent) as temp:
        dest = Path(temp)/output.name
        dest.mkdir()
        with (sf.SoundFile(row["path"]) as src,
              sf.SoundFile(dest/corrected, "w", SR, 1, subtype="FLOAT") as wav,
              sf.SoundFile(dest/reference, "w", SR, 1, subtype="FLOAT") as ref):
            for a in range(begin, end, 10*SR):
                b = min(end, a+10*SR)
                positions = unpack(data, a, b)-row["start_seconds"]*SR
                wav.write(read_positions(src, positions))
                template = np.zeros(b-a)
                l, r = max(a, first), min(b, first+len(code)*PULSE)
                if r > l:
                    tick = np.arange(l-first, r-first)
                    gate = tick % PULSE < code[tick//PULSE]*CYCLE
                    template[l-a:r-a] = (.15+.30*gate)*carrier[tick % CYCLE]
                ref.write(template)
        hashes = {name: digest(dest/name) for name in (corrected, reference)}
        put(dest/"diagnostics.json", encoded(dict(binding=binding, audio=hashes)))
        dest.rename(output)
