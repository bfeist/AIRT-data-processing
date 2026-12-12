"""Supply a mission reference and consolidated transcripts to the frozen 07a fitter."""

from importlib.util import module_from_spec, spec_from_file_location
from pathlib import Path

from tape_metadata import digest, encoded, put, read


def transcript_state(path):
    data = read(path)
    state = data["state"]
    return {
        "chunks": state["chunks"],
        "aligned_chunks": state["aligned_chunks"],
        "aligned": state["aligned_chunks"] == state["chunks"] > 0,
        "sha256": digest(path),
    }


def words(path, cache):
    from sg_inputs import words_from_rows

    data = read(path)
    result = words_from_rows(data["segments"], data["identity"]["sample_rate"])
    result.meta = {"digest": transcript_state(path)}
    return result


def prepare(tape, root, channels, reference, prior):
    """Bind a private copy of the hash-bound module. Never patch the process-wide SG pipeline."""
    import sg_stage
    from sg_inputs import TranscriptStore

    manifest = read(reference / "manifest.json")
    ref = reference / "reference.npz"
    if (
        manifest["status"] != "complete"
        or manifest["mission"] != tape.base.name
        or not manifest.get("source")
        or manifest["reference_sha256"] != digest(ref)
    ):
        raise ValueError("Need a verified, independently timed mission SG reference")
    if prior["tape"] != tape.name or not prior.get("source") or not 0 < prior["rate"]:
        raise ValueError("Expected a documented SG search prior for this tape")
    with tape.update():
        shared = tape.base / "shared/space-to-ground"
        put(shared / "manifest.json", encoded(manifest))
        put(shared / "reference.npz", ref.read_bytes())
        put(tape.path / "sg-prior.json", encoded(prior))
    local = root / "sg_reference" / "mission"
    put(local / "manifest.json", (shared / "manifest.json").read_bytes())
    put(local / "reference.npz", (shared / "reference.npz").read_bytes())
    rows = []
    for channel in channels:
        path = tape.path / f"channels/CH{channel['channel']:02d}/transcript.json"
        identity = read(path)["identity"]
        review = read(Path(channel["review_path"]))
        if (
            identity["key"] != f"tape/{tape.name}/CH{channel['channel']:02d}"
            or identity["content_sha256"] != review["audio"]["deflutter"]["sha256"]
            or identity["map_sha256"] != review["map_sha256"]
            or identity["canonical_origin_s"] != channel["origin_s"]
        ):
            raise ValueError("SG transcript and post-flutter channel differ")
        rows.append(
            dict(
                channel,
                archive_wav=channel["wav"],
                identity_dir=str(path),
                identity_id=digest(path),
                plan_sha256=review["plan_sha256"],
            )
        )
    if not rows:
        raise ValueError("No completed channels for timing")
    spec = spec_from_file_location("selected_sg_stage", sg_stage.__file__)
    stage = module_from_spec(spec)
    spec.loader.exec_module(stage)
    stage.STORES = {
        "tape": TranscriptStore(
            "tape", root.parent / "timing_transcripts", root.parent / "asr_sessions", "selected"
        )
    }
    stage.tape_channels = lambda name: [dict(row) for row in rows] if name == tape.name else []
    stage.tape_prior = {tape.name: prior}.__getitem__
    stage.transcript_state = transcript_state
    stage.load_words = words
    # The joint fitter uses this only to identify the calibration in a scratch
    # proposal for reel offsets. The supplied segment priors live in the manifest.
    stage.DRIFT_MAPS = local / "manifest.json"
    stage.OPEN_DECISIONS = stage.OPEN_DECISIONS[:1]
    anchors = stage.build_anchors(tape.name, local, root=root)
    return stage, anchors


def fit(stage, tape, root, anchors):
    if read(anchors / "manifest.json")["result"] != "curve":
        raise ValueError("Insufficient independent SG matches for a timing curve")
    folder = stage.build_fit([tape.name], root=root, anchors_by_tape={tape.name: anchors})
    return folder / "tapes" / tape.name
