import type {
  FilterSpecification,
  LayerSpecification,
  StyleSpecification,
} from "maplibre-gl";

import { basemapStyle } from "@/lib/map-config";

import { CAMPUS_LABELS } from "./campus-labels";

export type Theme = "teal" | "ink" | "dusk";

// Basemaps to compare under the same events. Campus night is ours; the others
// are OpenFreeMap styles and the OpenStreetMap map, shown as published.
export type Basemap =
  | "auto"
  | "campus"
  | "liberty"
  | "bright"
  | "positron"
  | "fiord"
  | "dark"
  | "osm";

export const BASEMAPS: { id: Basemap; label: string; light: boolean }[] = [
  { id: "auto", label: "Follows the sky", light: false },
  { id: "campus", label: "Campus night", light: false },
  { id: "liberty", label: "Liberty", light: true },
  { id: "bright", label: "Bright", light: true },
  { id: "positron", label: "Positron", light: true },
  { id: "fiord", label: "Fiord", light: false },
  { id: "dark", label: "Dark", light: false },
  { id: "osm", label: "OpenStreetMap", light: true },
];

export const isLightBasemap = (id: Basemap) =>
  BASEMAPS.find((item) => item.id === id)?.light ?? false;

// Light map in daylight, the night campus after dark (roughly 7 am to 7 pm in
// Singapore), the way phone map apps switch with the sky.
export const resolveBasemap = (id: Basemap, minutes: number): Basemap =>
  id !== "auto"
    ? id
    : minutes >= 7 * 60 && minutes < 19 * 60
      ? "positron"
      : "campus";

// Night campus basemap. Ground stays dark so event light carries the meaning,
// but each kind of place keeps its own value: the campus is lifted from its
// surroundings, buildings cast a short shadow, greenery reads as green, water
// as blue, and roads step up in brightness by importance.
type Palette = Record<
  | "ground"
  | "landuse"
  | "campus"
  | "grass"
  | "wood"
  | "pitch"
  | "pitchEdge"
  | "water"
  | "building"
  | "buildingEdge"
  | "shadow"
  | "path"
  | "minor"
  | "major"
  | "motorway"
  | "casing"
  | "rail"
  | "outline"
  | "label"
  | "placeLabel"
  | "lamp",
  string
>;

const PALETTES: Record<Theme, Palette> = {
  teal: {
    ground: "#0c1416",
    landuse: "#111b1d",
    campus: "#152529",
    grass: "#17321f",
    wood: "#143323",
    pitch: "#1c3d29",
    pitchEdge: "#2f5c3f",
    water: "#0f3a4d",
    building: "#2b4047",
    buildingEdge: "#526f77",
    shadow: "#060c0e",
    path: "#4f6a72",
    minor: "#34494f",
    major: "#4e646b",
    motorway: "#5a737c",
    casing: "#0a1113",
    rail: "#24383c",
    outline: "#6f9198",
    label: "#a7b9b6",
    placeLabel: "#9fb3ae",
    lamp: "#ffd36e",
  },
  ink: {
    ground: "#0a0d12",
    landuse: "#0f141b",
    campus: "#131a24",
    grass: "#15281e",
    wood: "#132419",
    pitch: "#1a3125",
    pitchEdge: "#2c4a39",
    water: "#0f2d47",
    building: "#283244",
    buildingEdge: "#4b5a74",
    shadow: "#05070b",
    path: "#485670",
    minor: "#303b4d",
    major: "#4a576e",
    motorway: "#56657f",
    casing: "#07090d",
    rail: "#252f3f",
    outline: "#7286a6",
    label: "#a9b3c4",
    placeLabel: "#9aa5b8",
    lamp: "#ffd36e",
  },
  dusk: {
    ground: "#100d17",
    landuse: "#15111e",
    campus: "#1b1628",
    grass: "#1a2a27",
    wood: "#172522",
    pitch: "#1f342e",
    pitchEdge: "#335447",
    water: "#192b4b",
    building: "#2f2842",
    buildingEdge: "#56497a",
    shadow: "#07050c",
    path: "#4e4568",
    minor: "#372f4c",
    major: "#51476b",
    motorway: "#5e537b",
    casing: "#0a0810",
    rail: "#2b2440",
    outline: "#8b7fb0",
    label: "#b3a9c7",
    placeLabel: "#a59bbb",
    lamp: "#ffd06a",
  },
};

const landuse = (value: string): FilterSpecification => [
  "==",
  ["get", "class"],
  value,
];

