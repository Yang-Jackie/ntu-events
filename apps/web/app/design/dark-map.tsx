"use client";

import type {
  Map as MapLibreMap,
  Marker as MapLibreMarker,
  StyleSpecification,
} from "maplibre-gl";
import { useEffect, useRef, useState } from "react";

import { MAPLIBRE_WORKER_URL } from "@/lib/map-config";

import { SAMPLE_PLACES, type SampleEvent } from "./sample-events";
import styles from "./dark.module.css";

type Props = {
  events: SampleEvent[];
  area: string;
  activePlace: string | null;
  presentation: "explore" | "week";
  expanded: boolean;
  onPlaceSelect: (place: string) => void;
};

export function DarkCampusMap(props: Props) {
  const containerRef = useRef<HTMLDivElement>(null);
  const mapRef = useRef<MapLibreMap | null>(null);
  const latestRef = useRef(props);
  const syncRef = useRef<(() => void) | null>(null);
  const [status, setStatus] = useState<"loading" | "ready" | "unavailable">(
    "loading",
  );
  const [retry, setRetry] = useState(0);

  useEffect(() => {
    let cancelled = false;
    let observer: ResizeObserver | undefined;
    const markers = new Map<
      string,
      {
        marker: MapLibreMarker;
        button: HTMLButtonElement;
        number: HTMLSpanElement;
      }
    >();
    let starting = false;
    const controller = new AbortController();

    async function initialize() {
      try {
        const maplibre = await import("maplibre-gl");
        if (cancelled || !containerRef.current) return;
        setStatus("loading");
        const response = await fetch(
          "https://tiles.openfreemap.org/styles/dark",
          { signal: controller.signal },
        );
        if (!response.ok) throw new Error("Map style unavailable");
        const style = (await response.json()) as StyleSpecification;
        // Keep the provider's geometry and attribution; give campus features
        // enough contrast to read beside the event markers.
        for (const layer of style.layers) {
          if (layer.type === "background")
            layer.paint = { ...layer.paint, "background-color": "#252e35" };
          if (layer.type === "fill") {
            if (layer.id === "building")
              layer.paint = {
                ...layer.paint,
                "fill-color": "#37454d",
                "fill-outline-color": "#4b5861",
              };
            else if (/landcover|park/.test(layer.id)) {
              layer.paint = { ...layer.paint, "fill-color": "#2c4037" };
              delete layer.paint["fill-pattern"];
            } else if (/landuse/.test(layer.id))
              layer.paint = { ...layer.paint, "fill-color": "#303c40" };
            else if (layer.id === "water")
              layer.paint = { ...layer.paint, "fill-color": "#203c4b" };
          }
          if (layer.type === "line" && /highway|road/.test(layer.id))
            layer.paint = {
              ...layer.paint,
              "line-color": /casing/.test(layer.id)
                ? "#202a31"
                : /motorway|major|primary|trunk/.test(layer.id)
                  ? "#64737e"
                  : "#45535a",
              ...(/path|pedestrian|footway|steps/.test(layer.id)
                ? { "line-opacity": 0.45 }
                : {}),
            };
          if (layer.type === "symbol")
            layer.paint = {
              ...layer.paint,
              "text-color": "#c1cccf",
              "text-halo-color": "#252e35",
              "text-halo-width": 1.5,
            };
        }
        if (cancelled || !containerRef.current) return;
        maplibre.setWorkerUrl(MAPLIBRE_WORKER_URL);
        const map = new maplibre.Map({
          container: containerRef.current,
          style,
          center: [103.684, 1.346],
          zoom: 15.5,
          minZoom: 13,
          maxZoom: 19,
          dragRotate: false,
          pitchWithRotate: false,
          fadeDuration: 0,
          attributionControl: { compact: true },
        });
        mapRef.current = map;
        map.touchZoomRotate.disableRotation();
        map.addControl(
          new maplibre.NavigationControl({ showCompass: false }),
          "bottom-right",
        );

        function padding() {
          const wide = (containerRef.current?.clientWidth ?? 0) > 760;
          if (latestRef.current.presentation === "week")
            return { top: 55, right: 45, bottom: 55, left: 45 };
          return wide
            ? { top: 80, right: 100, bottom: 85, left: 420 }
            : {
                top: 105,
                right: 38,
                bottom: latestRef.current.expanded
                  ? Math.min(
                      (containerRef.current?.clientHeight ?? 742) * 0.56,
                      430,
                    ) + 55
                  : 285,
                left: 38,
              };
        }

        function showCampus() {
          // Selected places use camera padding for the event panel. Reset it
          // before fitting bounds so it isn't counted a second time.
          map.setPadding({ top: 0, right: 0, bottom: 0, left: 0 });
          const bounds = new maplibre.LngLatBounds();
          SAMPLE_PLACES.forEach((place) =>
            bounds.extend([place.longitude, place.latitude]),
          );
          map.fitBounds(bounds, {
            padding: padding(),
            maxZoom: 17,
            duration: 0,
          });
        }

        const campusControl = {
          onAdd() {
            const group = document.createElement("div");
            group.className = `maplibregl-ctrl ${styles.campusControl}`;
            const button = document.createElement("button");
            button.type = "button";
            button.textContent = "↖";
            button.title = "Show whole campus";
            button.setAttribute("aria-label", "Show whole campus");
            button.addEventListener("click", (event) => {
              event.stopPropagation();
              showCampus();
            });
            group.append(button);
            return group;
          },
          onRemove() {},
        };
        map.addControl(campusControl, "bottom-right");

        let focusedPlace: string | null = null;
        syncRef.current = () => {
          const current = latestRef.current;
          SAMPLE_PLACES.forEach((place) => {
            const count = current.events.filter(
              (event) => event.place === place.name,
            ).length;
            if (!count) {
              markers.get(place.name)?.marker.remove();
              markers.delete(place.name);
              return;
            }
            const previous = markers.get(place.name);
            if (previous) {
              const active =
                current.area === place.name ||
                current.activePlace === place.name;
              previous.button.className = `${styles.placeMarker} ${active ? styles.activeMarker : ""}`;
              previous.button.setAttribute(
                "aria-label",
                `${place.name}, ${count} ${count === 1 ? "event" : "events"}`,
              );
              previous.button.setAttribute(
                "aria-pressed",
                String(current.area === place.name),
              );
              previous.number.textContent = String(count);
              return;
            }
            const button = document.createElement("button");
            const active =
              current.area === place.name || current.activePlace === place.name;
            button.className = `${styles.placeMarker} ${active ? styles.activeMarker : ""}`;
            button.type = "button";
            button.setAttribute(
              "aria-label",
              `${place.name}, ${count} ${count === 1 ? "event" : "events"}`,
            );
            button.setAttribute(
              "aria-pressed",
              String(current.area === place.name),
            );
            const number = document.createElement("span");
            number.textContent = String(count);
            const label = document.createElement("strong");
            label.textContent = place.name;
            button.append(number, label);
            button.addEventListener("click", () =>
              latestRef.current.onPlaceSelect(place.name),
            );
            const marker = new maplibre.Marker({
              element: button,
              anchor: "center",
            })
              .setLngLat([place.longitude, place.latitude])
              .addTo(map);
            markers.set(place.name, { marker, button, number });
          });
          const focus = current.activePlace;
          if (focus && focus !== focusedPlace) {
            const point = SAMPLE_PLACES.find((place) => place.name === focus);
            if (point)
              map.easeTo({
                center: [point.longitude, point.latitude],
                padding: padding(),
                duration: window.matchMedia("(prefers-reduced-motion: reduce)")
                  .matches
                  ? 0
                  : 350,
              });
          }
          focusedPlace = focus;
        };
        map.on("load", () => {
          if (cancelled) return;
          setStatus("ready");
        });
        map.on("error", () => {
          if (!cancelled && !map.isStyleLoaded()) setStatus("unavailable");
        });
        showCampus();
        syncRef.current();
      } catch {
        if (!cancelled) setStatus("unavailable");
      }
    }
    const container = containerRef.current;
    if (container) {
      const resize = () => {
        if (mapRef.current) mapRef.current.resize();
        else if (
          !starting &&
          container.clientWidth > 0 &&
          container.clientHeight > 0
        ) {
          starting = true;
          void initialize();
        }
      };
      observer = new ResizeObserver(resize);
      observer.observe(container);
      resize();
    }
    return () => {
      cancelled = true;
      controller.abort();
      observer?.disconnect();
      markers.forEach(({ marker }) => marker.remove());
      syncRef.current = null;
      mapRef.current?.remove();
      mapRef.current = null;
    };
  }, [retry]);

  useEffect(() => {
    latestRef.current = props;
    syncRef.current?.();
  }, [props]);

  return (
    <div className={styles.mapFrame}>
      <div
        ref={containerRef}
        className={styles.mapCanvas}
        aria-label="Interactive campus event map"
      />
      {status !== "ready" && (
        <div className={styles.mapStatus} role="status">
          {status === "loading" ? (
            "Loading campus map…"
          ) : (
            <>
              <strong>The map is unavailable.</strong>
              <span>You can still browse the events.</span>
              <button onClick={() => setRetry((value) => value + 1)}>
                Retry map
              </button>
            </>
          )}
        </div>
      )}
      <span className={styles.mapSample}>
        Fictional events · building locations
      </span>
    </div>
  );
}
