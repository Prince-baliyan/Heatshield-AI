import {
  useCallback,
  useEffect,
  useMemo,
  useRef,
  useState,
  type PointerEvent as ReactPointerEvent,
} from "react";
import {
  getLocationsMonitoring,
  getLocationsRadar,
  refreshLocationsWeather,
  type DistrictGeoJsonFeature,
  type LocationMonitoringDistrict,
  type LocationsMonitoringResponse,
  type RainViewerRadarResponse,
} from "../services/api";
import { Badge, Button, Card } from "../components/ui";
import { EmptyState, ErrorPanel, formatDate, LoadingPanel, PageHeading } from "./AppUI";

const TILE_SIZE = 256;
const UP_DEFAULT_CENTER = { lat: 27.15, lon: 80.75 };
const UP_DEFAULT_ZOOM = 6.2;

function lonToWorldX(lon: number, zoom: number): number {
  return ((lon + 180) / 360) * TILE_SIZE * 2 ** zoom;
}

function latToWorldY(lat: number, zoom: number): number {
  const clampedLat = Math.max(-85, Math.min(85, lat));
  const rad = (clampedLat * Math.PI) / 180;
  return ((1 - Math.asinh(Math.tan(rad)) / Math.PI) / 2) * TILE_SIZE * 2 ** zoom;
}

function ringToSvgPath(
  ring: number[][],
  centerWorldX: number,
  centerWorldY: number,
  width: number,
  height: number,
  zoom: number,
): string {
  if (ring.length === 0) return "";
  const halfW = width / 2;
  const halfH = height / 2;
  return (
    ring
      .map(([lon, lat], idx) => {
        const x = halfW + (lonToWorldX(lon, zoom) - centerWorldX);
        const y = halfH + (latToWorldY(lat, zoom) - centerWorldY);
        return `${idx === 0 ? "M" : "L"}${x.toFixed(1)},${y.toFixed(1)}`;
      })
      .join(" ") + " Z"
  );
}

function featureToSvgPaths(
  feature: DistrictGeoJsonFeature,
  centerWorldX: number,
  centerWorldY: number,
  width: number,
  height: number,
  zoom: number,
): string[] {
  const { type, coordinates } = feature.geometry;
  if (type === "Polygon") {
    return (coordinates as number[][][]).map((ring) =>
      ringToSvgPath(ring, centerWorldX, centerWorldY, width, height, zoom),
    );
  }
  const paths: string[] = [];
  for (const poly of coordinates as number[][][][]) {
    for (const ring of poly) {
      paths.push(ringToSvgPath(ring, centerWorldX, centerWorldY, width, height, zoom));
    }
  }
  return paths;
}

function formatCompactPop(value: number | null | undefined): string {
  if (value == null || !Number.isFinite(value)) return "Unavailable";
  if (value >= 1_000_000) return `${(value / 1_000_000).toFixed(2)}M`;
  if (value >= 1_000) return `${(value / 1_000).toFixed(1)}K`;
  return Math.round(value).toLocaleString();
}

function freshnessBadgeVariant(status: string): "green" | "orange" | "neutral" {
  if (status === "FRESH") return "green";
  if (status === "STALE") return "orange";
  return "neutral";
}

function riskZoneBadgeVariant(zone: string | undefined): "green" | "orange" | "red" | "neutral" {
  if (zone === "GREEN") return "green";
  if (zone === "YELLOW" || zone === "ORANGE") return "orange";
  if (zone === "RED") return "red";
  return "neutral";
}

function riskFillHex(zone: string | undefined): string {
  switch (zone) {
    case "GREEN":
      return "#22C55E";
    case "YELLOW":
      return "#FACC15";
    case "ORANGE":
      return "#F97316";
    case "RED":
      return "#EF4444";
    default:
      return "#CBD5E1";
  }
}

export function formatRadarFrameTime(unixSeconds: number): string {
  try {
    return new Intl.DateTimeFormat("en-IN", {
      month: "short",
      day: "numeric",
      hour: "2-digit",
      minute: "2-digit",
      hour12: true,
    }).format(new Date(unixSeconds * 1000));
  } catch {
    return new Date(unixSeconds * 1000).toISOString();
  }
}