function paints(p: Palette): Record<string, Record<string, unknown>> {
  return {
    background: { "background-color": p.ground },
    water: { "fill-color": p.water },
    waterway: { "line-color": p.water },
    landuse_residential: { "fill-color": p.landuse, "fill-opacity": 0.7 },
    landcover_wood: { "fill-color": p.wood, "fill-opacity": 1 },
    landuse_park: { "fill-color": p.grass },
    building: {
      "fill-color": p.building,
      "fill-outline-color": p.buildingEdge,
    },
    road_area_pier: { "fill-color": p.ground },
    road_pier: { "line-color": p.ground },
    highway_path: { "line-color": p.path, "line-opacity": 0.55 },
    highway_minor: { "line-color": p.minor, "line-opacity": 1 },
    highway_major_casing: { "line-color": p.casing },
    highway_major_inner: { "line-color": p.major },
    highway_major_subtle: { "line-color": p.major },
    highway_motorway_casing: { "line-color": p.casing },
    highway_motorway_inner: { "line-color": p.motorway },
    highway_motorway_subtle: { "line-color": p.major },
  };
}

function added(p: Palette): { before: string; layer: LayerSpecification }[] {
  return [
    {
      before: "water",
      layer: {
        id: "campus-ground",
        type: "fill",
        source: "openmaptiles",
        "source-layer": "landuse",
        filter: landuse("university"),
        paint: { "fill-color": p.campus },
      },
    },
    {
      before: "landcover_wood",
      layer: {
        id: "landcover-grass",
        type: "fill",
        source: "openmaptiles",
        "source-layer": "landcover",
        filter: landuse("grass"),
        paint: { "fill-color": p.grass },
      },
    },
    {
      before: "waterway",
      layer: {
        id: "landuse-pitch",
        type: "fill",
        source: "openmaptiles",
        "source-layer": "landuse",
        filter: landuse("pitch"),
        paint: { "fill-color": p.pitch, "fill-outline-color": p.pitchEdge },
      },
    },
    {
      before: "building",
      layer: {
        id: "campus-outline",
        type: "line",
        source: "openmaptiles",
        "source-layer": "landuse",
        filter: landuse("university"),
        paint: {
          "line-color": p.outline,
          "line-width": ["interpolate", ["linear"], ["zoom"], 13, 1, 17, 2],
          "line-dasharray": [3, 2],
          "line-opacity": 0.8,
        },
      },
    },
    {
      before: "building",
      layer: {
        id: "building-shadow",
        type: "fill",
        source: "openmaptiles",
        "source-layer": "building",
        minzoom: 14,
        paint: {
          "fill-color": p.shadow,
          "fill-opacity": 0.9,
          "fill-translate": [2.5, 2.5],
        },
      },
    },
  ];
}

type Overlay = { lamp: string; label: string; halo: string; light: boolean };

// Event light and campus names drawn over whichever basemap is shown.
function overlay(style: StyleSpecification, ink: Overlay, labels: boolean) {
  style.glyphs ??= GLYPHS;
  style.sources.campus = {
    type: "geojson",
    data: {
      type: "FeatureCollection",
      features: CAMPUS_LABELS.map(([code, label, lng, lat]) => ({
        type: "Feature",
        properties: { code, label },
        geometry: { type: "Point", coordinates: [lng, lat] },
      })),
    },
  };
  style.sources.lit = {
    type: "geojson",
    data: { type: "FeatureCollection", features: [] },
  };
  style.sources["lit-buildings"] = {
    type: "geojson",
    data: { type: "FeatureCollection", features: [] },
  };
  // The building where something is on lights up: a warm glow at night, a
  // filled shape by day. It sits just above the style's own buildings.
  const lastBuilding = style.layers.findLastIndex(
    (layer) => "source-layer" in layer && layer["source-layer"] === "building",
  );
  const lit = ink.light ? "#ffad33" : ink.lamp;
  style.layers.splice(
    lastBuilding < 0 ? style.layers.length : lastBuilding + 1,
    0,
    {
      id: "lit-building-fill",
      type: "fill",
      source: "lit-buildings",
      paint: {
        "fill-color": lit,
        "fill-opacity": [
          "match",
          ["get", "tone"],
          "lamp",
          ink.light ? 0.85 : 0.6,
          ink.light ? 0.25 : 0.14,
        ],
      },
    },
    {
      id: "lit-building-line",
      type: "line",
      source: "lit-buildings",
      paint: {
        "line-color": ink.light ? "#b86a00" : lit,
        "line-width": ["match", ["get", "tone"], "lamp", 1.6, 1.2],
        "line-opacity": ["match", ["get", "tone"], "lamp", 0.95, 0.7],
      },
    },
  );
  // Light pools read as light only on dark ground; light maps use ink marks.
  if (!ink.light)
    style.layers.push({
      id: "lit-pool",
      type: "circle",
      source: "lit",
      paint: {
        "circle-color": ink.lamp,
        "circle-blur": 1,
        "circle-radius": [
          "interpolate",
          ["exponential", 2],
          ["zoom"],
          14,
          26,
          16,
          70,
          18,
          200,
        ],
        "circle-opacity": [
          "match",
          ["get", "tone"],
          "lamp",
          ink.light ? 0.4 : 0.3,
          ink.light ? 0.18 : 0.12,
        ],
      },
    });
  if (labels)
    style.layers.push({
      id: "campus-labels",
      type: "symbol",
      source: "campus",
      minzoom: 15.2,
      layout: {
        "text-field": ["get", "label"],
        "text-font": ["Noto Sans Regular"],
        "text-size": ["interpolate", ["linear"], ["zoom"], 15.2, 10.5, 18, 13],
        "text-padding": 4,
        "text-max-width": 7,
      },
      paint: {
        "text-color": ink.label,
        "text-halo-color": ink.halo,
        "text-halo-width": 1.5,
      },
    });
  return style;
}

