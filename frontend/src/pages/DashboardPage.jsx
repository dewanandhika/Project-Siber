import { useEffect, useState } from "react";
import { LineChart, Line, XAxis, YAxis, CartesianGrid, Tooltip, ResponsiveContainer, BarChart, Bar, PieChart, Pie, Cell, Legend, Area, AreaChart } from "recharts";
import { Activity, AlertTriangle, CheckCircle2, Flame, MapPin, Radio, TrendingUp, Zap } from "lucide-react";
import api from "@/lib/api";
import AlertBanner from "@/components/AlertBanner";

const SEVERITY_COLOR = {
  Critical: "#ef4444",
  High: "#f97316",
  Medium: "#eab308",
  Low: "#3b82f6",
};

const CAT_COLORS = ["#06b6d4", "#3b82f6", "#8b5cf6", "#ec4899", "#f97316", "#eab308", "#22c55e", "#ef4444"];

function StatCard({ label, value, icon: Icon, tone = "cyan", sub, testId }) {
  const tones = {
    cyan: "border-cyan-500/30 bg-cyan-500/5 text-cyan-400",
    red: "border-red-500/30 bg-red-500/5 text-red-400",
    emerald: "border-emerald-500/30 bg-emerald-500/5 text-emerald-400",
    orange: "border-orange-500/30 bg-orange-500/5 text-orange-400",
    slate: "border-slate-700 bg-slate-800/40 text-slate-300",
  };
  return (
    <div data-testid={testId} className={`relative border rounded-lg p-4 ${tones[tone]}`}>
      <div className="flex items-start justify-between">
        <div className="mono text-[10px] uppercase tracking-widest text-slate-400">{label}</div>
        <div className={`w-8 h-8 rounded border flex items-center justify-center ${tones[tone]}`}>
          <Icon className="w-4 h-4" />
        </div>
      </div>
      <div className="mono text-3xl font-bold text-slate-50 mt-3 tracking-tight">{value}</div>
      {sub && <div className="mono text-[10px] uppercase tracking-widest text-slate-500 mt-1">{sub}</div>}
    </div>
  );
}

function ChartCard({ title, subtitle, children, className = "", right = null, testId }) {
  return (
    <div data-testid={testId} className={`border border-slate-800 bg-slate-900/40 rounded-lg p-4 ${className}`}>
      <div className="flex items-start justify-between mb-3">
        <div>
          <div className="mono text-[11px] uppercase tracking-widest text-cyan-400 font-semibold">{title}</div>
          {subtitle && <div className="text-xs text-slate-500 mt-0.5">{subtitle}</div>}
        </div>
        {right}
      </div>
      {children}
    </div>
  );
}

const tooltipStyle = {
  backgroundColor: "hsl(222 47% 7%)",
  border: "1px solid hsl(217 33% 17%)",
  borderRadius: 6,
  fontFamily: "'JetBrains Mono', monospace",
  fontSize: 12,
};