export function DistrictWeatherRadarMap({
  monitoring,
  selectedDistrict,
  onSelectDistrict,
  radar,
  radarLoading,
  radarError,
  onRetryRadar,
}: {
  monitoring: LocationsMonitoringResponse;
  selectedDistrict: LocationMonitoringDistrict | null;
  onSelectDistrict: (districtId: string) => void;
  radar: RainViewerRadarResponse | null;
  radarLoading: boolean;
  radarError: string | null;
  onRetryRadar: () => void;
}) {
  const containerRef = useRef<HTMLDivElement>(null);
  const [mapSize, setMapSize] = useState({ width: 880, height: 520 });
  const [center, setCenter] = useState(UP_DEFAULT_CENTER);
  const [zoom, setZoom] = useState(UP_DEFAULT_ZOOM);
  const [showRadar, setShowRadar] = useState(true);
  const [showMarkers, setShowMarkers] = useState(true);
  const [showHeatRisk, setShowHeatRisk] = useState(false);
  const [frameIndex, setFrameIndex] = useState<number>(0);
  const [playing, setPlaying] = useState(false);
  const [hoveredDistrictId, setHoveredDistrictId] = useState<string | null>(null);
  const [tilesLoadedCount, setTilesLoadedCount] = useState(0);
  const [tilesFailedCount, setTilesFailedCount] = useState(0);
  const dragRef = useRef<{
    pointerId: number;
    startX: number;
    startY: number;
    startWorldX: number;
    startWorldY: number;
  } | null>(null);

  const frames = radar?.frames ?? [];
  const radarAvailable = radar?.status === "available" && frames.length > 0;
  const anyHeatRiskAvailable = monitoring.districts.some((d) => d.data_status === "AVAILABLE");

  useEffect(() => {
    if (frames.length > 0) {
      setFrameIndex(frames.length - 1);
    } else {
      setFrameIndex(0);
      setPlaying(false);
    }
  }, [frames.length]);

  useEffect(() => {
    if (!playing || frames.length <= 1) return;
    const timer = window.setInterval(() => {
      setFrameIndex((prev) => (prev + 1) % frames.length);
    }, 900);
    return () => window.clearInterval(timer);
  }, [playing, frames.length]);

  useEffect(() => {
    const el = containerRef.current;
    if (!el || typeof ResizeObserver === "undefined") return;
    const update = () => {
      const rect = el.getBoundingClientRect();
      if (rect.width >= 240 && rect.height >= 240) {
        setMapSize({ width: Math.round(rect.width), height: Math.round(rect.height) });
      }
    };
    update();
    const ro = new ResizeObserver(update);
    ro.observe(el);
    return () => ro.disconnect();
  }, []);

  const currentFrame = frames[Math.min(frameIndex, Math.max(0, frames.length - 1))] ?? null;

  useEffect(() => {
    setTilesLoadedCount(0);
    setTilesFailedCount(0);
  }, [currentFrame?.path, zoom, showRadar]);

  const districtsById = useMemo(() => {
    const map = new Map<string, LocationMonitoringDistrict>();
    for (const d of monitoring.districts) {
      map.set(d.district_id, d);
    }
    return map;
  }, [monitoring.districts]);

  const hoveredDistrict = hoveredDistrictId ? districtsById.get(hoveredDistrictId) ?? null : null;

  const { width, height } = mapSize;
  const centerWorldX = lonToWorldX(center.lon, zoom);
  const centerWorldY = latToWorldY(center.lat, zoom);

  // Basemap tiles (CARTO Positron light theme, zoom 5..10)
  const baseTileZ = Math.max(5, Math.min(10, Math.round(zoom)));
  const baseTileScale = 2 ** (zoom - baseTileZ);
  const baseTilePx = TILE_SIZE * baseTileScale;
  const baseWorldAtTileZ = 2 ** baseTileZ;
  const baseTiles = useMemo(() => {
    const minTx = Math.max(0, Math.floor((centerWorldX - width / 2) / baseTilePx));
    const maxTx = Math.min(
      baseWorldAtTileZ - 1,
      Math.floor((centerWorldX + width / 2) / baseTilePx),
    );
    const minTy = Math.max(0, Math.floor((centerWorldY - height / 2) / baseTilePx));
    const maxTy = Math.min(
      baseWorldAtTileZ - 1,
      Math.floor((centerWorldY + height / 2) / baseTilePx),
    );
    const items: { key: string; url: string; left: number; top: number; size: number }[] = [];
    for (let tx = minTx; tx <= maxTx; tx++) {
      for (let ty = minTy; ty <= maxTy; ty++) {
        items.push({
          key: `base-${baseTileZ}-${tx}-${ty}`,
          url: `https://tile.openstreetmap.org/${baseTileZ}/${tx}/${ty}.png`,
          left: width / 2 + tx * baseTilePx - centerWorldX,
          top: height / 2 + ty * baseTilePx - centerWorldY,
          size: baseTilePx + 0.5,
        });
      }
    }
    return items;
  }, [baseTileZ, baseTilePx, baseWorldAtTileZ, centerWorldX, centerWorldY, width, height]);

  // RainViewer precipitation radar tiles capped at API max zoom (7)
  const maxRadarZoom = radar?.max_zoom ?? 7;
  const radarTileZ = Math.max(4, Math.min(maxRadarZoom, Math.floor(zoom)));
  const radarTileScale = 2 ** (zoom - radarTileZ);
  const radarTilePx = TILE_SIZE * radarTileScale;
  const radarWorldCount = 2 ** radarTileZ;

  const radarTiles = useMemo(() => {
    if (!showRadar || !radarAvailable || !currentFrame?.tile_url_template) return [];
    const minTx = Math.max(0, Math.floor((centerWorldX - width / 2) / radarTilePx));
    const maxTx = Math.min(
      radarWorldCount - 1,
      Math.floor((centerWorldX + width / 2) / radarTilePx),
    );
    const minTy = Math.max(0, Math.floor((centerWorldY - height / 2) / radarTilePx));
    const maxTy = Math.min(
      radarWorldCount - 1,
      Math.floor((centerWorldY + height / 2) / radarTilePx),
    );
    const items: { key: string; url: string; left: number; top: number; size: number }[] = [];
    for (let tx = minTx; tx <= maxTx; tx++) {
      for (let ty = minTy; ty <= maxTy; ty++) {
        const url = currentFrame.tile_url_template
          .replace("{z}", String(radarTileZ))
          .replace("{x}", String(tx))
          .replace("{y}", String(ty));
        items.push({
          key: `rv-${currentFrame.path}-${radarTileZ}-${tx}-${ty}`,
          url,
          left: width / 2 + tx * radarTilePx - centerWorldX,
          top: height / 2 + ty * radarTilePx - centerWorldY,
          size: radarTilePx + 0.5,
        });
      }
    }
    return items;
  }, [
    showRadar,
    radarAvailable,
    currentFrame,
    radarTileZ,
    radarTilePx,
    radarWorldCount,
    centerWorldX,
    centerWorldY,
    width,
    height,
  ]);

  function handlePointerDown(event: ReactPointerEvent<HTMLDivElement>) {
    if ((event.target as HTMLElement).closest("[data-map-interactive='true']")) return;
    event.currentTarget.setPointerCapture(event.pointerId);
    dragRef.current = {
      pointerId: event.pointerId,
      startX: event.clientX,
      startY: event.clientY,
      startWorldX: centerWorldX,
      startWorldY: centerWorldY,
    };
  }

  function handlePointerMove(event: ReactPointerEvent<HTMLDivElement>) {
    const drag = dragRef.current;
    if (!drag || drag.pointerId !== event.pointerId) return;
    const dx = event.clientX - drag.startX;
    const dy = event.clientY - drag.startY;
    const worldSize = TILE_SIZE * 2 ** zoom;
    const nextWorldX = drag.startWorldX - dx;
    const nextWorldY = drag.startWorldY - dy;
    const nextLon = (nextWorldX / worldSize) * 360 - 180;
    const mercY = Math.PI * (1 - (2 * nextWorldY) / worldSize);
    const nextLat = (Math.atan(Math.sinh(mercY)) * 180) / Math.PI;
    setCenter({
      lat: Math.max(20, Math.min(34, nextLat)),
      lon: Math.max(72, Math.min(89, nextLon)),
    });
  }

  function handlePointerUp(event: ReactPointerEvent<HTMLDivElement>) {
    if (dragRef.current?.pointerId === event.pointerId) {
      dragRef.current = null;
    }
  }

  return (
    <Card className="min-w-0 p-5 sm:p-6">
      <div className="flex flex-wrap items-start justify-between gap-3 border-b border-border-subtle pb-4">
        <div className="min-w-0">
          <div className="flex flex-wrap items-center gap-2">
            <h2 className="font-semibold text-primary-text">
              Uttar Pradesh Live Weather &amp; Precipitation Radar Map
            </h2>
            <Badge variant={radarAvailable ? "cyan" : "orange"}>
              {radarLoading
                ? "Checking radar…"
                : radarAvailable
                  ? "RainViewer live frames"
                  : "Radar unavailable"}
            </Badge>
          </div>
          <p className="mt-1 text-xs leading-5 text-secondary-text">
            75 geoBoundaries ADM2 polygons &amp; interior district coordinates with real RainViewer precipitation composite tiles (capped at zoom {maxRadarZoom}; past observed frames only).
          </p>
        </div>

        <div className="flex flex-wrap items-center gap-1.5" role="group" aria-label="Map layer controls">
          <button
            type="button"
            onClick={() => setShowRadar((prev) => !prev)}
            aria-pressed={showRadar}
            className={`min-h-9 rounded-lg px-3 py-1.5 text-xs font-semibold transition-colors ${
              showRadar
                ? "bg-primary text-on-primary"
                : "border border-border-subtle bg-card-bg text-secondary-text hover:text-primary-text"
            }`}
          >
            Precipitation Radar
          </button>
          <button
            type="button"
            onClick={() => setShowMarkers((prev) => !prev)}
            aria-pressed={showMarkers}
            className={`min-h-9 rounded-lg px-3 py-1.5 text-xs font-semibold transition-colors ${
              showMarkers
                ? "bg-primary text-on-primary"
                : "border border-border-subtle bg-card-bg text-secondary-text hover:text-primary-text"
            }`}
          >
            District Markers (75)
          </button>
          <button
            type="button"
            disabled={!anyHeatRiskAvailable}
            onClick={() => setShowHeatRisk((prev) => !prev)}
            aria-pressed={showHeatRisk}
            className={`min-h-9 rounded-lg px-3 py-1.5 text-xs font-semibold transition-colors disabled:opacity-50 ${
              showHeatRisk && anyHeatRiskAvailable
                ? "bg-primary text-on-primary"
                : "border border-border-subtle bg-card-bg text-secondary-text hover:text-primary-text"
            }`}
          >
            Heat-Risk Layer
          </button>
        </div>
      </div>

      {/* Interactive Web Mercator Map Viewport */}
      <div
        ref={containerRef}
        onPointerDown={handlePointerDown}
        onPointerMove={handlePointerMove}
        onPointerUp={handlePointerUp}
        className="relative mt-4 h-[26rem] w-full select-none overflow-hidden rounded-xl border border-border-subtle bg-[#eef3f8] sm:h-[31rem] lg:h-[34rem] cursor-grab active:cursor-grabbing"
        aria-label="Interactive Uttar Pradesh district weather and precipitation radar map"
      >
        {/* Basemap raster layer (OpenStreetMap light subtle tint) */}
        <div className="pointer-events-none absolute inset-0" style={{ filter: "saturate(0.82) brightness(1.03)" }}>
          {baseTiles.map((tile) => (
            <img
              key={tile.key}
              src={tile.url}
              alt=""
              draggable={false}
              className="absolute max-w-none"
              style={{
                left: tile.left,
                top: tile.top,
                width: tile.size,
                height: tile.size,
              }}
            />
          ))}
        </div>

        {/* RainViewer precipitation radar raster layer */}
        {showRadar && radarAvailable && (
          <div className="pointer-events-none absolute inset-0" style={{ opacity: 0.72 }}>
            {radarTiles.map((tile) => (
              <img
                key={tile.key}
                src={tile.url}
                alt=""
                draggable={false}
                onLoad={() => setTilesLoadedCount((c) => c + 1)}
                onError={() => setTilesFailedCount((c) => c + 1)}
                className="absolute max-w-none"
                style={{
                  left: tile.left,
                  top: tile.top,
                  width: tile.size,
                  height: tile.size,
                }}
              />
            ))}
          </div>
        )}

        {/* Vector overlay: 75 UP GeoJSON polygons + 75 district markers */}
        <svg
          width={width}
          height={height}
          viewBox={`0 0 ${width} ${height}`}
          className="absolute inset-0 h-full w-full"
          onMouseLeave={() => setHoveredDistrictId(null)}
          role="img"
          aria-label="75 Uttar Pradesh ADM2 district boundaries and weather markers"
        >
          {monitoring.geojson.features.map((feature) => {
            const districtId = feature.properties.shapeID;
            const district = districtsById.get(districtId);
            const isSelected = selectedDistrict?.district_id === districtId;
            const isHovered = hoveredDistrictId === districtId;
            const paths = featureToSvgPaths(feature, centerWorldX, centerWorldY, width, height, zoom);
            const heatFill = riskFillHex(district?.heat_risk.risk_zone);
            return (
              <g key={districtId}>
                {paths.map((d, idx) => (
                  <path
                    key={`${districtId}-${idx}`}
                    d={d}
                    data-map-interactive="true"
                    fill={showHeatRisk ? heatFill : isSelected ? "#095fbd" : "#2998f4"}
                    fillOpacity={
                      showHeatRisk
                        ? isSelected
                          ? 0.42
                          : 0.25
                        : isSelected
                          ? 0.16
                          : isHovered
                            ? 0.1
                            : 0.03
                    }
                    stroke={isSelected ? "#095fbd" : isHovered ? "#172033" : "#3b526b"}
                    strokeWidth={isSelected ? 2.4 : isHovered ? 1.5 : 0.9}
                    className="cursor-pointer transition-colors"
                    onMouseEnter={() => setHoveredDistrictId(districtId)}
                    onClick={() => onSelectDistrict(districtId)}
                  />
                ))}
              </g>
            );
          })}

          {showMarkers &&
            monitoring.districts.map((district) => {
              if (district.centroid_lat == null || district.centroid_lon == null) return null;
              const sx = width / 2 + (lonToWorldX(district.centroid_lon, zoom) - centerWorldX);
              const sy = height / 2 + (latToWorldY(district.centroid_lat, zoom) - centerWorldY);
              if (sx < -24 || sx > width + 24 || sy < -24 || sy > height + 24) return null;
              const isSelected = selectedDistrict?.district_id === district.district_id;
              const isMissing = district.data_status !== "AVAILABLE";
              const markerFill = isSelected
                ? "#095fbd"
                : showHeatRisk
                  ? riskFillHex(district.heat_risk.risk_zone)
                  : isMissing
                    ? "#94a3b8"
                    : "#2998f4";

              return (
                <g
                  key={`marker-${district.district_id}`}
                  data-map-interactive="true"
                  data-district-marker={district.district_name}
                  className="cursor-pointer"
                  tabIndex={0}
                  role="button"
                  aria-label={`${district.district_name}: ${district.weather.temperature_c != null ? `${district.weather.temperature_c} °C` : "Weather unavailable"}`}
                  onMouseEnter={() => setHoveredDistrictId(district.district_id)}
                  onClick={() => onSelectDistrict(district.district_id)}
                  onKeyDown={(e) => {
                    if (e.key === "Enter" || e.key === " ") {
                      e.preventDefault();
                      onSelectDistrict(district.district_id);
                    }
                  }}
                >
                  {isSelected && (
                    <circle cx={sx} cy={sy} r={11} fill="#095fbd" fillOpacity={0.2} stroke="#095fbd" strokeWidth={1.5} />
                  )}
                  <circle
                    cx={sx}
                    cy={sy}
                    r={isSelected ? 6 : 4}
                    fill={markerFill}
                    stroke="#ffffff"
                    strokeWidth={isSelected ? 2 : 1.25}
                  />
                  {(isSelected || zoom >= 7.5) && (
                    <text
                      x={sx + 8}
                      y={sy + 3}
                      fontSize={isSelected ? 11.5 : 10}
                      fontWeight={isSelected ? 700 : 600}
                      fill="#0f172a"
                      stroke="#ffffff"
                      strokeWidth={3}
                      paintOrder="stroke"
                      className="pointer-events-none select-none"
                    >
                      {district.district_name}
                    </text>
                  )}
                </g>
              );
            })}
        </svg>

        {/* Map Zoom & Reset controls */}
        <div
          data-map-interactive="true"
          className="absolute right-3 top-3 z-10 flex flex-col gap-1 rounded-xl border border-border-subtle bg-card-bg/95 p-1 shadow-md backdrop-blur-sm"
          role="group"
          aria-label="Map zoom controls"
        >
          <button
            type="button"
            onClick={() => setZoom((z) => Math.min(9.5, Number((z + 0.6).toFixed(1))))}
            aria-label="Zoom in map"
            className="flex h-8 w-8 items-center justify-center rounded-lg text-sm font-bold text-primary-text hover:bg-muted-bg"
          >
            +
          </button>
          <button
            type="button"
            onClick={() => setZoom((z) => Math.max(5.2, Number((z - 0.6).toFixed(1))))}
            aria-label="Zoom out map"
            className="flex h-8 w-8 items-center justify-center rounded-lg text-sm font-bold text-primary-text hover:bg-muted-bg"
          >
            −
          </button>
          <button
            type="button"
            onClick={() => {
              setCenter(UP_DEFAULT_CENTER);
              setZoom(UP_DEFAULT_ZOOM);
            }}
            aria-label="Reset map to Uttar Pradesh"
            className="rounded-lg px-1.5 py-1 text-[10px] font-semibold text-secondary-text hover:bg-muted-bg hover:text-primary-text"
          >
            Reset
          </button>
        </div>

        {/* Hover / Selected District Quick Tooltip */}
        {(hoveredDistrict || selectedDistrict) && (
          <div className="pointer-events-none absolute left-3 top-3 z-10 max-w-[16.5rem] rounded-xl border border-border-subtle bg-card-bg/95 px-3 py-2 text-xs shadow-md backdrop-blur-sm">
            {(() => {
              const target = hoveredDistrict ?? selectedDistrict!;
              return (
                <>
                  <div className="flex items-center justify-between gap-2">
                    <span className="font-semibold text-primary-text">{target.district_name}</span>
                    <Badge variant={freshnessBadgeVariant(target.freshness_status)}>
                      {target.freshness_status}
                    </Badge>
                  </div>
                  <p className="mt-1 text-secondary-text">
                    {target.weather.temperature_c != null ? `${target.weather.temperature_c} °C` : "Temp unavailable"} ·{" "}
                    {target.weather.relative_humidity_percent != null
                      ? `${target.weather.relative_humidity_percent}% RH`
                      : "RH unavailable"}
                    {target.weather.precipitation_mm != null ? ` · ${target.weather.precipitation_mm} mm` : ""}
                  </p>
                  {target.weather.weather_condition && (
                    <p className="text-[11px] text-muted-text">{target.weather.weather_condition}</p>
                  )}
                </>
              );
            })()}
          </div>
        )}

        {/* Map & Radar Attribution Overlay */}
        <div className="absolute bottom-2.5 right-3 z-10 flex flex-wrap items-center gap-2 rounded-lg border border-border-subtle bg-card-bg/90 px-2.5 py-1 text-[10px] text-secondary-text shadow-sm backdrop-blur-sm">
          <span>
            Weather data by{" "}
            <a
              href={radar?.attribution.url ?? "https://www.rainviewer.com/"}
              target="_blank"
              rel="noopener noreferrer"
              className="font-semibold text-primary hover:underline"
            >
              RainViewer
            </a>
          </span>
          <span>·</span>
          <span>© OpenStreetMap contributors</span>
          <span>·</span>
          <span>z{zoom.toFixed(1)} (radar z{radarTileZ})</span>
        </div>
      </div>

      {/* Radar Timeline & Playback Controls */}
      <div className="mt-4 rounded-xl border border-border-subtle bg-muted-bg p-4">
        <div className="flex flex-wrap items-center justify-between gap-3">
          <div>
            <p className="text-xs font-semibold uppercase tracking-wider text-primary-text">
              Precipitation Radar Timeline (RainViewer Observed Frames)
            </p>
            <p className="mt-0.5 text-[11px] text-secondary-text">
              {radar?.nowcast_note ?? "Past observed radar frames only (future nowcast discontinued)."}
            </p>
          </div>
          <div className="flex flex-wrap items-center gap-2">
            {currentFrame && (
              <Badge variant="cyan">{formatRadarFrameTime(currentFrame.time)}</Badge>
            )}
            {showRadar && radarAvailable && (
              <span className="text-[11px] text-muted-text">
                Tiles: {tilesLoadedCount} loaded{tilesFailedCount > 0 ? ` · ${tilesFailedCount} failed` : ""}
              </span>
            )}
          </div>
        </div>

        {radarLoading ? (
          <p role="status" className="mt-3 text-xs text-secondary-text">
            Loading RainViewer radar frame metadata and verifying Uttar Pradesh coverage…
          </p>
        ) : radarError || !radarAvailable ? (
          <div
            role="status"
            className="mt-3 flex flex-wrap items-center justify-between gap-3 rounded-xl border border-warning/25 bg-warning-bg p-3 text-xs text-warning-text"
          >
            <div>
              <p className="font-semibold">Precipitation radar currently unavailable</p>
              <p className="mt-0.5">{radarError || radar?.error || "RainViewer radar coverage could not be verified."}</p>
            </div>
            <Button variant="secondary" size="sm" onClick={onRetryRadar}>
              Retry radar
            </Button>
          </div>
        ) : (
          <>
            <div className="mt-3 flex flex-wrap items-center gap-3">
              <div className="flex items-center gap-1.5" role="group" aria-label="Radar playback controls">
                <Button
                  variant="secondary"
                  size="sm"
                  onClick={() => {
                    setPlaying(false);
                    setFrameIndex((i) => Math.max(0, i - 1));
                  }}
                  disabled={frameIndex <= 0}
                >
                  Previous
                </Button>
                <Button
                  variant={playing ? "secondary" : "primary"}
                  size="sm"
                  onClick={() => setPlaying((p) => !p)}
                  disabled={frames.length <= 1}
                >
                  {playing ? "Pause" : "Play"}
                </Button>
                <Button
                  variant="secondary"
                  size="sm"
                  onClick={() => {
                    setPlaying(false);
                    setFrameIndex((i) => Math.min(frames.length - 1, i + 1));
                  }}
                  disabled={frameIndex >= frames.length - 1}
                >
                  Next
                </Button>
              </div>

              <label className="flex min-w-[12rem] flex-1 items-center gap-2 text-xs text-secondary-text">
                <span className="sr-only">Radar frame timeline scrubber</span>
                <input
                  type="range"
                  min={0}
                  max={Math.max(0, frames.length - 1)}
                  value={frameIndex}
                  onChange={(e) => {
                    setPlaying(false);
                    setFrameIndex(Number(e.target.value));
                  }}
                  aria-label="Radar frame timeline"
                  className="w-full accent-primary"
                />
                <span className="shrink-0 font-mono text-[11px] text-primary-text">
                  {frameIndex + 1}/{frames.length}
                </span>
              </label>
            </div>

            {radar?.up_coverage && (
              <p className="mt-2.5 text-[11px] leading-4 text-secondary-text">
                <strong>UP Radar Coverage Check:</strong> {radar.up_coverage.note}
              </p>
            )}
          </>
        )}

        {/* Explicit Separation: Rainfall Radar Legend vs Heat-Risk Legend */}
        <div className="mt-3 grid gap-3 border-t border-border-subtle pt-3 sm:grid-cols-2 text-[11px]">
          <div className="rounded-lg border border-border-subtle bg-card-bg p-2.5">
            <span className="font-semibold text-primary-text">
              Precipitation Radar Intensity (Universal Blue · Rainfall Only)
            </span>
            <div className="mt-1.5 flex flex-wrap items-center gap-2 text-secondary-text">
              <span className="inline-flex items-center gap-1"><span className="h-2.5 w-2.5 rounded-sm bg-[#88D1FF]" /> Light</span>
              <span className="inline-flex items-center gap-1"><span className="h-2.5 w-2.5 rounded-sm bg-[#2589E6]" /> Moderate</span>
              <span className="inline-flex items-center gap-1"><span className="h-2.5 w-2.5 rounded-sm bg-[#FACC15]" /> Heavy</span>
              <span className="inline-flex items-center gap-1"><span className="h-2.5 w-2.5 rounded-sm bg-[#EF4444]" /> Intense / Hail</span>
            </div>
          </div>
          <div className="rounded-lg border border-border-subtle bg-card-bg p-2.5">
            <span className="font-semibold text-primary-text">
              Heat-Risk Overlay (Thermal Hazard — Separate Layer)
            </span>
            <div className="mt-1.5 flex flex-wrap items-center gap-2 text-secondary-text">
              <span className="inline-flex items-center gap-1"><span className="h-2.5 w-2.5 rounded-full bg-[#22C55E]" /> Low</span>
              <span className="inline-flex items-center gap-1"><span className="h-2.5 w-2.5 rounded-full bg-[#FACC15]" /> Moderate</span>
              <span className="inline-flex items-center gap-1"><span className="h-2.5 w-2.5 rounded-full bg-[#F97316]" /> High</span>
              <span className="inline-flex items-center gap-1"><span className="h-2.5 w-2.5 rounded-full bg-[#EF4444]" /> Extreme</span>
              <span className="inline-flex items-center gap-1"><span className="h-2.5 w-2.5 rounded-full bg-[#CBD5E1]" /> Unavailable</span>
            </div>
          </div>
        </div>
      </div>
    </Card>
  );
}

