import React, { useEffect, useRef, useState } from "react";
import maplibregl, {
  Map as MapGL,
  GeoJSONSource,
  LngLatBounds,
} from "maplibre-gl";
import {
  Layers,
  Maximize,
  Minus,
  Plus,
  Navigation2,
  MapPinned,
} from "lucide-react";
import { Row, api, message } from "./api";
import "maplibre-gl/dist/maplibre-gl.css";

const colors: Row = {
  habitation: "#097a77",
  road: "#5982a1",
  building: "#7159a6",
  asset: "#7159a6",
  work: "#d17915",
  screen: "#ce7611",
};
const bounds = (fs: any[]) => {
  const box = new LngLatBounds();
  function visit(p: any) {
    if (typeof p[0] === "number") box.extend([p[0], p[1]]);
    else p.forEach(visit);
  }
  fs.forEach((f) => visit(f.geometry.coordinates));
  return box;
};
const fc = (features: any[]) => ({
  type: "FeatureCollection" as const,
  features,
});
export function AtlasMap({
  rows,
  selected,
  pick,
  user,
  refresh,
  area,
}: {
  rows: Row[];
  selected: string;
  pick: (id: string) => void;
  user: Row;
  refresh: number;
  area: (s: string) => void;
}) {
  const host = useRef<HTMLDivElement>(null),
    map = useRef<MapGL | null>(null);
  const [data, setData] = useState<any[]>([]),
    [ready, setReady] = useState(false),
    [failed, setFailed] = useState(false),
    [layers, setLayers] = useState(false);
  const [labels, setLabels] = useState(true),
    [context, setContext] = useState(true);
  const filtered = useRef<any[]>([]),
    callback = useRef(pick),
    areaFn = useRef(area);
  callback.current = pick;
  areaFn.current = area;
  function fit(fs = filtered.current) {
    const box = bounds(fs);
    if (!box.isEmpty())
      map.current?.fitBounds(box, {
        padding: { left: 42, right: 42, top: 55, bottom: 65 },
        maxZoom: 16,
        duration: 500,
      });
  }
  useEffect(() => {
    api("geometry")
      .then((d) => setData(d.features))
      .catch(message);
  }, [refresh]);
  useEffect(() => {
    const container = host.current!;
    let m: MapGL;
    try {
      m = new maplibregl.Map({
        container,
        attributionControl: false,
        style: {
          version: 8,
          sources: {},
          layers: [
            {
              id: "base",
              type: "background",
              paint: { "background-color": "#e8f0eb" },
            },
          ],
        },
        maxZoom: 19,
        renderWorldCopies: false,
      });
    } catch {
      setFailed(true);
      return;
    }
    map.current = m;
    const observer = new ResizeObserver(() => m.resize());
    observer.observe(container);
    const bubbles = new Map<string, maplibregl.Marker>();
    m.on("load", () => {
      if (
        user.basemap &&
        user.attribution &&
        user.basemap.startsWith("https://")
      ) {
        m.addSource("tiles", {
          type: "raster",
          tiles: [user.basemap],
          tileSize: 256,
        });
        m.addLayer({
          id: "tiles",
          type: "raster",
          source: "tiles",
          paint: { "raster-opacity": 0.66 },
        });
      }
      for (const id of ["context", "routes", "points", "focus"]) {
        m.addSource(id, {
          type: "geojson",
          data: fc([]),
          ...(id === "points"
            ? { cluster: true, clusterRadius: 38, clusterMaxZoom: 13 }
            : {}),
        });
      }
      m.addLayer({
        id: "context",
        source: "context",
        type: "line",
        paint: { "line-color": "#b5c9bf", "line-width": 1.6 },
      });
      m.addLayer({
        id: "area",
        type: "fill",
        source: "routes",
        filter: ["==", ["geometry-type"], "Polygon"],
        paint: { "fill-color": "#7656aa", "fill-opacity": 0.25 },
      });
      m.addLayer({
        id: "routes",
        source: "routes",
        type: "line",
        paint: {
          "line-color": [
            "case",
            ["==", ["get", "kind"], "work"],
            colors.work,
            colors.road,
          ],
          "line-opacity": 0.85,
          "line-width": ["interpolate", ["linear"], ["zoom"], 7, 1, 16, 5],
        },
      });
      m.addLayer({
        id: "points",
        type: "circle",
        source: "points",
        filter: ["!", ["has", "point_count"]],
        paint: {
          "circle-color": ["get", "color"],
          "circle-radius": ["interpolate", ["linear"], ["zoom"], 8, 4, 15, 8],
          "circle-stroke-width": 1.7,
          "circle-stroke-color": "white",
        },
      });
      m.addLayer({
        id: "focus",
        type: "circle",
        source: "focus",
        filter: ["==", ["geometry-type"], "Point"],
        paint: {
          "circle-color": "#ffab35",
          "circle-radius": 10,
          "circle-stroke-width": 4,
          "circle-stroke-color": "#123f40",
        },
      });
      m.addLayer({
        id: "trace",
        type: "line",
        source: "focus",
        paint: { "line-color": "#e58b17", "line-width": 6 },
      });
      m.on("click", (e) => {
        const { x, y } = e.point;
        const hit = m.queryRenderedFeatures(
          [
            [x - 6, y - 6],
            [x + 6, y + 6],
          ],
          { layers: ["points", "routes", "area"] },
        )[0];
        if (hit) callback.current(hit.properties.id);
      });
      m.on("mousemove", (e) => {
        m.getCanvas().style.cursor = m.queryRenderedFeatures(e.point, {
          layers: ["points", "routes", "area"],
        }).length
          ? "pointer"
          : "grab";
      });
      m.on("render", () => {
        if (!m.isSourceLoaded("points")) return;
        const active = new Set<string>();
        for (const f of m.querySourceFeatures("points", {
          filter: ["has", "point_count"],
        })) {
          if (f.geometry.type !== "Point") continue;
          const p = f.properties,
            xy = f.geometry.coordinates as [number, number],
            key = p.cluster_id + "-" + p.point_count + "-" + xy;
          if (!m.getBounds().contains(xy)) continue;
          active.add(key);
          if (bubbles.has(key)) continue;
          const b = document.createElement("button");
          b.className = "bubble " + (p.point_count >= 100 ? "big" : "");
          b.textContent = String(p.point_count);
          b.title = "Zoom to " + p.point_count + " records";
          b.onclick = async (e) => {
            e.stopPropagation();
            m.easeTo({
              center: xy,
              zoom: await (
                m.getSource("points") as GeoJSONSource
              ).getClusterExpansionZoom(p.cluster_id),
            });
          };
          bubbles.set(
            key,
            new maplibregl.Marker({ element: b }).setLngLat(xy).addTo(m),
          );
        }
        bubbles.forEach((v, k) => {
          if (!active.has(k)) {
            v.remove();
            bubbles.delete(k);
          }
        });
        // Place locality labels clear of the interactive clusters.
        const occupied = Array.from(bubbles.values(), (v) =>
          v.getElement().getBoundingClientRect(),
        );
        container.querySelectorAll<HTMLElement>(".place").forEach((el) => {
          el.style.translate = "0px";
          const box = el.getBoundingClientRect();
          el.style.visibility = "hidden";
          for (const dy of [0, -25, 44, 69, -48]) {
            const candidate = new DOMRect(
              box.x,
              box.y + dy,
              box.width,
              box.height,
            );
            if (
              occupied.some(
                (a) =>
                  a.left < candidate.right + 3 &&
                  a.right > candidate.left - 3 &&
                  a.top < candidate.bottom + 3 &&
                  a.bottom > candidate.top - 3,
              )
            )
              continue;
            el.style.translate = "0px " + dy + "px";
            el.style.visibility = "visible";
            occupied.push(candidate);
            break;
          }
        });
      });
      setReady(true);
    });
    return () => {
      observer.disconnect();
      m.remove();
      map.current = null;
    };
  }, []);
  useEffect(() => {
    const m = map.current;
    const lookup = new Map(rows.map((r) => [r.id, r]));
    const fs = data
      .filter((f) => lookup.has(f.properties.id))
      .map((f) => ({
        ...f,
        properties: {
          ...f.properties,
          color:
            colors[
              lookup.get(f.properties.id)?.screen ? "screen" : f.properties.kind
            ] || colors.asset,
        },
      }));
    filtered.current = fs;
    if (!m || !ready) return;
    const source = (s: string, f: any[]) =>
      (m.getSource(s) as GeoJSONSource).setData(fc(f));
    source(
      "routes",
      fs.filter((f) => f.geometry.type !== "Point"),
    );
    source(
      "points",
      fs.filter((f) => f.geometry.type === "Point"),
    );
    if (!selected) fit(fs.length ? fs : data);
  }, [rows, data, ready]);
  useEffect(() => {
    const m = map.current;
    if (!ready || !m) return;
    (m.getSource("context") as GeoJSONSource).setData(
      fc(context ? data.filter((f) => f.properties.kind === "road") : []),
    );
    const tags: maplibregl.Marker[] = [];
    if (labels) {
      const groups: Record<string, any[]> = {};
      data
        .filter((f) => f.properties.kind === "habitation")
        .forEach((f) => (groups[f.properties.mandal] ??= []).push(f));
      for (const [mandal, features] of Object.entries(groups)) {
        const b = document.createElement("button");
        b.className = "place";
        b.textContent = mandal;
        b.onclick = () => areaFn.current(mandal);
        tags.push(
          new maplibregl.Marker({
            element: b,
            anchor: "bottom",
            offset: [0, -19],
          })
            .setLngLat(bounds(features).getCenter())
            .addTo(m),
        );
      }
    }
    return () => tags.forEach((t) => t.remove());
  }, [labels, context, data, ready]);
  useEffect(() => {
    const m = map.current;
    if (!ready || !m) return;
    const fs = data.filter((f) => f.properties.id === selected);
    (m.getSource("focus") as GeoJSONSource).setData(fc(fs));
    if (fs.length) {
      const t = setTimeout(() => {
        m.resize();
        fit(fs);
      }, 100);
      return () => clearTimeout(t);
    }
  }, [selected, data, ready]);
  return (
    <main className="map">
      <div ref={host} className="canvas" />
      {failed ? (
        <div className="maperror">
          Enable WebGL to view the map. The register is available.
        </div>
      ) : (
        <>
          <div className="tools">
            <button title="Fit results" onClick={() => fit()}>
              <Maximize />
            </button>
            <button title="Zoom in" onClick={() => map.current?.zoomIn()}>
              <Plus />
            </button>
            <button title="Zoom out" onClick={() => map.current?.zoomOut()}>
              <Minus />
            </button>
            <button title="North" onClick={() => map.current?.resetNorth()}>
              <Navigation2 />
            </button>
          </div>
          <div className="legend">
            {layers && (
              <div className="layerpop">
                <label>
                  <input
                    type="checkbox"
                    checked={labels}
                    onChange={() => setLabels(!labels)}
                  />{" "}
                  Mandal labels
                </label>
                <label>
                  <input
                    type="checkbox"
                    checked={context}
                    onChange={() => setContext(!context)}
                  />{" "}
                  Road context
                </label>
                {["habitation", "building", "road", "work", "screen"].map(
                  (x) => (
                    <span key={x}>
                      <i style={{ background: colors[x] }} />
                      {x === "screen" ? "Access candidate" : x}
                    </span>
                  ),
                )}
              </div>
            )}
            <button onClick={() => setLayers(!layers)}>
              <Layers /> Layers
            </button>
          </div>
          {!data.length && (
            <div className="maperror">
              <MapPinned />{" "}
              {rows.length
                ? "Loading geographic features…"
                : "No mapped records"}
            </div>
          )}
          <small className="credit">
            {user.attribution || "ITDA Paderu Atlas · register geometry only"}
          </small>
        </>
      )}
    </main>
  );
}
