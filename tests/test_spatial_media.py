"""Offline checks for the research camera conventions and retained measurements."""

import json
from pathlib import Path
import sys

import numpy as np

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "research/spatial_media"))
from panorama import DESIGN, GRID, film, overlap, transfer, triangulate, world, separation
from station7 import CAT, angles, fit, h, residual


def test_camera_axes_and_north_wrap():
    x = np.array([0., 100., 0.])
    y = np.array([0., 0., 100.])
    az, el = angles([359, 0, 0, 100], x, y)
    assert np.allclose(az, [359, 404, 359])
    assert np.allclose(el, [0, 0, 45])
    az, el = angles([0, 0, 90, 100], x, y)
    assert np.allclose(az, [0, 0, -45])
    assert np.allclose(el, [0, 45, 0])
    sky = np.cos(np.radians(h.AZIMUTH))
    assert np.isclose(residual([360, 0, 0, 100], 0, 0, sky), -1)


def test_no_edge_gets_no_pose():
    for level in (0, 255):
        frame = np.full((480, 720, 3), level, dtype=np.uint8)
        assert fit(frame, np.zeros_like(h.AZIMUTH), False) == {"status": "insufficient edge"}


def test_station7_retains_failures_and_clock():
    root = CAT / "spatial_media"
    trials = json.loads((root / "fits.json").read_bytes())
    photos, tv = trials["rows"][:4], trials["rows"][4:]
    assert photos[2]["status"] == "insufficient edge"
    assert "alternate_left" in photos[2]
    assert len(tv) == 22
    assert any(r["target_s"] == 565 and "az" not in r for r in tv)
    for row in tv:
        assert abs(row["pts_s"] - row["frame"] * 1001/60000) < .000001
        assert abs(row["get_s"] - 523903.641833 - row["pts_s"]/.998401429) < .001
    data = np.genfromtxt(root / "ridge.tsv", names=True, delimiter="\t")
    assert np.allclose(data["az_deg"], np.linspace(10, 60, 2001))
    assert np.isin(data["grid_m"], [3, 5, 7, 59]).all()
    summit = data[data["combined_deg"].argmax()]
    assert summit["grid_m"] == 3 and 22000 < summit["peak_m"] < 24000
    assert 3.77 < summit["lon_e"] < 4.27 and 25.78 < summit["lat_n"] < 27.17
    comparison = json.loads((root / "comparison.json").read_bytes())
    assert round(comparison["baseline"]["fixed_test_deg"][1], 3) == photos[3]["test_p95"]


sys.path.insert(0, str(ROOT / "research/spatial_media/prototype"))
from check import project
from motion import COUNT, FPS, START, STRIDE
from trail import SAMPLES
from web import export as export_station7


def test_station7_display_ray_roundtrip():
    x = np.array([20., 125., 499., 604.])
    y = np.array([20., 358., 85., 325.])
    for pose in [[-76., -2., -6., 885.], [0., 2., 4., 879.], [35., 8., 8., 3440.]]:
        az, el = angles(pose, x-319.5, 239.5-y)
        u, v = project(az, el, pose)
        assert np.allclose(u, x) and np.allclose(v, y)


