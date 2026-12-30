# Station 7 · parked rover television

Open **Station-7.html** in Chrome with WebGL 2 enabled. The locally built file (about 62 MiB) contains the Three.js modules, NASA mission patch, TV excerpt with synchronized space-to-ground audio, camera track, terrain, texture and trail. It needs no server, network connection or running AiRT2 app. The HTML is a generated local artifact. The smaller `index.html` is its build template.

The excerpt opens paused at **01:05** with the first sweep already visible. Press Space to play. Try **Return pan** to see a second view cross the old trail. **Restart** plays all 4 minutes 45 seconds. In **Crew crossing**, the astronauts move through the TV picture. **Crew close-up** switches from Panorama to Follow TV so the zoom is large enough to inspect. The current picture has an amber border.

- **Panorama** shows the fixed landscape. Drag and scroll to look around from the same pivot. On narrow screens the default view recentres at the edges. **Follow TV** centres the live pointing and adjusts magnification. **Original** shows the entire square-pixel review encode without projection.
- Toggle **TV**, **Picture trail** and **Skyline** independently. For a direct model comparison turn the trail off, show the cyan line and vary TV opacity. Hover over a trail patch to see GET and click to revisit its source.
- Space toggles playback. M or the speaker button mutes and restores the sound. The volume slider controls this player only. The arrows step five seconds, Home seeks to zero, 1–3 select modes and V/T/H toggle layers. R resets the view and F toggles full screen. The information panel includes the controls.
- The striped interval around **01:34–01:53** has no reliable pointing. The video plays separately there. The old trail remains. Skip ahead jumps to the clearer return sweep.

## How it works

The ground mesh stays fixed at the [Station 7 trial position](../../../MISSION_DATA/15/catalog/spatial_media/README.md), 1.6 m above the 5 m LROC valley grid. The model blends the valley boundary into native SLDEM2015 using the existing vertical offset. It includes lunar curvature and samples out to 95 km. The viewer reconstructs the polar mesh and depth-tests its triangles once into a bearing/elevation panorama. A local NAC ortho crop textures nearby ground. Shading is illustrative. The mesh uses the unfiltered 5 m grid for continuity, including uncertain posts. See the [terrain assessment](../../../MISSION_DATA/15/catalog/spatial_media/terrain.md).

Each video pixel defines a ray from that same pivot. The browser interpolates the camera track at the decoded picture time and rotates the rays into local east, up and south coordinates. The display uses an equirectangular projection. A subdivided pinhole image preserves roll and the changing angular footprint. The result has no translational parallax. The camera position, lens and mount remain approximate.

The historical layer contains **57 selected views**. It draws only observations at or before the displayed time, oldest first. Feathered edges and a luminance mask reveal the earlier landscape or terrain. The masks in [trail.py](trail.py) exclude the crew by hand. During the final zoom no new frames enter the trail. This prevents a moving foreground from becoming part of the saved panorama. It does not yet automate identifying astronauts or recovering arbitrary blocked shots. Raw video defects, seams and small registration shifts can still be visible.

## Development site

[Open Station 7 on the AiRT2 development site](https://dev.apolloinrealtime.org/15/station7/). The page is a standalone Vite entry, separate from the mission clock, homepage and mission tabs. The two editions share the display code and controls.

Run `uv run python research/spatial_media/prototype/web.py` with the complete review caches. This stages five files in a content-versioned directory under `N:/Projects/Apollo/media.apolloinrealtime.org/A15/spatial/station7/` and writes the AiRT2 entry in `../AiRT2/15/station7/`. It does not publish anything. The [web loader](web.js) fetches the track, terrain and textures separately. Cross-origin video requests use the MP4 directly so the browser can request byte ranges. The mission patch and Three.js dependency come from AiRT2.

For a release, follow the scoped media deployment procedure in AGENTS.md for just the printed revision. Check all five public hashes, cross-origin headers and a 206 response to a video range request before publishing the AiRT2 entry. Run the AiRT2 checks and build. Its development branches share one deployment, so inspect the active branch before pushing. A previous version of the entry continues to reference its own immutable media directory.

## Rebuild from the repository root

Use the repository Python environment, FFmpeg with libx264, the existing catalog surface rasters and staged Apollo 15 source. The build reads three@0.187.0 and the mission patch from the adjacent AiRT2 checkout. Pass `--assets PATH` for another checkout. The first command below populates and checks missing terrain inputs for the wider experiment.

```text
uv run python research/spatial_media/hadley.py --fetch
uv run python research/spatial_media/prototype/build.py --rebuild
uv run python research/spatial_media/prototype/check.py
node --experimental-vm-modules research/spatial_media/prototype/verify.mjs
```

The packager reads the staged space-to-ground MP3 scheduled for this excerpt, checks the catalog digest and muxes an AAC track with the existing H.264 frames. Playback uses one media element in every view. The audio check compares the embedded stream to the scheduled source at five positions.

With complete caches in `.local/spatial`, omit `--rebuild` to repackage after frontend changes. The full build checks the source hash and regenerates the clip, mesh, camera estimates and still atlas locally. It never writes into the app or the media share. The Node check links the embedded modules, compares the track against the [retained experiment](../../../MISSION_DATA/15/catalog/spatial_media/station7_track.json), and checks ray directions and chronological visibility across the clip. It does not run a WebGL browser. Review any numerical drift before changing the retained track.

[Measurement notes](../../../MISSION_DATA/15/catalog/spatial_media/README.md#long-tv-excerpt) · [Research tracker](../TRACKER.md)
