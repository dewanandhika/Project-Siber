import { useEffect, useMemo, useState } from "react";
import {
  FileDown, Calendar, Sparkles, ShieldAlert, TrendingUp, MapPin,
  Zap, AlertTriangle, Radio, Loader2, FileText,
} from "lucide-react";
import { toast } from "sonner";
import api, { API, formatApiError } from "@/lib/api";
import { Button } from "@/components/ui/button";
import { Input } from "@/components/ui/input";
import { Label } from "@/components/ui/label";

const SEV_COLOR = {
  Critical: "text-red-400 border-red-500/40 bg-red-500/10",
  High: "text-orange-400 border-orange-500/40 bg-orange-500/10",
  Medium: "text-yellow-400 border-yellow-500/40 bg-yellow-500/10",
  Low: "text-blue-400 border-blue-500/40 bg-blue-500/10",
};

function isoDate(d) {
  return d.toISOString().slice(0, 10);
}

function StatChip({ label, value, tone = "cyan" }) {
  const tones = {
    cyan: "border-cyan-500/30 bg-cyan-500/5 text-cyan-400",
    red: "border-red-500/30 bg-red-500/5 text-red-400",
    orange: "border-orange-500/30 bg-orange-500/5 text-orange-400",
    emerald: "border-emerald-500/30 bg-emerald-500/5 text-emerald-400",
  };
  return (
    <div className={`border rounded p-3 ${tones[tone]}`}>
      <div className="mono text-[10px] uppercase tracking-widest text-slate-400">{label}</div>
      <div className="mono text-2xl font-bold text-slate-50 mt-1">{value}</div>
    </div>
  );
}

const PRESETS = [
  { label: "7 Hari", days: 6 },
  { label: "14 Hari", days: 13 },
  { label: "30 Hari", days: 29 },
];

