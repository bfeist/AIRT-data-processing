import * as THREE from "three";

const media = "https://media.apolloinrealtime.org/A15/spatial/station7/@@revision@@/";
let model, track, stills;

async function fetchAsset(file) {
  const response = await fetch(media + file);
  if (!response.ok) throw new Error("Unable to load " + file + " (" + response.status + ")");
  return response;
}

async function loadSite() {
  const [data, surface] = await Promise.all([
    fetchAsset("site.json").then(response => response.json()),
    fetchAsset("mesh.bin").then(response => response.arrayBuffer()),
  ]);
  ({ model, track, stills } = data);
  if (surface.byteLength !== model.columns * model.radii.length * 2) {
    throw new Error("Station 7 terrain download is incomplete.");
  }
  return {
    surface,
    atlasURL: media + "atlas.jpg",
    soilURL: media + "ground.jpg",
    videoURL: media + "station.mp4",
  };
}
