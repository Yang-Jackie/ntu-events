"use client";

import type {
  GeoJSONSource,
  MapGeoJSONFeature,
  Map as MapLibreMap,
  PaddingOptions,
} from "maplibre-gl";
import { useEffect, useRef, useState } from "react";
import { createPortal } from "react-dom";

import { MAPLIBRE_WORKER_URL } from "@/lib/map-config";

import { campusLabelFilter, isLightBasemap, loadCampusStyle } from "./basemap";
import { useTheme } from "./theme";
import { PLACES, type Place } from "./data";
import styles from "./prototype.module.css";

export type MarkerTone = "lamp" | "soon" | "moon" | "past";
export type PlaceMarker = {
  place: Place;
  count: number;
  live: number;
  tone: MarkerTone;
};

type Props = {
  markers: PlaceMarker[];
  selected: string | null;
  hovered: string | null;
  focus: { code: string | null; nonce: number };
  padding: PaddingOptions;
  forceUnavailable: boolean;
  onSelect: (code: string) => void;
  onHover: (code: string | null) => void;
};

type Ring = number[][];

function inRing([x = 0, y = 0]: number[], ring: Ring) {
  let inside = false;
  for (let i = 0, j = ring.length - 1; i < ring.length; j = i++) {
    const [xi = 0, yi = 0] = ring[i]!;
    const [xj = 0, yj = 0] = ring[j]!;
    if (yi > y !== yj > y && x < ((xj - xi) * (y - yi)) / (yj - yi) + xi)
      inside = !inside;
  }
  return inside;
}

// Basemap tiles merge nearby buildings into one multi-part feature, so keep
// only the polygon that actually contains the place's reviewed point.
function partContaining(
  geometry: MapGeoJSONFeature["geometry"],
  place: Place,
): MapGeoJSONFeature["geometry"] | null {
  const point = [place.longitude, place.latitude];
  const polygons: Ring[][] =
    geometry.type === "Polygon"
      ? [geometry.coordinates]
      : geometry.type === "MultiPolygon"
        ? geometry.coordinates
        : [];
  const match = polygons.find(
    (rings) =>
      inRing(point, rings[0] ?? []) &&
      !rings.slice(1).some((hole) => inRing(point, hole)),
  );
  return match ? { type: "Polygon", coordinates: match } : null;
}

// Pin geometry: the tip marks the reviewed point; the count sits in the head.
const PIN_WIDTH = 26;
const PIN_HEIGHT = 34;
export const PIN_PATH =
  "M13 33.2c-.4-.5-11-11.7-11-20.2a11 11 0 0 1 22 0c0 8.5-10.6 19.7-11 20.2Z";

// Lit building shapes are paused for now; set this to true to bring them back.
const LIGHT_UP_BUILDINGS = false;

function MarkerButton({
  marker,
  selected,
  hovered,
  onSelect,
  onHover,
}: {
  marker: PlaceMarker;
  selected: boolean;
  hovered: boolean;
  onSelect: () => void;
  onHover: (on: boolean) => void;
}) {
  const { place, count, live, tone } = marker;
  const detail = live
    ? `, ${live} on now`
    : tone === "soon"
      ? ", starting soon"
      : "";
  return (
    <button
      type="button"
      className={styles.marker}
      data-tone={tone}
      data-selected={selected || undefined}
      data-hovered={hovered || undefined}
      aria-pressed={selected}
      aria-label={`${place.shortName}: ${count} ${count === 1 ? "event" : "events"}${detail}`}
      onClick={onSelect}
      onMouseEnter={() => onHover(true)}
      onMouseLeave={() => onHover(false)}
      onFocus={() => onHover(true)}
      onBlur={() => onHover(false)}
    >
      <span className={styles.markerPin} aria-hidden="true">
        <svg viewBox="0 0 26 34">
          <path d={PIN_PATH} />
        </svg>
        <span>{count}</span>
      </span>
      <span className={styles.markerLabel} aria-hidden="true">
        {place.shortName}
      </span>
    </button>
  );
}