function retint(base: StyleSpecification, theme: Theme) {
  const style = structuredClone(base);
  const palette = PALETTES[theme];
  const paint = paints(palette);
  for (const layer of style.layers) {
    const values = paint[layer.id];
    if (values) {
      const target = (layer.paint ??= {}) as Record<string, unknown>;
      delete target["fill-pattern"];
      Object.assign(target, values);
    } else if (/^railway/.test(layer.id) && layer.type === "line")
      Object.assign((layer.paint ??= {}), { "line-color": palette.rail });
    else if (layer.type === "symbol" && /name|place/.test(layer.id))
      Object.assign((layer.paint ??= {}), {
        "text-color": palette.label,
        "text-halo-color": palette.ground,
        "text-halo-width": 1.4,
        "text-halo-blur": 0,
      });
  }
  const insertBefore = (before: string, layer: LayerSpecification) => {
    const index = style.layers.findIndex((item) => item.id === before);
    style.layers.splice(index < 0 ? style.layers.length : index, 0, layer);
  };
  for (const { before, layer } of added(palette)) insertBefore(before, layer);
  // Draw lakes and ponds above the campus ground and its greenery.
  const water = style.layers.findIndex((item) => item.id === "water");
  if (water >= 0) insertBefore("waterway", style.layers.splice(water, 1)[0]!);
  return overlay(
    style,
    {
      lamp: palette.lamp,
      label: palette.placeLabel,
      halo: palette.ground,
      light: false,
    },
    true,
  );
}

const GLYPHS = "https://tiles.openfreemap.org/fonts/{fontstack}/{range}.pbf";
const fetched = new Map<string, Promise<StyleSpecification>>();

function openFreeMap(name: string) {
  let pending = fetched.get(name);
  if (!pending) {
    pending = fetch(`https://tiles.openfreemap.org/styles/${name}`)
      .then((response) => {
        if (!response.ok) throw new Error("Map style unavailable");
        return response.json() as Promise<StyleSpecification>;
      })
      .catch((error: unknown) => {
        fetched.delete(name);
        throw error;
      });
    fetched.set(name, pending);
  }
  return pending;
}

export async function loadCampusStyle(theme: Theme, basemap: Basemap) {
  if (basemap === "campus" || basemap === "auto")
    return retint(await openFreeMap("dark"), theme);
  const light = isLightBasemap(basemap);
  const ink: Overlay = light
    ? { lamp: "#ffa514", label: "#3b4b51", halo: "#ffffff", light }
    : { lamp: "#ffd36e", label: "#c3ccd4", halo: "#10161c", light };
  // OpenStreetMap's own map already names buildings, so skip ours there.
  if (basemap === "osm")
    return overlay(
      structuredClone(basemapStyle("openstreetmap") as StyleSpecification),
      ink,
      false,
    );
  return overlay(structuredClone(await openFreeMap(basemap)), ink, true);
}

// Event places carry their own labels, so the reference layer skips them.
export function campusLabelFilter(codes: string[]): FilterSpecification {
  return ["!", ["in", ["get", "code"], ["literal", codes]]];
}