def test_station7_masks_and_status():
    track = np.array(h.read(CAT / "spatial_media/station7_track.json"))
    assert track.shape == ((COUNT-1)//STRIDE+1, 5)
    assert np.isfinite(track).all() and np.all(track[:, 3] > 0)
    assert set(track[:, 4]) == {0, 1, 2}
    seconds = START+np.arange(len(track))*STRIDE/FPS
    assert np.array_equal(track[:, 4] == 0, (seconds > 559) & (seconds < 578))
    close = track[seconds >= 702]
    assert np.all(close[:, 4] == 2)
    assert np.ptp(close[:, 0]) < .01 and np.max(close[:, 3]) > 4000
    frames = [round((s-START)*FPS) for s, _, _ in SAMPLES]
    assert sorted(set(frames)) == frames and len(frames) <= 64
    for (second, left, right), frame in zip(SAMPLES, frames):
        assert 0 <= left < right <= 1 and 0 <= frame < COUNT
        assert track[round(frame/STRIDE), 4] != 0
        if 467 <= second < 490 or second >= 690:
            assert left > 0 or right < 1
        assert second < 695


def test_station7_web_export(tmp_path):
    export_station7(tmp_path, "0123456789ab")
    folder = tmp_path / "15/station7"
    html = (folder / "index.html").read_text(encoding="utf8")
    script = (folder / "viewer.js").read_text(encoding="utf8")
    assert '<video id="source" crossorigin="anonymous"' in html
    assert 'src="./viewer.js"' in html and 'src="/15/img/insignia.png"' in html
    assert "base64," not in html and "@@" not in html+script
    assert 'https://media.apolloinrealtime.org/A15/spatial/station7/0123456789ab/' in script
    assert 'video.src=site.videoURL' in script and 'media + "station.mp4"' in script
    assert (ROOT / "research/spatial_media/prototype/viewer.js").read_text("utf8") in script


def test_scan_coordinates_and_independent_rotation():
    affine = np.array([[753., 2.], [-1., 752.], [2008., 2012.]])
    assert np.allclose(film(affine, DESIGN @ affine), GRID * [10, -10])
    source = np.array([359., -8., 1.5, 61.])
    target = np.array([5., -10., -2., 61.])
    xy = GRID * 6.
    # Reproject a set of static directions into the reference scan.
    az, el = angles(target, *xy.T)
    u, v = project(az, el, source)
    reference = np.column_stack((u-319.5, 239.5-v))
    assert np.allclose(transfer(source, np.stack((xy, reference), axis=1)), target)
    assert overlap(np.zeros((5, 2, 2)), 61.)["status"] == "too few matches"


def test_triangulation_sign_from_training_only():
    xyz = np.array([[2., -1., 9.], [0., -3., 6.], [-1., -1., 4.]])
    baseline = np.array([1., 0., 0.])
    u, v = (p/np.linalg.norm(p, axis=1, keepdims=True) for p in (xyz, xyz-baseline))
    points, base, depths = triangulate(u, v, -baseline, np.array([True, False, False]))
    assert np.allclose(points, xyz) and np.allclose(base, baseline)
    assert np.all(depths > 0)


def test_station7_photo_evidence():
    root = CAT / "spatial_media"
    r = json.loads((root / "panorama.json").read_bytes())
    ids = {str(i) for i in range(12201, 12223)}
    assert set(r["grids"]) == set(r["gradient_screen"]) == ids
    assert len(r["overlaps"]) == 22
    assert r["overlaps"]["12201-12202"]["status"] == "too few matches"
    assert r["overlaps"]["12222-12201"]["status"] == "weak or clustered"
    for grid in r["grids"].values():
        peaks = np.array(grid["peaks"])
        keep = peaks[:, 3] == 1
        assert len(peaks) == 25 and keep.sum() == grid["fit_px"][0]
        delta = DESIGN @ grid["affine"] - peaks[:, :2]
        assert np.max(np.linalg.norm(delta[keep], axis=1)) < 2
    poses = r["directions"]
    assert poses["12207"]["source"] == poses["12209"]["source"] == 12208
    assert poses["12207"]["level_deg"][2] < .1 < poses["12207"]["gradient_deg"][2]
    assert poses["12209"]["gradient_deg"][2] < .1 < poses["12209"]["level_deg"][2]
    for i in ("12204", "12205", "12206"):
        assert abs(poses[i]["lm"]["az"]-r["lm_from_rover_deg"]) < .03
    rows = np.genfromtxt(root / "photo_tracks.tsv", delimiter="\t", names=True)
    assert len(rows) == r["three_view"]["total"]
    test = (rows["y06"] < -12) & (rows["y07"] < -12)
    assert np.array_equal(test, rows["test"]) and not rows["fit"][test].any()
    assert test.sum() == r["three_view"]["lower_deg"][0] == 32
    for field, key in [("prediction_deg", "lower_deg"), ("rotation_deg", "lower_rotation")]:
        assert np.allclose(np.percentile(rows[field][test], [50, 95]),
                           r["three_view"][key][1:], atol=1e-5)

    # Replay the third-view prediction from the retained, rounded camera data.
    u, v, w = (world(poses["122"+n]["pose"], np.column_stack((rows["x"+n], rows["y"+n])))
               for n in ("06", "07", "08"))
    base = np.array(r["motion"]["12206-12207"]["axis"])
    axis = np.array(r["motion"]["12207-12208"]["axis"])
    points, base, depths = triangulate(u, v, base, rows["fit"].astype(bool))
    assert np.allclose(depths[test, 0], rows["depth06"][test], atol=1e-5)
    pred = points-base-r["three_view"]["ratio"]*axis
    pred /= np.linalg.norm(pred, axis=1, keepdims=True)
    assert np.allclose(separation(pred[test], w[test]), rows["prediction_deg"][test], atol=1e-5)

from surface_photos import exposure_position, field_of_view, seconds


def test_per_photo_placement():
    source = h.read(CAT / "spatial_media/panorama.json")
    assert seconds("145:28:12") == 523692
    for key, row in source["directions"].items():
        fov = field_of_view(source, key)
        axis, *corners = np.array(fov["rays"])
        assert np.allclose(corners @ axis, 1)
        assert np.isclose(np.degrees(np.arctan2(axis[0], -axis[2])) % 360, row["pose"][0])
        assert corners[0][1] > corners[3][1]
        assert corners[1][0] > corners[0][0]
    track = [dict(get=t, visible=v, lonLat=[float(t), 0.])
             for t, v in [(1, True), (3, True), (5, False), (7, True)]]
    assert np.allclose(exposure_position(track, 2), [2, 0])
    assert np.allclose(exposure_position(track, 4), [3, 0])
    assert all(exposure_position(track, t) is None for t in [0, 5, 6, 8])

def test_full_exposure_audit():
    from exposure_catalog import table, EVIDENCE
    from collections import Counter
    photos = table(EVIDENCE/"exposures.tsv")
    master = {r["photo_id"]: r for r in table(CAT.parent/"A15_photos.csv", "|")}
    assert len(master) == 2390
    assert len(photos) == len({r["id"] for r in photos}) == 1153
    assert {r["photo_id"] for r in table(CAT/"surface/photo_times.tsv")} <= {r["id"] for r in photos}
    assert sum(int(r["lroc_events"]) for r in photos) == 713
    assert sum(not int(r["lroc_events"]) for r in photos) == 467
    assert {r["id"] for r in photos if not r["east_m"]} == {f"AS15-88-{i}" for i in range(11867,11872)}
    assert Counter(r["group"] for r in photos if r["east_m"]) == {
        "1":184, "2":428, "3":386, "0":78, "4":15, "5":57}
    for r in photos:
        assert r["get"] == master[r["id"]]["GET_taken"]
        assert len(r["sha256"]) == 64
    assert all(master[f"AS15-84-{n}"]["status"]=="open" for n in range(11350,11353))
    assert master["AS15-92-12405a"]["GET_taken"] == master["AS15-92-12406"]["GET_taken"]


def test_surface_photo_export_includes_disputed_scans_without_coordinates(monkeypatch):
    import surface_photos
    disputed = dict(id="AS15-88-11867", eva=3, person="Irwin", mount="disputed", stamp="164:03:40")
    placed = dict(id="AS15-88-11872", get=591725, eva=3, person="Irwin", mount="walk", x=1, z=2)
    monkeypatch.setattr(surface_photos, "catalog", lambda _: ([placed], [], [placed, disputed]))
    rows, _ = surface_photos.build(None)
    assert rows == [dict(id="AS15-88-11867", eva=3, person="Irwin", mount="disputed", get=590620), placed]


def test_extended_directions():
    from exposure_catalog import table, EVIDENCE
    from rover_fix import fit
    poses = json.loads((EVIDENCE/"directions.json").read_bytes())
    evidence = {r["id"]: r for r in table(EVIDENCE/"exposures.tsv")}
    keys = {r["id"] for r in evidence.values() if r["bearing_deg"]}
    assert keys == set(poses["directions"]) == set(poses["grids"])
    assert len(keys) == 798
    assert sum(evidence[k]["lens_mm"]=="500" for k in keys)==230
    assert len((EVIDENCE/"trials.jsonl").read_bytes().splitlines())==1148
    for k in keys:
        row = poses["directions"][k]
        assert poses["grids"][k]["sha256"] == evidence[k]["sha256"]
        assert row["pose"][0] == float(evidence[k]["bearing_deg"])
        assert abs(row["pose"][3]-float(evidence[k]["lens_mm"])) < 2
        if "reference" in row:
            ref = row["reference"]
            assert row["depth"] > poses["directions"][ref].get("depth",0)
            assert evidence[ref]["group"] == evidence[k]["group"]
        axis,*corners = np.array(field_of_view(poses,k)["rays"])
        assert np.allclose(np.dot(corners,axis),1,atol=1e-5)
    assert fit() == json.loads((EVIDENCE/"rover_fix.json").read_bytes())


def test_station6a_clipped_stereo_skylines():
    from exposure_catalog import EVIDENCE
    from review_survey import plausible

    poses = json.loads((EVIDENCE / "directions.json").read_bytes())["directions"]
    trials = {r["id"]: r for r in map(json.loads, (EVIDENCE / "trials.jsonl").read_text().splitlines())}
    for key, bearing in [("AS15-90-12199", 303.97), ("AS15-90-12200", 301.12)]:
        checks = trials[key]["upper_limb"]
        assert [c["method"] for c in checks] == [75, 95, 115]
        assert all(plausible(c) and abs(c["pose"][0] - bearing) < .05 for c in checks)
        assert poses[key] == dict(basis="clipped skyline", **checks[1])


def test_revised_camera_clocks():
    from exposure_catalog import table, EVIDENCE
    times = table(EVIDENCE/"timing.tsv")
    assert len(times)==157
    assert sum(r["previous_get"]!=r["selected_get"] for r in times)==147
    master = {r["photo_id"]:r for r in table(CAT.parent/"A15_photos.csv", "|")}
    for r in times:
        assert master[r["id"]]["GET_taken"] == r["selected_get"]
        assert r["earliest"]<=r["selected_get"]<=r["latest"]
        assert r["earliest"] == master[r["id"]]["earliest_GET"]
        assert r["latest"] == master[r["id"]]["latest_GET"]
    for seq in table(EVIDENCE/"sequences.tsv"):
        rows = [r for r in times if r["group"]==seq["first"]]
        assert len(rows)==int(seq["last"])-int(seq["first"])+1
        assert rows[0]["selected_get"] == seq["from_get"]
        assert rows[-1]["selected_get"] == seq["to_get"]
        if seq["first"] == "11867":
            assert {r["selected_get"] for r in rows} == {"164:03:40"}
        else:
            assert all(a["selected_get"]<b["selected_get"] for a,b in zip(rows,rows[1:]))
    clips = {r["id"]:r for r in table(CAT/"video/web.tsv")}
    for t in table(EVIDENCE/"tv.tsv"):
        clip=clips[t["clip"]]
        assert clip["simulation"]=="0"
        assert float(clip["get_start_s"])<=seconds(t["from_get"])<seconds(t["to_get"])<=float(clip["get_end_s"])
        if t["anchor_frame"]:
            row, = [r for r in times if r["id"].endswith(t["anchor_frame"])]
            assert t["from_get"] <= row["selected_get"] == t["estimate"] <= t["to_get"]


def test_magazine_order_and_handover():
    from exposure_catalog import EVIDENCE, film_brackets, table
    rows = table(EVIDENCE / "exposures.tsv")
    review = table(EVIDENCE / "unplaced.tsv")
    audit = [dict(id=r["id"], stamp=r["get"], xy=r["east_m"]) for r in rows]
    brackets = film_brackets(audit)
    assert len(brackets) == 5
    for r in review:
        if r["id"] not in brackets:
            assert r["reason"] == "post-rendezvous orbit"
            continue
        assert brackets[r["id"]] == [r["after_frame"], r["before_frame"]] == [
            "AS15-88-11866", "AS15-88-11872"]
        assert r["earliest_get"] == "163:59:41" < r["master_get"]
        assert r["latest_get"] == "164:22:16" > r["master_get"]
    matches = table(EVIDENCE / "ground_matches.tsv")
    assert max(int(r["inliers"]) for r in matches if r["target"] not in brackets) <= 4
    assert {r["source"] for r in matches if int(r["inliers"]) > 50} == set(brackets)


def test_station7_full_turn_and_shared_ridge():
    from check_sweep import TURN
    from exposure_catalog import EVIDENCE, PANORAMA, table

    data = json.loads((EVIDENCE / "directions.json").read_bytes())
    rows = table(EVIDENCE / "exposures.tsv")
    turn = [r for r in rows if r["mount"] == "panorama"]
    assert [r["id"] for r in turn] == TURN
    assert {(float(r["east_m"]), float(r["south_m"])) for r in turn} == {PANORAMA}
    assert {r["id"] for r in table(EVIDENCE / "horizons.tsv")} == {r["id"] for r in rows}
    poses = data["directions"]
    bearings = np.array([poses[k]["pose"][0] for k in TURN])
    steps = np.diff(np.r_[bearings, bearings[0]]) % 360
    assert np.all((steps > 0) & (steps < 30))
    assert np.isclose(steps.sum(), 360)
    assert np.allclose(bearings[[0, 9, 10, 11, 12, -1]], [284.96, 71.31, 92.42, 113.25, 135.29, 263.59], atol=.02)
    for k in TURN[14:17]:
        assert poses[k]["basis"] == "overlap skyline"
        assert poses[k]["seed"]["inliers"] >= 30
        assert poses[k]["test"][1] < .05
    seams = table(EVIDENCE / "station7_seams.tsv")
    assert [r["first"] for r in seams] == TURN
    assert [r["second"] for r in seams] == TURN[1:] + TURN[:1]
    clipped = table(EVIDENCE / "station7_clipped.tsv")
    high = [float(r["separation_deg"]) for r in clipped if float(r["min_elevation_deg"]) > 6]
    assert len(high) >= 60 and np.median(high) < .1
    assert sum(error < .2 for error in high) >= 45
    for r in seams:
        if r["first"] == "AS15-90-12217":
            assert r["samples"] == "0" and not r["median_deg"]
        else:
            assert int(r["samples"]) >= 40
            assert float(r["median_deg"]) < .06


def test_glare_and_skyline_occlusion():
    from horizon_survey import trace

    y, x = np.mgrid[:1000, :1000]
    ridge = 180 + 24 * np.cos(x / 80)
    # Bright sky across the frame. The boundary reverses contrast.
    image = np.where(y < ridge, 165 + x * .07, 195)
    image[90:96, 475:504] = 255
    pixels = trace(image.astype(np.uint8), None)
    assert len(pixels) > 125
    expected = 180 + 24 * np.cos(pixels[:, 0] / 80)
    assert np.percentile(abs(expected - pixels[:, 1]), 90) < 1
    blank = np.full_like(image, 200, dtype=np.uint8)
    blank[:26] = 1
    assert not len(trace(blank, None))


def test_skyline_audit_and_both_hatch_magazines():
    from exposure_catalog import table, EVIDENCE
    from collections import Counter

    review = {r["id"]: r for r in table(EVIDENCE/"sky_review.tsv")}
    scans = {r["id"]: r for r in table(EVIDENCE/"horizons.tsv")}
    poses = json.loads((EVIDENCE/"directions.json").read_bytes())["directions"]
    exposures = {r["id"]: r for r in table(EVIDENCE/"exposures.tsv")}
    assert set(review) == set(scans) == set(exposures)
    assert Counter(r["skyline"] for r in review.values()) == {"yes":692,"possible":10,"no":451}
    for k,r in review.items():
        assert r["sha256"] == exposures[k]["sha256"]
        assert scans[k]["skyline"] == r["skyline"]
        if r["skyline"] != "no":
            assert scans[k]["auto"] != "weak"
            assert exposures[k]["east_m"] and exposures[k]["south_m"]
            assert poses[k]["basis"] == scans[k]["pointing"]
    hatch = [k for k,r in exposures.items() if r["mount"] == "hatch"]
    assert len(hatch) == 78 and all(k in poses for k in hatch)
    assert len(poses["AS15-85-11376"]["checks"]) == 8
    assert abs(poses["AS15-85-11376"]["pose"][0] - 209.91) < .05
    trials = {r["id"]:r for r in map(json.loads,(EVIDENCE/"trials.jsonl").read_bytes().splitlines())}
    key = "AS15-84-11241"
    ref = next(r for r in trials[key]["wide_checks"] if r["source"] == "AS15-87-11732")
    assert ref["inliers"] >= 40
    assert abs(ref["pose"][0] - poses[key]["pose"][0]) < .1
    assert all(poses[f"AS15-90-{i}"]["test"][0] < .025 for i in range(12246,12249))
    shadows = [r for r in poses.values() if r["basis"] == "helmet shadow"]
    assert len(shadows) == 27
    refined = [r for r in shadows if "ridge_after" in r]
    assert len(refined) == 5
    assert all(r["ridge_after"][1] < r["ridge_before"][1] for r in refined)
    for r in shadows:
        assert r["estimated"] and len(r["controls"]) >= 2
        assert all(poses[c]["basis"] != "helmet shadow" for c in r["controls"])


def test_candidate_scan_is_independent_of_direction_and_site():
    from sky_audit import detect

    image = np.full((1000,1000),160,dtype=np.uint8)
    ridge = dict(count=175,span=850)
    assert detect(image,dict(count=0,span=0))[0] == "weak"
    assert detect(image,ridge)[0] == "graded"
    image[:378] = 0
    assert detect(image,ridge)[0] == "dark"
    image[:378] = np.random.default_rng(5).integers(100,250,size=(378,1000))
    assert detect(image,ridge)[0] == "edge"
