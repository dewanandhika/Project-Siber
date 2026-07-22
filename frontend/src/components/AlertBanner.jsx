import { AlertTriangle, ShieldAlert, ShieldCheck } from "lucide-react";

const CFG = {
  critical: { icon: AlertTriangle, color: "red", ring: "border-red-500/50", bg: "bg-red-500/10", text: "text-red-400", label: "CRITICAL" },
  high: { icon: ShieldAlert, color: "orange", ring: "border-orange-500/50", bg: "bg-orange-500/10", text: "text-orange-400", label: "HIGH" },
  medium: { icon: ShieldCheck, color: "yellow", ring: "border-yellow-500/50", bg: "bg-yellow-500/10", text: "text-yellow-400", label: "MEDIUM" },
};

export default function AlertBanner({ alerts }) {
  if (!alerts || alerts.length === 0) {
    return (
      <div
        data-testid="alert-banner-empty"
        className="border border-emerald-500/30 bg-emerald-500/5 rounded-lg p-4 flex items-center gap-3"
      >
        <div className="w-9 h-9 rounded border border-emerald-500/40 bg-emerald-500/10 flex items-center justify-center">
          <ShieldCheck className="w-5 h-5 text-emerald-400" />
        </div>
        <div>
          <div className="mono text-[11px] uppercase tracking-widest text-emerald-400 font-bold">STATUS: CLEAR</div>
          <div className="text-xs text-slate-400 mt-0.5">Tidak ada anomali kritikal terdeteksi dalam 24 jam terakhir.</div>
        </div>
      </div>
    );
  }

  const top = alerts[0];
  const cfg = CFG[top.level] || CFG.medium;
  const Icon = cfg.icon;

  return (
    <div
      data-testid="alert-banner"
      className={`relative border ${cfg.ring} ${cfg.bg} rounded-lg p-4 overflow-hidden`}
    >
      <div className="flex items-start gap-3">
        <div className={`w-9 h-9 rounded border ${cfg.ring} ${cfg.bg} flex items-center justify-center shrink-0 ${top.level === "critical" ? "pulse-critical" : ""}`}>
          <Icon className={`w-5 h-5 ${cfg.text}`} />
        </div>
        <div className="flex-1 min-w-0">
          <div className={`mono text-[11px] uppercase tracking-widest font-bold ${cfg.text} flex items-center gap-2`}>
            <span className="w-1.5 h-1.5 rounded-full bg-current blink-dot" />
            {top.title}
          </div>
          <div className="text-sm text-slate-200 mt-1">{top.message}</div>
          {alerts.length > 1 && (
            <div className="mt-3 flex flex-wrap gap-2">
              {alerts.slice(1, 4).map((a) => (
                <div key={a.id} className="mono text-[10px] uppercase tracking-widest px-2 py-1 rounded bg-slate-900/60 border border-slate-800 text-slate-400">
                  <span className={CFG[a.level]?.text || "text-slate-400"}>+</span> {a.title}
                </div>
              ))}
              {alerts.length > 4 && (
                <div className="mono text-[10px] uppercase tracking-widest px-2 py-1 rounded bg-slate-900/60 border border-slate-800 text-slate-500">
                  +{alerts.length - 4} lainnya
                </div>
              )}
            </div>
          )}
        </div>
      </div>
    </div>
  );
}