export default function ReportsPage() {
  const today = new Date();
  const [end, setEnd] = useState(isoDate(today));
  const [start, setStart] = useState(isoDate(new Date(today.getTime() - 6 * 86400000)));
  const [preview, setPreview] = useState(null);
  const [loading, setLoading] = useState(false);
  const [downloading, setDownloading] = useState(false);

  const loadPreview = async () => {
    setLoading(true);
    try {
      const { data } = await api.get("/reports/executive/preview", {
        params: { start_date: start, end_date: end },
      });
      setPreview(data);
    } catch (e) {
      toast.error(formatApiError(e.response?.data?.detail) || "Gagal memuat preview");
    }
    setLoading(false);
  };

  useEffect(() => { loadPreview(); /* eslint-disable-next-line */ }, []);

  const applyPreset = (days) => {
    const t = new Date();
    setEnd(isoDate(t));
    setStart(isoDate(new Date(t.getTime() - days * 86400000)));
  };

  const download = async () => {
    setDownloading(true);
    try {
      const token = localStorage.getItem("ceid_token");
      const url = `${API}/reports/executive?start_date=${start}&end_date=${end}`;
      const r = await fetch(url, {
        headers: { Authorization: `Bearer ${token}` },
        credentials: "include",
      });
      if (!r.ok) throw new Error("Gagal");
      const blob = await r.blob();
      const u = URL.createObjectURL(blob);
      const a = document.createElement("a");
      a.href = u;
      a.download = `CEID-Executive-Report-${start.replaceAll("-", "")}-${end.replaceAll("-", "")}.pdf`;
      a.click();
      URL.revokeObjectURL(u);
      toast.success("Report berhasil diunduh");
    } catch (e) {
      toast.error("Gagal mengunduh PDF");
    }
    setDownloading(false);
  };

  const resolveRate = useMemo(() => {
    if (!preview?.stats?.total) return 0;
    return Math.round((preview.stats.resolved / preview.stats.total) * 100);
  }, [preview]);

  return (
    <div className="space-y-4" data-testid="reports-page">
      <div className="flex flex-col sm:flex-row sm:items-center gap-3">
        <div>
          <h1 className="mono text-xl font-bold text-slate-100 tracking-tight">Intelligence Report</h1>
          <div className="mono text-[11px] uppercase tracking-widest text-slate-500 mt-1">
            Executive Cyber Report · Ready to brief
          </div>
        </div>
        <div className="sm:ml-auto flex gap-2">
          <Button
            data-testid="download-pdf-btn"
            onClick={download}
            disabled={downloading || !preview}
            className="mono text-xs uppercase tracking-widest bg-cyan-500 hover:bg-cyan-400 text-slate-950 min-w-[180px]"
          >
            {downloading ? <Loader2 className="w-4 h-4 mr-1.5 animate-spin" /> : <FileDown className="w-4 h-4 mr-1.5" />}
            {downloading ? "Menyiapkan..." : "Download PDF Report"}
          </Button>
        </div>
      </div>

      {/* Period selector */}
      <div className="border border-slate-800 bg-slate-900/40 rounded-lg p-4">
        <div className="flex flex-wrap items-end gap-3">
          <div>
            <Label className="mono text-[10px] uppercase tracking-widest text-slate-400 flex items-center gap-1.5">
              <Calendar className="w-3 h-3" /> Periode Awal
            </Label>
            <Input
              data-testid="report-start"
              type="date"
              value={start}
              onChange={(e) => setStart(e.target.value)}
              className="mt-1 bg-slate-950/60 border-slate-800 mono text-sm text-slate-200"
            />
          </div>
          <div>
            <Label className="mono text-[10px] uppercase tracking-widest text-slate-400">Periode Akhir</Label>
            <Input
              data-testid="report-end"
              type="date"
              value={end}
              onChange={(e) => setEnd(e.target.value)}
              className="mt-1 bg-slate-950/60 border-slate-800 mono text-sm text-slate-200"
            />
          </div>
          <div className="flex gap-1.5">
            {PRESETS.map((p) => (
              <button
                key={p.label}
                data-testid={`preset-${p.days + 1}d`}
                onClick={() => applyPreset(p.days)}
                className="mono text-[10px] uppercase tracking-widest px-3 py-2 rounded border border-slate-800 hover:border-cyan-500/50 bg-slate-950/60 text-slate-400 hover:text-cyan-400"
              >
                {p.label}
              </button>
            ))}
          </div>
          <Button
            data-testid="refresh-preview-btn"
            onClick={loadPreview}
            variant="outline"
            className="mono text-xs uppercase tracking-widest border-slate-700 bg-slate-900 hover:bg-slate-800 text-slate-200 ml-auto"
          >
            {loading ? <Loader2 className="w-4 h-4 mr-1.5 animate-spin" /> : <Sparkles className="w-4 h-4 mr-1.5" />}
            Refresh Preview
          </Button>
        </div>
      </div>

      {/* Preview */}
      {!preview && (
        <div className="mono text-slate-500 text-sm blink-dot">LOADING PREVIEW...</div>
      )}
      {preview && (
        <div className="border border-slate-800 bg-slate-900/40 rounded-lg overflow-hidden">
          {/* Report header preview */}
          <div className="border-b border-cyan-500/30 p-6 bg-gradient-to-br from-slate-950 to-slate-900 relative overflow-hidden">
            <div className="absolute inset-0 cyber-grid opacity-30" />
            <div className="relative">
              <div className="mono text-[10px] uppercase tracking-widest text-cyan-400 font-bold">// EXECUTIVE CYBER REPORT</div>
              <h2 className="mono text-2xl font-bold text-slate-50 mt-1 tracking-tight">Situasi Keamanan Siber</h2>
              <div className="mono text-xs text-slate-400 mt-1">
                Periode {new Date(preview.period.start).toLocaleDateString("id-ID", { day: "2-digit", month: "short", year: "numeric" })}
                {" — "}
                {new Date(preview.period.end).toLocaleDateString("id-ID", { day: "2-digit", month: "short", year: "numeric" })}
              </div>
              <div className="h-px bg-gradient-to-r from-cyan-400/60 via-blue-500/60 to-transparent mt-4" />
            </div>
          </div>

          {/* Stats */}
          <div className="p-6 space-y-6">
            <div>
              <div className="mono text-[11px] uppercase tracking-widest text-cyan-400 font-semibold mb-3 flex items-center gap-1.5">
                <span className="text-slate-500">01</span> Ringkasan Situasi
              </div>
              <div className="grid grid-cols-2 md:grid-cols-4 gap-3">
                <StatChip label="Total Insiden" value={preview.stats.total} tone="cyan" />
                <StatChip label="Kasus Aktif" value={preview.stats.active} tone="orange" />
                <StatChip label="Kasus Selesai" value={preview.stats.resolved} tone="emerald" />
                <StatChip label="Ancaman Kritis" value={preview.stats.critical} tone="red" />
              </div>
              <div className="mt-3 text-sm text-slate-300">
                Selama periode ini, terdeteksi <b className="text-slate-100">{preview.stats.total} insiden</b> dengan
                tingkat penyelesaian <b className="text-emerald-400">{resolveRate}%</b>.
                {preview.alerts.length > 0 && (
                  <> Sistem Early Warning mengangkat <b className="text-red-400">{preview.alerts.length} peringatan</b>.</>
                )}
              </div>
            </div>

            {/* Top Incidents */}
            <div>
              <div className="mono text-[11px] uppercase tracking-widest text-cyan-400 font-semibold mb-3 flex items-center gap-1.5">
                <span className="text-slate-500">02</span> Ancaman Utama
              </div>
              {preview.top_incidents.length === 0 ? (
                <div className="mono text-xs text-slate-500">Tidak ada ancaman Critical/High pada periode ini.</div>
              ) : (
                <div className="border border-slate-800 rounded overflow-hidden">
                  <table className="w-full">
                    <thead className="bg-slate-950/60">
                      <tr>
                        {["#", "Judul", "Kategori", "Severity", "Wilayah", "Status"].map((h) => (
                          <th key={h} className="px-3 py-2 text-left mono text-[10px] uppercase tracking-widest text-slate-500">{h}</th>
                        ))}
                      </tr>
                    </thead>
                    <tbody>
                      {preview.top_incidents.map((inc, idx) => (
                        <tr key={inc.id} className="border-t border-slate-800">
                          <td className="px-3 py-2 mono text-xs text-slate-500">{idx + 1}</td>
                          <td className="px-3 py-2 text-xs text-slate-200 mono">{inc.title}</td>
                          <td className="px-3 py-2 mono text-[10px] text-slate-400 uppercase tracking-wider">{inc.category}</td>
                          <td className="px-3 py-2">
                            <span className={`mono text-[10px] uppercase tracking-widest font-bold px-2 py-0.5 rounded border ${SEV_COLOR[inc.severity]}`}>
                              {inc.severity}
                            </span>
                          </td>
                          <td className="px-3 py-2 mono text-xs text-slate-300">{inc.region}</td>
                          <td className="px-3 py-2 mono text-[10px] uppercase tracking-widest text-slate-400">{inc.status}</td>
                        </tr>
                      ))}
                    </tbody>
                  </table>
                </div>
              )}
            </div>

            {/* Statistics */}
            <div>
              <div className="mono text-[11px] uppercase tracking-widest text-cyan-400 font-semibold mb-3 flex items-center gap-1.5">
                <span className="text-slate-500">03</span> Statistik & Tren
              </div>
              <div className="grid grid-cols-1 md:grid-cols-2 gap-4">
                <div className="border border-slate-800 rounded p-3 bg-slate-950/40">
                  <div className="mono text-[10px] uppercase tracking-widest text-slate-400 mb-2 flex items-center gap-1.5">
                    <TrendingUp className="w-3 h-3 text-cyan-400" /> Top Kategori
                  </div>
                  <div className="space-y-1.5">
                    {[...preview.stats.categories].sort((a, b) => b.value - a.value).slice(0, 5).map((c, i) => {
                      const max = preview.stats.categories.reduce((m, x) => Math.max(m, x.value), 1);
                      return (
                        <div key={c.name} className="flex items-center gap-2">
                          <div className="mono text-[10px] text-slate-500 w-4">{i + 1}</div>
                          <div className="flex-1">
                            <div className="flex justify-between mono text-[11px]">
                              <span className="text-slate-300">{c.name}</span>
                              <span className="text-cyan-400">{c.value}</span>
                            </div>
                            <div className="h-1 bg-slate-800 rounded mt-0.5 overflow-hidden">
                              <div className="h-full bg-gradient-to-r from-cyan-400 to-blue-500" style={{ width: `${(c.value / max) * 100}%` }} />
                            </div>
                          </div>
                        </div>
                      );
                    })}
                  </div>
                </div>
                <div className="border border-slate-800 rounded p-3 bg-slate-950/40">
                  <div className="mono text-[10px] uppercase tracking-widest text-slate-400 mb-2 flex items-center gap-1.5">
                    <MapPin className="w-3 h-3 text-cyan-400" /> Top Wilayah
                  </div>
                  <div className="space-y-1.5">
                    {preview.stats.regions.slice(0, 5).map((r, i) => {
                      const max = preview.stats.regions[0]?.value || 1;
                      return (
                        <div key={r.name} className="flex items-center gap-2">
                          <div className="mono text-[10px] text-slate-500 w-4">{i + 1}</div>
                          <div className="flex-1">
                            <div className="flex justify-between mono text-[11px]">
                              <span className="text-slate-300">{r.name}</span>
                              <span className="text-cyan-400">{r.value}</span>
                            </div>
                            <div className="h-1 bg-slate-800 rounded mt-0.5 overflow-hidden">
                              <div className="h-full bg-gradient-to-r from-cyan-400 to-blue-500" style={{ width: `${(r.value / max) * 100}%` }} />
                            </div>
                          </div>
                        </div>
                      );
                    })}
                  </div>
                </div>
              </div>
            </div>

            {/* Alerts */}
            {preview.alerts.length > 0 && (
              <div>
                <div className="mono text-[11px] uppercase tracking-widest text-cyan-400 font-semibold mb-3 flex items-center gap-1.5">
                  <span className="text-slate-500">04</span> Peringatan Early Warning
                </div>
                <div className="space-y-2">
                  {preview.alerts.map((a) => (
                    <div key={a.id} className={`border rounded p-3 ${a.level === "critical" ? "border-red-500/40 bg-red-500/10" : "border-orange-500/40 bg-orange-500/10"}`}>
                      <div className={`mono text-[11px] uppercase tracking-widest font-bold ${a.level === "critical" ? "text-red-400" : "text-orange-400"} flex items-center gap-1.5`}>
                        <AlertTriangle className="w-3 h-3" /> {a.title}
                      </div>
                      <div className="text-xs text-slate-300 mt-1">{a.message}</div>
                    </div>
                  ))}
                </div>
              </div>
            )}

            {/* Recommendations note */}
            <div className="border border-red-500/40 bg-red-950/30 rounded p-4 text-center">
              <div className="mono text-[10px] uppercase tracking-widest text-red-400 font-bold">
                CLASSIFIED — FOR EXECUTIVE BRIEFING ONLY
              </div>
              <div className="mono text-[10px] text-slate-500 mt-1">
                PDF akan berisi rekomendasi tindakan otomatis berdasarkan analisis data di atas.
              </div>
            </div>
          </div>
        </div>
      )}
    </div>
  );
}