export function NightMap({
  markers,
  selected,
  hovered,
  focus,
  padding,
  forceUnavailable,
  onSelect,
  onHover,
}: Props) {
  const { theme, basemap } = useTheme();
  const containerRef = useRef<HTMLDivElement>(null);
  const mapRef = useRef<MapLibreMap | null>(null);
  const layoutRef = useRef<() => void>(() => {});
  const syncRef = useRef<() => void>(() => {});
  const lightBuildingsRef = useRef<() => void>(() => {});
  const markersRef = useRef(markers);
  const paddingRef = useRef(padding);
  const [hosts, setHosts] = useState<Map<string, HTMLDivElement>>(new Map());
  const [status, setStatus] = useState<"loading" | "ready" | "unavailable">(
    "loading",
  );
  const [attempt, setAttempt] = useState(0);
  const visible = new Set(markers.map((marker) => marker.place.code));

  useEffect(() => {
    if (forceUnavailable) return;
    let cancelled = false;
    const created = new Map<string, HTMLDivElement>();
    let map: MapLibreMap | null = null;

    async function start() {
      try {
        const maplibre = await import("maplibre-gl");
        const style = await loadCampusStyle(theme, basemap);
        if (cancelled || !containerRef.current) return;
        maplibre.setWorkerUrl(MAPLIBRE_WORKER_URL);
        map = new maplibre.Map({
          container: containerRef.current,
          style,
          center: [103.6835, 1.3468],
          zoom: 15.6,
          minZoom: 14,
          maxZoom: 19,
          dragRotate: false,
          pitchWithRotate: false,
          attributionControl: { compact: true },
        });
        mapRef.current = map;
        map.touchZoomRotate.disableRotation();
        map.addControl(
          new maplibre.NavigationControl({ showCompass: false }),
          "bottom-right",
        );
        const campus = new maplibre.LngLatBounds();
        PLACES.forEach((place) =>
          campus.extend([place.longitude, place.latitude]),
        );
        const showCampus = (duration = 0) =>
          map?.fitBounds(campus, {
            padding:
              (containerRef.current?.clientWidth ?? 0) > 600
                ? { top: 64, right: 150, bottom: 64, left: 40 }
                : { top: 24, right: 72, bottom: 16, left: 16 },
            maxZoom: 17,
            duration,
          });
        map.addControl(
          {
            onAdd() {
              const group = document.createElement("div");
              group.className = "maplibregl-ctrl maplibregl-ctrl-group";
              const button = document.createElement("button");
              button.type = "button";
              button.className = styles.campusButton ?? "";
              button.title = "Show the whole campus";
              button.setAttribute("aria-label", "Show the whole campus");
              button.innerHTML =
                '<svg viewBox="0 0 20 20" aria-hidden="true"><path d="M3 7V3h4M13 3h4v4M17 13v4h-4M7 17H3v-4" fill="none" stroke="currentColor" stroke-width="1.6" stroke-linecap="round"/></svg>';
              button.addEventListener("click", () => showCampus(400));
              group.append(button);
              return group;
            },
            onRemove() {},
          },
          "bottom-right",
        );
        map.setPadding(paddingRef.current);
        showCampus();

        for (const place of PLACES) {
          const host = document.createElement("div");
          host.className = styles.markerHost ?? "";
          new maplibre.Marker({
            element: host,
            anchor: "bottom-left",
            offset: [-PIN_WIDTH / 2, 0],
          })
            .setLngLat([place.longitude, place.latitude])
            .addTo(map);
          created.set(place.code, host);
        }
        setHosts(new Map(created));

        // Hide place names that would collide, keeping the dots visible.
        layoutRef.current = () => {
          if (!map) return;
          const placed: DOMRect[] = [];
          const entries = [...created.entries()]
            .filter(([, host]) => host.dataset.visible === "true")
            .sort(
              ([, left], [, right]) =>
                Number(right.dataset.priority) - Number(left.dataset.priority),
            );
          for (const [code] of entries) {
            const place = PLACES.find((item) => item.code === code);
            if (!place) continue;
            const point = map.project([place.longitude, place.latitude]);
            placed.push(
              new DOMRect(
                point.x - PIN_WIDTH / 2,
                point.y - PIN_HEIGHT,
                PIN_WIDTH,
                PIN_HEIGHT,
              ),
            );
          }
          const overlaps = (rect: DOMRect) =>
            placed.some(
              (other) =>
                rect.left < other.right &&
                rect.right > other.left &&
                rect.top < other.bottom &&
                rect.bottom > other.top,
            );
          for (const [code, host] of entries) {
            const place = PLACES.find((item) => item.code === code);
            const label = host.querySelector<HTMLElement>(
              `.${styles.markerLabel}`,
            );
            if (!place || !label) continue;
            const measured = label.getBoundingClientRect().width;
            if (measured && !host.dataset.labelWidth)
              host.dataset.labelWidth = String(measured);
            const width =
              Number(host.dataset.labelWidth) ||
              measured ||
              place.shortName.length * 7.5;
            const point = map.project([place.longitude, place.latitude]);
            const rect = new DOMRect(
              point.x + PIN_WIDTH / 2 + 3,
              point.y - PIN_HEIGHT + 2,
              width + 4,
              22,
            );
            const inside = rect.right < map.getContainer().clientWidth - 8;
            const fits =
              host.dataset.force === "true" || (inside && !overlaps(rect));
            host.dataset.compact = String(!fits);
            if (fits) placed.push(rect);
          }
        };
        // Find the building shape under each lit place in the rendered map.
        // Outdoor places have none and keep only their marker.
        const shapes = new Map<string, MapGeoJSONFeature["geometry"]>();
        let shown = "";
        lightBuildingsRef.current = () => {
          if (!LIGHT_UP_BUILDINGS || !map?.isStyleLoaded()) return;
          const features: {
            type: "Feature";
            properties: { tone: string };
            geometry: MapGeoJSONFeature["geometry"];
          }[] = [];
          const lit: string[] = [];
          for (const marker of markersRef.current) {
            if (marker.tone !== "lamp" && marker.tone !== "soon") continue;
            const { place } = marker;
            if (!shapes.get(place.code)) {
              const point = map.project([place.longitude, place.latitude]);
              const inside =
                point.x >= 0 &&
                point.y >= 0 &&
                point.x <= map.getContainer().clientWidth &&
                point.y <= map.getContainer().clientHeight;
              if (inside) {
                const hit = map
                  .queryRenderedFeatures(point)
                  .find(
                    (feature) =>
                      feature.sourceLayer === "building" &&
                      feature.geometry.type !== "Point",
                  );
                const shape = hit && partContaining(hit.geometry, place);
                if (shape) shapes.set(place.code, shape);
              }
            }
            const geometry = shapes.get(place.code);
            if (geometry) lit.push(`${place.code}:${marker.tone}`);
            if (geometry)
              features.push({
                type: "Feature",
                properties: { tone: marker.tone },
                geometry,
              });
          }
          // Updating the source re-renders the map; skip it when unchanged so
          // the idle handler can't feed itself.
          const key = lit.join("|");
          if (key === shown) return;
          shown = key;
          map
            .getSource<GeoJSONSource>("lit-buildings")
            ?.setData({ type: "FeatureCollection", features });
        };
        map.on("idle", () => lightBuildingsRef.current());

        let frame = 0;
        map.on("move", () => {
          cancelAnimationFrame(frame);
          frame = requestAnimationFrame(() => layoutRef.current());
        });
        map.on("load", () => {
          if (cancelled) return;
          setStatus("ready");
          layoutRef.current();
          syncRef.current();
        });
        map.on("error", () => {
          if (!cancelled && !map?.isStyleLoaded()) setStatus("unavailable");
        });
      } catch {
        if (!cancelled) setStatus("unavailable");
      }
    }
    void start();
    return () => {
      cancelled = true;
      map?.remove();
      mapRef.current = null;
      setHosts(new Map());
      setStatus("loading");
    };
  }, [attempt, forceUnavailable, theme, basemap]);

  // Marker hosts outlive React renders; keep their data attributes current.
  useEffect(() => {
    hosts.forEach((host, code) => {
      const marker = markers.find((item) => item.place.code === code);
      host.dataset.visible = String(!!marker);
      host.dataset.force = String(code === selected || code === hovered);
      const rank = { lamp: 4, soon: 3, moon: 2, past: 1 };
      host.dataset.priority = String(
        (code === selected ? 100 : 0) +
          (marker ? rank[marker.tone] * 10 + marker.count : 0),
      );
    });
    layoutRef.current();
    markersRef.current = markers;
    // Light pools under lit places; reference labels skip event places.
    syncRef.current = () => {
      const map = mapRef.current;
      if (!map?.isStyleLoaded()) return;
      lightBuildingsRef.current();
      map.getSource<GeoJSONSource>("lit")?.setData({
        type: "FeatureCollection",
        features: markers
          .filter((marker) => marker.tone === "lamp" || marker.tone === "soon")
          .map((marker) => ({
            type: "Feature",
            properties: { tone: marker.tone },
            geometry: {
              type: "Point",
              coordinates: [marker.place.longitude, marker.place.latitude],
            },
          })),
      });
      if (map.getLayer("campus-labels"))
        map.setFilter(
          "campus-labels",
          campusLabelFilter(markers.map((marker) => marker.place.code)),
        );
    };
    syncRef.current();
  }, [hosts, markers, selected, hovered]);

  useEffect(() => {
    paddingRef.current = padding;
    mapRef.current?.easeTo({
      padding,
      duration: window.matchMedia("(prefers-reduced-motion: reduce)").matches
        ? 0
        : 250,
    });
  }, [padding]);

  useEffect(() => {
    const map = mapRef.current;
    const place = PLACES.find((item) => item.code === focus.code);
    if (!map || !place) return;
    map.easeTo({
      center: [place.longitude, place.latitude],
      zoom: Math.max(map.getZoom(), Math.min(16.4, map.getZoom() + 1.25)),
      padding: paddingRef.current,
      duration: window.matchMedia("(prefers-reduced-motion: reduce)").matches
        ? 0
        : 450,
    });
  }, [focus]);

  const unavailable = forceUnavailable || status === "unavailable";
  return (
    <div
      className={styles.mapFrame}
      data-basemap={isLightBasemap(basemap) ? "light" : "dark"}
    >
      <div
        ref={containerRef}
        className={styles.mapCanvas}
        role="region"
        aria-label="Campus map of event places"
      />
      {[...hosts.entries()].map(([code, host]) => {
        const marker = markers.find((item) => item.place.code === code);
        return (
          marker &&
          visible.has(code) &&
          createPortal(
            <MarkerButton
              marker={marker}
              selected={selected === code}
              hovered={hovered === code}
              onSelect={() => onSelect(code)}
              onHover={(on) => onHover(on ? code : null)}
            />,
            host,
            code,
          )
        );
      })}
      {(unavailable || status === "loading") && (
        <div className={styles.mapStatus} role="status">
          {unavailable ? (
            <>
              <strong>The map couldn&apos;t load.</strong>
              <span>Every event is still in the list.</span>
              <button
                type="button"
                onClick={() => {
                  setStatus("loading");
                  setAttempt((value) => value + 1);
                }}
                disabled={forceUnavailable}
              >
                Try the map again
              </button>
            </>
          ) : (
            <span>Loading the campus map</span>
          )}
        </div>
      )}
    </div>
  );
}
