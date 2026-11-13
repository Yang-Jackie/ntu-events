"use client";

import type { Map as MapLibreMap, Marker } from "maplibre-gl";
import { useEffect, useRef, useState } from "react";

import { MAPLIBRE_WORKER_URL } from "@/lib/map-config";

import { campusLabelFilter, isLightBasemap, loadCampusStyle } from "./basemap";
import type { Place } from "./data";
import { PIN_PATH, type MarkerTone } from "./night-map";
import styles from "./prototype.module.css";
import { useTheme } from "./theme";

// A still, non-interactive locator for the details panel: the place sits at
// the centre with the surrounding campus labelled around it.
export function MiniMap({ place, tone }: { place: Place; tone: MarkerTone }) {
  const { theme, basemap } = useTheme();
  const containerRef = useRef<HTMLDivElement>(null);
  const mapRef = useRef<MapLibreMap | null>(null);
  const markerRef = useRef<Marker | null>(null);
  const initial = useRef({ place, tone });
  const [failed, setFailed] = useState(false);

  useEffect(() => {
    let cancelled = false;
    let map: MapLibreMap | null = null;
    (async () => {
      try {
        const maplibre = await import("maplibre-gl");
        const style = await loadCampusStyle(theme, basemap);
        if (cancelled || !containerRef.current) return;
        const { place: start, tone: startTone } = initial.current;
        maplibre.setWorkerUrl(MAPLIBRE_WORKER_URL);
        map = new maplibre.Map({
          container: containerRef.current,
          style,
          center: [start.longitude, start.latitude],
          zoom: 16.2,
          interactive: false,
          attributionControl: false,
        });
        map.on(
          "load",
          () =>
            map?.getLayer("campus-labels") &&
            map.setFilter(
              "campus-labels",
              campusLabelFilter([initial.current.place.code]),
            ),
        );
        mapRef.current = map;
        const element = document.createElement("span");
        element.className = styles.miniMarker ?? "";
        element.dataset.tone = startTone;
        element.innerHTML = `<svg viewBox="0 0 26 34" aria-hidden="true"><path d="${PIN_PATH}"/></svg><span></span>`;
        element.querySelector("span")!.textContent = start.shortName;
        markerRef.current = new maplibre.Marker({
          element,
          anchor: "bottom-left",
          offset: [-11, 0],
        })
          .setLngLat([start.longitude, start.latitude])
          .addTo(map);
      } catch {
        if (!cancelled) setFailed(true);
      }
    })();
    return () => {
      cancelled = true;
      map?.remove();
      mapRef.current = null;
      markerRef.current = null;
    };
  }, [theme, basemap]);

  useEffect(() => {
    initial.current = { place, tone };
    const center: [number, number] = [place.longitude, place.latitude];
    mapRef.current?.jumpTo({ center });
    markerRef.current?.setLngLat(center);
    const element = markerRef.current?.getElement();
    if (element) {
      element.dataset.tone = tone;
      const name = element.querySelector("span");
      if (name) name.textContent = place.shortName;
    }
    if (mapRef.current?.getLayer("campus-labels"))
      mapRef.current.setFilter(
        "campus-labels",
        campusLabelFilter([place.code]),
      );
  }, [place, tone]);

  return (
    <>
      <div
        className={styles.miniMap}
        data-basemap={isLightBasemap(basemap) ? "light" : "dark"}
      >
        <div
          ref={containerRef}
          className={styles.mapCanvas}
          role="img"
          aria-label={`Map showing ${place.name} on campus`}
        />
        {failed && <p>The map couldn&apos;t load.</p>}
      </div>
      <p className={styles.miniCredit}>
        OpenFreeMap © OpenMapTiles, data © OpenStreetMap contributors
      </p>
    </>
  );
}
