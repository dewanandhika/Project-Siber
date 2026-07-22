import { useEffect, useMemo, useState } from "react";
import { MapContainer, TileLayer, CircleMarker, Popup, Tooltip } from "react-leaflet";
import "leaflet/dist/leaflet.css";
import { Radio, MapPin } from "lucide-react";
import api from "@/lib/api";
import { useTheme } from "@/lib/theme";

const SEVERITY_COLOR = {
  Critical: "#ef4444",
  High: "#f97316",
  Medium: "#eab308",
  Low: "#3b82f6",
};

const SEV_RADIUS = { Critical: 12, High: 10, Medium: 8, Low: 6 };

export default function MapPage() {
  const [threats, setThreats] = useState([]);
  const [filter, setFilter] = useState("all");
  const { isDark } = useTheme();

  useEffect(() => {
    api.get("/threats").then(({ data }) => setThreats(data));
  }, []);

  const filtered = useMemo(() =>
    filter === "all" ? threats : threats.filter((t) => t.severity === filter),
    [filter, threats]
  );

  const stats = useMemo(() => {
    const s = { Critical: 0, High: 0, Medium: 0, Low: 0 };
    threats.forEach((t) => { if (s[t.severity] !== undefined) s[t.severity]++; });
    return s;
  }, [threats]);

  return (
    <div className="space-y-4" data-testid="map-page">
      <div className="flex items-center gap-3 flex-wrap">
        <div>
          <h1 className="mono text-xl font-bold text-slate-100 tracking-tight">Digital Threat Map</h1>
          <div className="mono text-[11px] uppercase tracking-widest text-slate-500 mt-1">
            Persebaran ancaman siber · {filtered.length} titik aktif
          </div>
        </div>
        <div className="ml-auto flex gap-1.5 flex-wrap">
          <button
            data-testid="map-filter-all"
            onClick={() => setFilter("all")}
            className={`mono text-[10px] uppercase tracking-widest px-3 py-1.5 rounded border ${filter === "all" ? "bg-cyan-500/20 border-cyan-500/50 text-cyan-300" : "bg-slate-900/60 border-slate-800 text-slate-400 hover:border-slate-700"}`}
          >
            All ({threats.length})
          </button>
          {["Critical", "High", "Medium", "Low"].map((s) => (
            <button
              key={s}
              data-testid={`map-filter-${s.toLowerCase()}`}
              onClick={() => setFilter(s)}
              className={`mono text-[10px] uppercase tracking-widest px-3 py-1.5 rounded border flex items-center gap-1.5 ${filter === s ? "bg-slate-800 border-slate-600 text-slate-100" : "bg-slate-900/60 border-slate-800 text-slate-400 hover:border-slate-700"}`}
              style={filter === s ? { borderColor: SEVERITY_COLOR[s], color: SEVERITY_COLOR[s] } : {}}
            >
              <span className="w-2 h-2 rounded-full" style={{ background: SEVERITY_COLOR[s] }} />
              {s} ({stats[s]})
            </button>
          ))}
        </div>
      </div>

      <div className="relative border border-slate-800 rounded-lg overflow-hidden bg-slate-950" style={{ height: "calc(100vh - 220px)", minHeight: 500 }}>
        <MapContainer
          key={isDark ? "dark" : "light"}
          center={[-2.5, 118]}
          zoom={5}
          style={{ height: "100%", width: "100%" }}
          scrollWheelZoom
        >
          <TileLayer
            url={isDark
              ? "https://{s}.basemaps.cartocdn.com/dark_all/{z}/{x}/{y}{r}.png"
              : "https://{s}.basemaps.cartocdn.com/light_all/{z}/{x}/{y}{r}.png"}
            attribution='&copy; OpenStreetMap &copy; CARTO'
            subdomains="abcd"
            maxZoom={20}
          />
          {filtered.map((t) => (
            <CircleMarker
              key={t.id}
              center={[t.latitude, t.longitude]}
              radius={SEV_RADIUS[t.severity] || 6}
              pathOptions={{
                color: SEVERITY_COLOR[t.severity],
                fillColor: SEVERITY_COLOR[t.severity],
                fillOpacity: 0.55,
                weight: 2,
              }}
            >
              <Tooltip direction="top" offset={[0, -5]} opacity={1}>
                <div className="mono text-[10px]">
                  <div className="font-bold" style={{ color: SEVERITY_COLOR[t.severity] }}>{t.severity}</div>
                  <div>{t.title}</div>
                </div>
              </Tooltip>
              <Popup>
                <div className="mono text-xs space-y-1">
                  <div className="font-bold text-sm">{t.title}</div>
                  <div><span className="text-slate-500">Kategori:</span> {t.category}</div>
                  <div>
                    <span className="text-slate-500">Severity:</span>{" "}
                    <span style={{ color: SEVERITY_COLOR[t.severity], fontWeight: 700 }}>{t.severity}</span>
                  </div>
                  <div><span className="text-slate-500">Wilayah:</span> {t.region}</div>
                  <div><span className="text-slate-500">Platform:</span> {t.platform}</div>
                  <div><span className="text-slate-500">Status:</span> {t.status}</div>
                </div>
              </Popup>
            </CircleMarker>
          ))}
        </MapContainer>

        {/* Overlay HUD */}
        <div className="absolute top-3 left-3 z-[1000] bg-slate-950/85 backdrop-blur border border-slate-800 rounded p-2.5 pointer-events-none">
          <div className="mono text-[9px] uppercase tracking-widest text-cyan-400 flex items-center gap-1.5">
            <Radio className="w-3 h-3 blink-dot" /> Live Feed
          </div>
          <div className="mono text-[10px] text-slate-400 mt-1">
            Indonesia · {new Date().toLocaleTimeString("id-ID", { hour: "2-digit", minute: "2-digit" })} WIB
          </div>
        </div>

        <div className="absolute bottom-3 left-3 z-[1000] bg-slate-950/85 backdrop-blur border border-slate-800 rounded p-2.5">
          <div className="mono text-[9px] uppercase tracking-widest text-slate-500 mb-1.5 flex items-center gap-1"><MapPin className="w-3 h-3" /> Legend</div>
          <div className="flex flex-col gap-1">
            {["Critical", "High", "Medium", "Low"].map((s) => (
              <div key={s} className="flex items-center gap-2 mono text-[10px] text-slate-300">
                <span className="w-2.5 h-2.5 rounded-full" style={{ background: SEVERITY_COLOR[s] }} />
                {s}
              </div>
            ))}
          </div>
        </div>
      </div>
    </div>
  );
}