export default function DashboardPage() {
  const [stats, setStats] = useState(null);
  const [alerts, setAlerts] = useState([]);

  useEffect(() => {
    const load = async () => {
      try {
        const [s, a] = await Promise.all([api.get("/dashboard/stats"), api.get("/dashboard/alerts")]);
        setStats(s.data);
        setAlerts(a.data.alerts);
      } catch { /* ignore */ }
    };
    load();
  }, []);

  if (!stats) {
    return <div className="mono text-slate-500 text-sm blink-dot">LOADING TELEMETRY...</div>;
  }

  return (
    <div className="space-y-6" data-testid="dashboard-page">
      {/* Alert banner */}
      <AlertBanner alerts={alerts} />

      {/* Stat cards */}
      <div className="grid grid-cols-1 sm:grid-cols-2 lg:grid-cols-4 gap-4">
        <StatCard testId="stat-today" label="Laporan Hari Ini" value={stats.total_today} icon={Radio} tone="cyan" sub="24H Window" />
        <StatCard testId="stat-active" label="Kasus Aktif" value={stats.active} icon={Activity} tone="orange" sub="Being Handled" />
        <StatCard testId="stat-resolved" label="Kasus Selesai" value={stats.resolved} icon={CheckCircle2} tone="emerald" sub="Closed" />
        <StatCard testId="stat-critical" label="Ancaman Kritis" value={stats.critical} icon={Flame} tone="red" sub="Immediate Attention" />
      </div>

      {/* Charts row 1 */}
      <div className="grid grid-cols-1 lg:grid-cols-3 gap-4">
        <ChartCard testId="chart-trend" className="lg:col-span-2" title="Tren Serangan Siber" subtitle="14 hari terakhir · Total vs Critical" right={
          <div className="mono text-[10px] uppercase tracking-widest text-slate-500 flex items-center gap-1">
            <TrendingUp className="w-3 h-3 text-cyan-400" /> Live
          </div>
        }>
          <ResponsiveContainer width="100%" height={260}>
            <AreaChart data={stats.trend} margin={{ top: 10, right: 5, left: -20, bottom: 0 }}>
              <defs>
                <linearGradient id="totalGrad" x1="0" y1="0" x2="0" y2="1">
                  <stop offset="0%" stopColor="#06b6d4" stopOpacity={0.55} />
                  <stop offset="100%" stopColor="#06b6d4" stopOpacity={0.02} />
                </linearGradient>
                <linearGradient id="critGrad" x1="0" y1="0" x2="0" y2="1">
                  <stop offset="0%" stopColor="#ef4444" stopOpacity={0.5} />
                  <stop offset="100%" stopColor="#ef4444" stopOpacity={0.02} />
                </linearGradient>
              </defs>
              <CartesianGrid strokeDasharray="3 3" stroke="#1e293b" />
              <XAxis dataKey="date" stroke="#64748b" tick={{ fontSize: 10, fontFamily: "JetBrains Mono" }} />
              <YAxis stroke="#64748b" tick={{ fontSize: 10, fontFamily: "JetBrains Mono" }} />
              <Tooltip contentStyle={tooltipStyle} labelStyle={{ color: "#06b6d4" }} />
              <Area type="monotone" dataKey="count" stroke="#06b6d4" strokeWidth={2} fill="url(#totalGrad)" name="Total" />
              <Area type="monotone" dataKey="critical" stroke="#ef4444" strokeWidth={2} fill="url(#critGrad)" name="Critical" />
            </AreaChart>
          </ResponsiveContainer>
        </ChartCard>

        <ChartCard testId="chart-severity" title="Distribusi Severity" subtitle="Berdasarkan tingkat risiko">
          <ResponsiveContainer width="100%" height={260}>
            <PieChart>
              <Pie
                data={stats.severity}
                dataKey="value"
                nameKey="name"
                innerRadius={55}
                outerRadius={90}
                paddingAngle={2}
                stroke="#020617"
                strokeWidth={2}
              >
                {stats.severity.map((entry, idx) => (
                  <Cell key={idx} fill={SEVERITY_COLOR[entry.name]} />
                ))}
              </Pie>
              <Tooltip contentStyle={tooltipStyle} />
              <Legend wrapperStyle={{ fontFamily: "JetBrains Mono", fontSize: 10, color: "#94a3b8" }} />
            </PieChart>
          </ResponsiveContainer>
        </ChartCard>
      </div>

      {/* Charts row 2 */}
      <div className="grid grid-cols-1 lg:grid-cols-3 gap-4">
        <ChartCard testId="chart-regions" className="lg:col-span-2" title="Wilayah Aktivitas Tertinggi" subtitle="Top 8 kota di Indonesia" right={<MapPin className="w-3.5 h-3.5 text-cyan-400" />}>
          <ResponsiveContainer width="100%" height={280}>
            <BarChart data={stats.regions} layout="vertical" margin={{ top: 5, right: 10, left: 20, bottom: 5 }}>
              <CartesianGrid strokeDasharray="3 3" stroke="#1e293b" horizontal={false} />
              <XAxis type="number" stroke="#64748b" tick={{ fontSize: 10, fontFamily: "JetBrains Mono" }} />
              <YAxis dataKey="name" type="category" stroke="#94a3b8" tick={{ fontSize: 11, fontFamily: "JetBrains Mono" }} width={80} />
              <Tooltip contentStyle={tooltipStyle} cursor={{ fill: "#0f172a" }} />
              <Bar dataKey="value" radius={[0, 4, 4, 0]} fill="#06b6d4">
                {stats.regions.map((_, i) => (
                  <Cell key={i} fill={`rgba(6, 182, 212, ${1 - i * 0.08})`} />
                ))}
              </Bar>
            </BarChart>
          </ResponsiveContainer>
        </ChartCard>

        <ChartCard testId="chart-platforms" title="Platform Sumber" subtitle="Kanal ancaman terbanyak" right={<Zap className="w-3.5 h-3.5 text-cyan-400" />}>
          <ResponsiveContainer width="100%" height={280}>
            <BarChart data={stats.platforms} margin={{ top: 5, right: 5, left: -20, bottom: 5 }}>
              <CartesianGrid strokeDasharray="3 3" stroke="#1e293b" vertical={false} />
              <XAxis dataKey="name" stroke="#64748b" tick={{ fontSize: 9, fontFamily: "JetBrains Mono" }} angle={-25} textAnchor="end" height={55} interval={0} />
              <YAxis stroke="#64748b" tick={{ fontSize: 10, fontFamily: "JetBrains Mono" }} />
              <Tooltip contentStyle={tooltipStyle} cursor={{ fill: "#0f172a" }} />
              <Bar dataKey="value" radius={[4, 4, 0, 0]}>
                {stats.platforms.map((_, i) => (
                  <Cell key={i} fill={CAT_COLORS[i % CAT_COLORS.length]} />
                ))}
              </Bar>
            </BarChart>
          </ResponsiveContainer>
        </ChartCard>
      </div>

      {/* Category breakdown heatmap-style */}
      <ChartCard testId="chart-categories" title="Kategori Ancaman" subtitle="Intensitas per kategori · heatmap indikator">
        <div className="grid grid-cols-2 sm:grid-cols-4 gap-3">
          {stats.categories.map((c, i) => {
            const max = Math.max(...stats.categories.map((x) => x.value), 1);
            const intensity = c.value / max;
            const opacity = 0.15 + intensity * 0.65;
            return (
              <div
                key={c.name}
                data-testid={`cat-tile-${c.name.toLowerCase().replace(/\s+/g, "-")}`}
                className="relative border border-slate-800 rounded p-3 overflow-hidden"
                style={{ background: `rgba(6, 182, 212, ${opacity * 0.35})` }}
              >
                <div className="mono text-[10px] uppercase tracking-widest text-slate-300 truncate">{c.name}</div>
                <div className="mono text-2xl font-bold text-slate-50 mt-1">{c.value}</div>
                <div className="mt-2 h-1 bg-slate-800 rounded overflow-hidden">
                  <div className="h-full bg-gradient-to-r from-cyan-400 to-blue-500" style={{ width: `${intensity * 100}%` }} />
                </div>
              </div>
            );
          })}
        </div>
      </ChartCard>
    </div>
  );
}