export function LocationsMonitoringPage() {
  const [monitoring, setMonitoring] = useState<LocationsMonitoringResponse | null>(null);
  const [monitoringError, setMonitoringError] = useState<string | null>(null);
  const [monitoringLoading, setMonitoringLoading] = useState(true);
  const [selectedDistrictId, setSelectedDistrictId] = useState<string>("");
  const [districtSearch, setDistrictSearch] = useState("");
  const [radar, setRadar] = useState<RainViewerRadarResponse | null>(null);
  const [radarLoading, setRadarLoading] = useState(true);
  const [radarError, setRadarError] = useState<string | null>(null);
  const [refreshing, setRefreshing] = useState(false);
  const [refreshStatus, setRefreshStatus] = useState<string | null>(null);

  const loadMonitoring = useCallback(async () => {
    setMonitoringLoading(true);
    setMonitoringError(null);
    try {
      const data = await getLocationsMonitoring();
      setMonitoring(data);
      setSelectedDistrictId((prev) =>
        prev && data.districts.some((d) => d.district_id === prev)
          ? prev
          : data.selected_district_id || data.districts[0]?.district_id || "",
      );
    } catch (err: unknown) {
      setMonitoringError(err instanceof Error ? err.message : "Failed to load Uttar Pradesh monitoring data.");
    } finally {
      setMonitoringLoading(false);
    }
  }, []);

  const loadRadar = useCallback(async (force = false) => {
    setRadarLoading(true);
    setRadarError(null);
    try {
      const data = await getLocationsRadar(force);
      setRadar(data);
      if (data.status !== "available") {
        setRadarError(data.error || "RainViewer precipitation radar unavailable.");
      }
    } catch (err: unknown) {
      setRadarError(err instanceof Error ? err.message : "Failed to contact radar backend endpoint.");
    } finally {
      setRadarLoading(false);
    }
  }, []);

  useEffect(() => {
    void loadMonitoring();
    void loadRadar(false);
  }, [loadMonitoring, loadRadar]);

  async function handleRefreshWeather() {
    setRefreshing(true);
    setRefreshStatus(null);
    try {
      const res = await refreshLocationsWeather(true);
      setRefreshStatus(res.reason);
      await loadMonitoring();
    } catch (err: unknown) {
      setRefreshStatus(err instanceof Error ? err.message : "Weather refresh failed.");
    } finally {
      setRefreshing(false);
    }
  }

  const filteredDistricts = useMemo(() => {
    if (!monitoring) return [];
    const q = districtSearch.trim().toLowerCase();
    if (!q) return monitoring.districts;
    return monitoring.districts.filter(
      (d) =>
        d.district_name.toLowerCase().includes(q) ||
        d.district_id.toLowerCase().includes(q),
    );
  }, [monitoring, districtSearch]);

  const selectedDistrict = useMemo(() => {
    if (!monitoring) return null;
    return (
      monitoring.districts.find((d) => d.district_id === selectedDistrictId) ||
      monitoring.districts[0] ||
      null
    );
  }, [monitoring, selectedDistrictId]);

  const timeline = useMemo(() => {
    if (!monitoring || !selectedDistrict) return [];
    return monitoring.timelines[selectedDistrict.district_id] ?? [];
  }, [monitoring, selectedDistrict]);

  if (monitoringLoading && !monitoring) {
    return (
      <>
        <PageHeading
          title="Live Heat & Weather Monitoring"
          description="Statewide monitoring across all 75 Uttar Pradesh districts combining Open-Meteo spatial weather, RainViewer precipitation radar, and WorldPop 2025 demographic context."
        />
        <LoadingPanel label="Loading 75 Uttar Pradesh districts from backend…" />
      </>
    );
  }

  if (monitoringError && !monitoring) {
    return (
      <>
        <PageHeading title="Live Heat & Weather Monitoring" />
        <ErrorPanel error={monitoringError} retry={() => void loadMonitoring()} />
      </>
    );
  }

  if (!monitoring) {
    return (
      <>
        <PageHeading title="Live Heat & Weather Monitoring" />
        <EmptyState title="Monitoring unavailable" detail="No district monitoring payload was returned." />
      </>
    );
  }

  const w = selectedDistrict?.weather;
  const dm = selectedDistrict?.demographics;
  const hr = selectedDistrict?.heat_risk;

  return (
    <>
      <PageHeading
        title="Live Heat & Weather Monitoring"
        description="Statewide monitoring across all 75 Uttar Pradesh districts combining Open-Meteo spatial weather, RainViewer precipitation radar, and WorldPop 2025 demographic profiles."
        action={
          <div className="flex flex-wrap items-center gap-2">
            <Button
              variant="secondary"
              size="sm"
              disabled={refreshing}
              onClick={() => void handleRefreshWeather()}
            >
              {refreshing ? "Refreshing Open-Meteo…" : "Refresh Weather Feed"}
            </Button>
          </div>
        }
      />

      {refreshStatus && (
        <p role="status" className="mb-4 rounded-xl border border-primary/20 bg-light-blue px-4 py-2.5 text-xs text-primary-text">
          {refreshStatus}
        </p>
      )}

      {/* Honest Statewide Telemetry Strip */}
      <div className="grid grid-cols-1 gap-4 sm:grid-cols-2 lg:grid-cols-4">
        <Card className="min-w-0 p-4">
          <p className="text-xs font-medium text-muted-text">Monitored Districts</p>
          <p className="mt-1 text-2xl font-bold text-primary-text">{monitoring.district_count}</p>
          <p className="mt-1 text-[11px] text-secondary-text">Uttar Pradesh ADM2 boundaries &amp; points</p>
        </Card>
        <Card className="min-w-0 p-4">
          <p className="text-xs font-medium text-muted-text">Weather Feed Freshness</p>
          <div className="mt-1 flex flex-wrap items-center gap-2">
            <span className="text-xl font-bold text-primary-text">
              {monitoring.fresh_districts_count}/{monitoring.district_count}
            </span>
            <Badge variant={freshnessBadgeVariant(monitoring.overall_freshness)}>
              {monitoring.overall_freshness}
            </Badge>
          </div>
          <p className="mt-1 text-[11px] text-secondary-text">
            {monitoring.weather_retrieved_at
              ? `Retrieved ${formatDate(monitoring.weather_retrieved_at)}`
              : "No persisted batch"}
          </p>
        </Card>
        <Card className="min-w-0 p-4">
          <p className="text-xs font-medium text-muted-text">Precipitation Radar</p>
          <div className="mt-1 flex flex-wrap items-center gap-2">
            <span className="text-xl font-bold text-primary-text">
              {radar?.frames.length ?? 0} frames
            </span>
            <Badge variant={radar?.status === "available" ? "cyan" : "orange"}>
              {radarLoading ? "Loading" : radar?.status === "available" ? "Available" : "Unavailable"}
            </Badge>
          </div>
          <p className="mt-1 text-[11px] text-secondary-text">
            RainViewer composite (max z{radar?.max_zoom ?? 7})
          </p>
        </Card>
        <Card className="min-w-0 p-4">
          <p className="text-xs font-medium text-muted-text">Ground Station Records</p>
          <div className="mt-1 flex flex-wrap items-center gap-2">
            <span className="text-xl font-bold text-primary-text">
              {monitoring.selected_ground_observations.status}
            </span>
            <Badge variant={monitoring.selected_ground_observations.status === "AVAILABLE" ? "green" : "neutral"}>
              {monitoring.selected_ground_observations.data_class}
            </Badge>
          </div>
          <p className="mt-1 text-[11px] text-secondary-text">Strictly separated from forecasts</p>
        </Card>
      </div>

      {/* Main Responsive Workspace: Central Map (left/wide) + District Search & Weather Panel (right) */}
      <div className="mt-6 grid min-w-0 gap-6 xl:grid-cols-[minmax(0,1.35fr)_minmax(22rem,0.85fr)]">
        <DistrictWeatherRadarMap
          monitoring={monitoring}
          selectedDistrict={selectedDistrict}
          onSelectDistrict={(id) => setSelectedDistrictId(id)}
          radar={radar}
          radarLoading={radarLoading}
          radarError={radarError}
          onRetryRadar={() => void loadRadar(true)}
        />

        <div className="min-w-0 space-y-6">
          {/* Searchable 75-District Selector */}
          <Card className="min-w-0 p-5 sm:p-6">
            <div className="flex flex-wrap items-center justify-between gap-2">
              <h2 className="font-semibold text-primary-text">District Selector (75)</h2>
              <Badge variant="cyan">{filteredDistricts.length} shown</Badge>
            </div>
            <div className="mt-3 space-y-3">
              <label className="block min-w-0 text-xs text-secondary-text">
                Search Uttar Pradesh district
                <input
                  type="search"
                  value={districtSearch}
                  onChange={(e) => {
                    const q = e.target.value;
                    setDistrictSearch(q);
                    const exact = monitoring.districts.find(
                      (d) => d.district_name.toLowerCase() === q.trim().toLowerCase(),
                    );
                    if (exact) setSelectedDistrictId(exact.district_id);
                  }}
                  placeholder="Type district name (e.g. Meerut, Lucknow, Agra)…"
                  aria-label="Search district"
                  className="mt-1.5 min-h-10 w-full rounded-xl border border-border-subtle bg-card-bg px-3 text-sm text-primary-text"
                />
              </label>

              <label className="block min-w-0 text-xs text-secondary-text">
                Select district
                <select
                  value={selectedDistrict?.district_id ?? ""}
                  onChange={(e) => setSelectedDistrictId(e.target.value)}
                  aria-label="Select monitored district"
                  className="mt-1.5 min-h-11 w-full min-w-0 max-w-full rounded-xl border border-border-subtle bg-card-bg px-3 text-sm text-primary-text"
                >
                  {filteredDistricts.map((d) => (
                    <option key={d.district_id} value={d.district_id}>
                      {d.district_name} — {d.weather.temperature_c != null ? `${d.weather.temperature_c} °C` : "No data"} ({d.freshness_status})
                    </option>
                  ))}
                </select>
              </label>
            </div>
          </Card>

          {/* Selected District Live Weather, Provenance & WorldPop Panel */}
          {selectedDistrict && (
            <Card className="min-w-0 p-5 sm:p-6">
              <div className="flex flex-wrap items-start justify-between gap-2 border-b border-border-subtle pb-4">
                <div className="min-w-0">
                  <p className="text-xs font-semibold uppercase tracking-wider text-muted-text">
                    {selectedDistrict.state_name} · {selectedDistrict.district_iso}
                  </p>
                  <h3 className="hs-display mt-1 text-2xl font-bold text-primary-text">
                    {selectedDistrict.district_name} District
                  </h3>
                  <p className="mt-1 break-words font-mono text-[11px] text-secondary-text">
                    ID: {selectedDistrict.district_id} · Interior point:{" "}
                    {selectedDistrict.centroid_lat ?? "—"}, {selectedDistrict.centroid_lon ?? "—"}
                  </p>
                </div>
                <div className="flex flex-wrap items-center gap-1.5">
                  <Badge variant={freshnessBadgeVariant(selectedDistrict.freshness_status)}>
                    {selectedDistrict.freshness_status}
                  </Badge>
                  <Badge variant="cyan">{selectedDistrict.data_class}</Badge>
                  <Badge variant={riskZoneBadgeVariant(hr?.risk_zone)}>
                    {hr?.risk_zone ?? "GREY"} — {hr?.risk_category ?? "No data"}
                  </Badge>
                </div>
              </div>

              {/* Weather Metric Cards */}
              <div className="mt-4 grid grid-cols-2 gap-2.5 text-xs">
                <div className="rounded-xl border border-border-subtle bg-muted-bg p-3">
                  <span className="block text-[11px] text-muted-text">Temperature</span>
                  <span className="mt-0.5 block text-lg font-bold text-primary-text">
                    {w?.temperature_c != null ? `${w.temperature_c.toFixed(1)} °C` : "Unavailable"}
                  </span>
                </div>
                <div className="rounded-xl border border-border-subtle bg-muted-bg p-3">
                  <span className="block text-[11px] text-muted-text">Apparent Temp</span>
                  <span className="mt-0.5 block text-lg font-bold text-primary-text">
                    {w?.apparent_temperature_c != null ? `${w.apparent_temperature_c.toFixed(1)} °C` : "Unavailable"}
                  </span>
                </div>
                <div className="rounded-xl border border-border-subtle bg-muted-bg p-3">
                  <span className="block text-[11px] text-muted-text">Relative Humidity</span>
                  <span className="mt-0.5 block text-base font-bold text-primary-text">
                    {w?.relative_humidity_percent != null ? `${w.relative_humidity_percent.toFixed(1)}%` : "Unavailable"}
                  </span>
                </div>
                <div className="rounded-xl border border-border-subtle bg-muted-bg p-3">
                  <span className="block text-[11px] text-muted-text">Wind Speed &amp; Dir</span>
                  <span className="mt-0.5 block text-base font-bold text-primary-text">
                    {w?.wind_speed_kmh != null ? `${w.wind_speed_kmh.toFixed(1)} km/h` : "Unavailable"}
                    {w?.wind_direction_compass ? ` · ${w.wind_direction_compass}` : ""}
                    {w?.wind_direction_deg != null ? ` (${w.wind_direction_deg}°)` : ""}
                  </span>
                </div>
                <div className="rounded-xl border border-border-subtle bg-muted-bg p-3">
                  <span className="block text-[11px] text-muted-text">Precipitation</span>
                  <span className="mt-0.5 block text-base font-bold text-primary-text">
                    {w?.precipitation_mm != null ? `${w.precipitation_mm.toFixed(2)} mm` : "Unavailable"}
                  </span>
                </div>
                <div className="rounded-xl border border-border-subtle bg-muted-bg p-3">
                  <span className="block text-[11px] text-muted-text">Weather Condition</span>
                  <span className="mt-0.5 block text-sm font-semibold text-primary-text">
                    {w?.weather_condition ?? "Unavailable"}
                    {w?.weather_code != null ? ` (WMO ${w.weather_code})` : ""}
                  </span>
                </div>
              </div>

              <dl className="mt-3 space-y-1 text-[11px] text-secondary-text">
                <div>
                  <dt className="inline font-medium text-primary-text">Weather Source: </dt>
                  <dd className="inline">{selectedDistrict.weather_source} ({selectedDistrict.data_class})</dd>
                </div>
                <div>
                  <dt className="inline font-medium text-primary-text">Valid Forecast Hour: </dt>
                  <dd className="inline">
                    {selectedDistrict.weather_timestamp ? formatDate(selectedDistrict.weather_timestamp) : "Unavailable"}
                  </dd>
                </div>
                <div>
                  <dt className="inline font-medium text-primary-text">Last Retrieved: </dt>
                  <dd className="inline">
                    {selectedDistrict.retrieved_at ? formatDate(selectedDistrict.retrieved_at) : "Unavailable"} · Samples:{" "}
                    {selectedDistrict.valid_sample_count}/{selectedDistrict.sample_point_count} ({selectedDistrict.spatial_method})
                  </dd>
                </div>
              </dl>

              {/* WorldPop Demographics Block */}
              <div className="mt-4 rounded-xl border border-border-subtle bg-muted-bg p-3.5 text-xs">
                <div className="flex flex-wrap items-center justify-between gap-2">
                  <span className="font-semibold text-primary-text">
                    WorldPop Demographics ({dm?.data_year ?? 2025})
                  </span>
                  <Badge variant={dm?.status === "AVAILABLE" ? "green" : "neutral"}>
                    {dm?.status ?? "UNAVAILABLE"}
                  </Badge>
                </div>
                {dm?.status === "AVAILABLE" ? (
                  <p className="mt-1.5 text-[11px] leading-5 text-secondary-text">
                    Population: <strong className="text-primary-text">{formatCompactPop(dm.total_population)}</strong> · Density:{" "}
                    <strong className="text-primary-text">
                      {dm.population_density != null ? `${Math.round(dm.population_density).toLocaleString()} /km²` : "Unavailable"}
                    </strong>
                    <br />
                    Children (0–14): {formatCompactPop(dm.children_population)} ({dm.children_percentage ?? "—"}%) · Working:{" "}
                    {formatCompactPop(dm.working_age_population)} ({dm.working_age_percentage ?? "—"}%) · Elderly (60+):{" "}
                    {formatCompactPop(dm.elderly_population)} ({dm.elderly_percentage ?? "—"}%)
                  </p>
                ) : (
                  <p className="mt-1.5 text-[11px] text-secondary-text">
                    WorldPop demographic estimates unavailable for this district.
                  </p>
                )}
              </div>

              {/* Honest Data Class Separation */}
              <div className="mt-4 rounded-xl border border-border-subtle bg-card-bg p-3.5 text-[11px] leading-5 text-secondary-text space-y-1">
                <p>
                  <strong className="text-primary-text">Ground Station Observations:</strong>{" "}
                  {monitoring.selected_ground_observations.note}
                </p>
                {selectedDistrict.latest_assessment && (
                  <p>
                    <strong className="text-primary-text">Latest Saved District Assessment:</strong>{" "}
                    #{selectedDistrict.latest_assessment.id} ({selectedDistrict.latest_assessment.assessment_mode}) —{" "}
                    {selectedDistrict.latest_assessment.risk_zone} ({selectedDistrict.latest_assessment.risk_category}) ·{" "}
                    <a href="/app/assessments" className="font-semibold text-primary hover:underline">
                      View assessments
                    </a>
                  </p>
                )}
              </div>
            </Card>
          )}
        </div>
      </div>

      {/* Selected District 24h Persisted Forecast Timeline */}
      {selectedDistrict && (
        <Card className="mt-6 min-w-0 p-5 sm:p-6">
          <div className="flex flex-wrap items-center justify-between gap-2">
            <div>
              <h3 className="font-semibold text-primary-text">
                {selectedDistrict.district_name} — Hourly Open-Meteo Forecast Timeline
              </h3>
              <p className="mt-0.5 text-xs text-secondary-text">
                Persisted interior-grid spatial forecasts ({selectedDistrict.data_class} class) — upcoming hours.
              </p>
            </div>
            <Badge variant="cyan">{timeline.length} hours</Badge>
          </div>
          {timeline.length === 0 ? (
            <p className="mt-3 text-xs text-secondary-text">
              No hourly forecast timeline rows are currently persisted for {selectedDistrict.district_name}.
            </p>
          ) : (
            <div
              role="region"
              aria-label="Hourly district forecast timeline"
              tabIndex={0}
              className="mt-4 overflow-x-auto"
            >
              <table className="w-full text-left text-xs">
                <thead>
                  <tr className="border-b border-border-subtle text-muted-text">
                    <th className="py-2 pr-4">Valid Time</th>
                    <th className="py-2 pr-4">Condition</th>
                    <th className="py-2 pr-4">Temp</th>
                    <th className="py-2 pr-4">Apparent</th>
                    <th className="py-2 pr-4">Humidity</th>
                    <th className="py-2 pr-4">Wind</th>
                    <th className="py-2">Precipitation</th>
                  </tr>
                </thead>
                <tbody>
                  {timeline.map((pt) => (
                    <tr key={pt.valid_at} className="border-b border-border-subtle/70">
                      <td className="whitespace-nowrap py-2 pr-4 font-mono text-[11px] text-primary-text">
                        {formatDate(pt.valid_at)}
                      </td>
                      <td className="py-2 pr-4 text-primary-text">
                        {pt.weather_condition ?? "—"}
                        {pt.weather_code != null ? ` (${pt.weather_code})` : ""}
                      </td>
                      <td className="py-2 pr-4 font-semibold text-primary-text">
                        {pt.temperature_c != null ? `${pt.temperature_c.toFixed(1)} °C` : "—"}
                      </td>
                      <td className="py-2 pr-4 text-secondary-text">
                        {pt.apparent_temperature_c != null ? `${pt.apparent_temperature_c.toFixed(1)} °C` : "—"}
                      </td>
                      <td className="py-2 pr-4 text-secondary-text">
                        {pt.relative_humidity_percent != null ? `${pt.relative_humidity_percent.toFixed(0)}%` : "—"}
                      </td>
                      <td className="py-2 pr-4 text-secondary-text">
                        {pt.wind_speed_kmh != null ? `${pt.wind_speed_kmh.toFixed(1)} km/h` : "—"}
                        {pt.wind_direction_compass ? ` ${pt.wind_direction_compass}` : ""}
                      </td>
                      <td className="py-2 text-secondary-text">
                        {pt.precipitation_mm != null ? `${pt.precipitation_mm.toFixed(2)} mm` : "—"}
                      </td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
          )}
        </Card>
      )}
    </>
  );
}
