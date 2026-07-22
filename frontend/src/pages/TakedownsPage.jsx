import { useEffect, useMemo, useState } from "react";
import {
  Plus, Search, Filter, Trash2, Edit3, Download, X, Eye, Clock,
  AlertTriangle, CheckCircle2, XCircle, RefreshCw, FileText, ExternalLink,
  ShieldCheck, Send, TrendingUp, Upload, FileUp, FileCheck2, Radar, Zap, Loader2,
} from "lucide-react";
import { toast } from "sonner";
import api, { API, formatApiError } from "@/lib/api";
import { useAuth } from "@/lib/auth";
import { Button } from "@/components/ui/button";
import { Input } from "@/components/ui/input";
import { Label } from "@/components/ui/label";
import { Textarea } from "@/components/ui/textarea";
import {
  Select, SelectContent, SelectItem, SelectTrigger, SelectValue,
} from "@/components/ui/select";
import {
  Dialog, DialogContent, DialogFooter, DialogHeader, DialogTitle,
} from "@/components/ui/dialog";
import {
  AlertDialog, AlertDialogAction, AlertDialogCancel, AlertDialogContent,
  AlertDialogDescription, AlertDialogFooter, AlertDialogHeader, AlertDialogTitle,
} from "@/components/ui/alert-dialog";

const STATUS_META = {
  draft: { label: "Draft", tone: "slate", bg: "bg-slate-500/10", border: "border-slate-500/40", text: "text-slate-300", icon: FileText },
  submitted: { label: "Diajukan ke Komdigi", tone: "blue", bg: "bg-blue-500/10", border: "border-blue-500/40", text: "text-blue-400", icon: Send },
  in_progress: { label: "Dalam Proses", tone: "yellow", bg: "bg-yellow-500/10", border: "border-yellow-500/40", text: "text-yellow-400", icon: Clock },
  taken_down: { label: "Berhasil Ditakedown", tone: "green", bg: "bg-emerald-500/10", border: "border-emerald-500/40", text: "text-emerald-400", icon: CheckCircle2 },
  rejected: { label: "Ditolak", tone: "red", bg: "bg-red-500/10", border: "border-red-500/40", text: "text-red-400", icon: XCircle },
  needs_retry: { label: "Perlu Tindakan Ulang", tone: "orange", bg: "bg-orange-500/10", border: "border-orange-500/40", text: "text-orange-400", icon: RefreshCw },
};

const EMPTY_FORM = {
  reporter: "",
  platform: "Instagram",
  category: "Judi Online",
  content_url: "",
  komdigi_ticket: "",
  description: "",
  notes: "",
  status: "draft",
};

function KpiCard({ label, value, sub, icon: Icon, tone = "cyan", testId }) {
  const tones = {
    cyan: "border-cyan-500/30 bg-cyan-500/5 text-cyan-400",
    red: "border-red-500/30 bg-red-500/5 text-red-400",
    emerald: "border-emerald-500/30 bg-emerald-500/5 text-emerald-400",
    yellow: "border-yellow-500/30 bg-yellow-500/5 text-yellow-400",
    blue: "border-blue-500/30 bg-blue-500/5 text-blue-400",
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

function StatusBadge({ status, testId }) {
  const meta = STATUS_META[status] || STATUS_META.draft;
  const Icon = meta.icon;
  return (
    <span data-testid={testId} className={`inline-flex items-center gap-1 mono text-[10px] uppercase tracking-widest font-bold px-2 py-0.5 rounded border ${meta.bg} ${meta.border} ${meta.text}`}>
      <Icon className="w-3 h-3" />
      {meta.label}
    </span>
  );
}

function AlertBar({ alerts }) {
  if (!alerts || alerts.length === 0) {
    return (
      <div data-testid="tk-alert-empty" className="border border-emerald-500/30 bg-emerald-500/5 rounded-lg p-4 flex items-center gap-3">
        <div className="w-9 h-9 rounded border border-emerald-500/40 bg-emerald-500/10 flex items-center justify-center">
          <ShieldCheck className="w-5 h-5 text-emerald-400" />
        </div>
        <div>
          <div className="mono text-[11px] uppercase tracking-widest text-emerald-400 font-bold">SLA CLEAR</div>
          <div className="text-xs text-slate-400 mt-0.5">Semua pengajuan takedown dalam batas waktu penyelesaian.</div>
        </div>
      </div>
    );
  }
  const top = alerts[0];
  const tone = top.level === "critical" ? { ring: "border-red-500/50", bg: "bg-red-500/10", text: "text-red-400", pulse: "pulse-critical" }
             : top.level === "high" ? { ring: "border-orange-500/50", bg: "bg-orange-500/10", text: "text-orange-400", pulse: "" }
             : { ring: "border-yellow-500/50", bg: "bg-yellow-500/10", text: "text-yellow-400", pulse: "" };
  return (
    <div data-testid="tk-alert-banner" className={`relative border ${tone.ring} ${tone.bg} rounded-lg p-4`}>
      <div className="flex items-start gap-3">
        <div className={`w-9 h-9 rounded border ${tone.ring} ${tone.bg} flex items-center justify-center shrink-0 ${tone.pulse}`}>
          <AlertTriangle className={`w-5 h-5 ${tone.text}`} />
        </div>
        <div className="flex-1 min-w-0">
          <div className={`mono text-[11px] uppercase tracking-widest font-bold ${tone.text} flex items-center gap-2`}>
            <span className="w-1.5 h-1.5 rounded-full bg-current blink-dot" />
            {top.title}
          </div>
          <div className="text-sm text-slate-200 mt-1">{top.message}</div>
          {alerts.length > 1 && (
            <div className="mt-3 flex flex-wrap gap-2">
              {alerts.slice(1, 4).map((a) => (
                <div key={a.id} className="mono text-[10px] uppercase tracking-widest px-2 py-1 rounded bg-slate-900/60 border border-slate-800 text-slate-400">
                  <span className={a.level === "critical" ? "text-red-400" : a.level === "high" ? "text-orange-400" : "text-yellow-400"}>+</span> {a.title}
                </div>
              ))}
            </div>
          )}
        </div>
      </div>
    </div>
  );
}

export default function TakedownsPage() {
  const { user } = useAuth();
  const canEdit = user?.role === "super_admin" || user?.role === "analyst";

  const [items, setItems] = useState([]);
  const [stats, setStats] = useState(null);
  const [alerts, setAlerts] = useState([]);
  const [loading, setLoading] = useState(true);
  const [ref, setRef] = useState({ takedown_statuses: [], takedown_categories: [], takedown_platforms: [] });

  const [search, setSearch] = useState("");
  const [fStatus, setFStatus] = useState("all");
  const [fPlatform, setFPlatform] = useState("all");
  const [fCategory, setFCategory] = useState("all");
  const [showOverdueOnly, setShowOverdueOnly] = useState(false);

  const [modalOpen, setModalOpen] = useState(false);
  const [editing, setEditing] = useState(null);
  const [form, setForm] = useState(EMPTY_FORM);
  const [saving, setSaving] = useState(false);

  const [deleteId, setDeleteId] = useState(null);

  // CSV Import state
  const [importOpen, setImportOpen] = useState(false);
  const [importFile, setImportFile] = useState(null);
  const [importing, setImporting] = useState(false);
  const [importResult, setImportResult] = useState(null);

  // URL Verify state
  const [verifyingId, setVerifyingId] = useState(null);
  const [batchOpen, setBatchOpen] = useState(false);
  const [batching, setBatching] = useState(false);
  const [batchResult, setBatchResult] = useState(null);

  const load = async () => {
    setLoading(true);
    try {
      const params = {};
      if (fStatus !== "all") params.status = fStatus;
      if (fPlatform !== "all") params.platform = fPlatform;
      if (fCategory !== "all") params.category = fCategory;
      if (showOverdueOnly) params.overdue = true;
      const [list, s, a] = await Promise.all([
        api.get("/takedowns", { params }),
        api.get("/takedowns/dashboard/stats"),
        api.get("/takedowns/dashboard/alerts"),
      ]);
      setItems(list.data);
      setStats(s.data);
      setAlerts(a.data.alerts);
    } catch (e) {
      toast.error("Gagal memuat data takedown");
    }
    setLoading(false);
  };

  useEffect(() => {
    api.get("/reference/options").then(({ data }) => setRef(data));
  }, []);

  useEffect(() => { load(); /* eslint-disable-next-line */ }, [fStatus, fPlatform, fCategory, showOverdueOnly]);

  const filtered = useMemo(() => {
    const s = search.trim().toLowerCase();
    if (!s) return items;
    return items.filter((t) =>
      t.report_number.toLowerCase().includes(s) ||
      t.reporter.toLowerCase().includes(s) ||
      t.platform.toLowerCase().includes(s) ||
      t.category.toLowerCase().includes(s) ||
      (t.content_url || "").toLowerCase().includes(s) ||
      (t.komdigi_ticket || "").toLowerCase().includes(s)
    );
  }, [search, items]);

  const openCreate = () => { setEditing(null); setForm(EMPTY_FORM); setModalOpen(true); };
  const openEdit = (t) => {
    setEditing(t);
    setForm({
      reporter: t.reporter, platform: t.platform, category: t.category,
      content_url: t.content_url, komdigi_ticket: t.komdigi_ticket || "",
      description: t.description || "", notes: t.notes || "", status: t.status,
    });
    setModalOpen(true);
  };

  const submit = async (e) => {
    e.preventDefault();
    setSaving(true);
    try {
      if (editing) {
        await api.put(`/takedowns/${editing.id}`, form);
        toast.success("Takedown diperbarui");
      } else {
        await api.post("/takedowns", form);
        toast.success("Takedown baru ditambahkan");
      }
      setModalOpen(false);
      load();
    } catch (e) {
      toast.error(formatApiError(e.response?.data?.detail) || "Gagal menyimpan");
    }
    setSaving(false);
  };

  const exportCsv = () => {
    const headers = ["No.Laporan", "Tanggal", "Pelapor", "Platform", "Kategori", "URL", "No.Komdigi", "Status", "Durasi(hari)"];
    const rows = filtered.map((t) => [
      t.report_number,
      new Date(t.created_at).toLocaleDateString("id-ID"),
      `"${t.reporter}"`,
      t.platform,
      t.category,
      `"${t.content_url}"`,
      t.komdigi_ticket || "-",
      STATUS_META[t.status]?.label || t.status,
      t.duration_days ?? "-",
    ]);
    const csv = [headers.join(","), ...rows.map((r) => r.join(","))].join("\n");
    const blob = new Blob([csv], { type: "text/csv" });
    const url = URL.createObjectURL(blob);
    const a = document.createElement("a");
    a.href = url;
    a.download = `CEID-Takedowns-${new Date().toISOString().slice(0, 10)}.csv`;
    a.click();
    URL.revokeObjectURL(url);
    toast.success(`Exported ${filtered.length} records`);
  };

  const doDelete = async () => {
    try {
      await api.delete(`/takedowns/${deleteId}`);
      toast.success("Takedown dihapus");
      setDeleteId(null);
      load();
    } catch (e) {
      toast.error(formatApiError(e.response?.data?.detail) || "Gagal menghapus");
    }
  };

  const openImport = () => {
    setImportFile(null);
    setImportResult(null);
    setImportOpen(true);
  };

  const pickImportFile = (e) => {
    const f = e.target.files?.[0];
    if (!f) return;
    const lower = f.name.toLowerCase();
    if (!lower.endsWith(".csv") && !lower.endsWith(".xlsx")) {
      toast.error("File harus berformat .csv atau .xlsx");
      return;
    }
    if (f.size > 10 * 1024 * 1024) {
      toast.error("File melebihi 10MB");
      return;
    }
    setImportFile(f);
    setImportResult(null);
  };

  const downloadTemplate = async (format = "csv") => {
    try {
      const token = localStorage.getItem("ceid_token");
      const endpoint = format === "xlsx" ? "/takedowns/template-xlsx" : "/takedowns/template";
      const r = await fetch(`${API}${endpoint}`, {
        headers: { Authorization: `Bearer ${token}` },
        credentials: "include",
      });
      if (!r.ok) throw new Error("Gagal");
      const blob = await r.blob();
      const u = URL.createObjectURL(blob);
      const a = document.createElement("a");
      a.href = u;
      a.download = `ceid-takedowns-template.${format}`;
      a.click();
      URL.revokeObjectURL(u);
      toast.success(`Template ${format.toUpperCase()} diunduh`);
    } catch {
      toast.error("Gagal mengunduh template");
    }
  };

  const doImport = async (dryRun = false) => {
    if (!importFile) return;
    setImporting(true);
    setImportResult(null);
    try {
      const fd = new FormData();
      fd.append("file", importFile);
      fd.append("dry_run", dryRun ? "true" : "false");
      const { data } = await api.post("/takedowns/import", fd, {
        headers: { "Content-Type": "multipart/form-data" },
      });
      setImportResult(data);
      if (!dryRun) {
        if (data.created > 0) {
          toast.success(`${data.created} data berhasil diimpor`);
          load();
        }
        if (data.skipped > 0) {
          toast.warning(`${data.skipped} baris di-skip karena error`);
        }
      } else {
        toast.info(`Validasi: ${data.valid_count} valid, ${data.skipped} error`);
      }
    } catch (e) {
      toast.error(formatApiError(e.response?.data?.detail) || "Gagal import");
    }
    setImporting(false);
  };

  const verifyOne = async (id) => {
    setVerifyingId(id);
    try {
      const { data } = await api.post(`/takedowns/${id}/verify`);
      if (data.auto_taken_down) {
        toast.success(`✓ URL tidak accessible — status otomatis di-set BERHASIL DITAKEDOWN`, { duration: 5000 });
      } else if (data.probe.is_down) {
        toast.info(`URL tidak accessible: ${data.probe.reason}`);
      } else {
        toast.info(`URL masih online: ${data.probe.reason}`);
      }
      load();
    } catch (e) {
      toast.error(formatApiError(e.response?.data?.detail) || "Gagal verifikasi");
    }
    setVerifyingId(null);
  };

  const verifyBatch = async () => {
    setBatching(true);
    setBatchResult(null);
    try {
      const { data } = await api.post("/takedowns/verify-batch", null, { params: { limit: 50 }, timeout: 120000 });
      setBatchResult(data);
      if (data.auto_taken_down > 0) {
        toast.success(`✓ ${data.auto_taken_down} URL tidak accessible — otomatis berhasil ditakedown`, { duration: 5000 });
      } else {
        toast.info(`${data.checked} URL diperiksa, tidak ada auto-takedown`);
      }
      load();
    } catch (e) {
      toast.error(formatApiError(e.response?.data?.detail) || "Gagal batch verify");
    }
    setBatching(false);
  };

  return (
    <div className="space-y-4" data-testid="takedowns-page">
      {/* Header */}
      <div className="flex flex-col sm:flex-row sm:items-center gap-3">
        <div>
          <h1 className="mono text-xl font-bold text-slate-100 tracking-tight">Cyber Takedown Monitoring</h1>
          <div className="mono text-[11px] uppercase tracking-widest text-slate-500 mt-1">
            Manajemen pengajuan pemblokiran konten ke Komdigi
          </div>
        </div>
        <div className="sm:ml-auto flex gap-2">
          <Button
            data-testid="tk-export-btn"
            variant="outline"
            onClick={exportCsv}
            className="mono text-xs uppercase tracking-widest border-slate-700 bg-slate-900 hover:bg-slate-800 text-slate-200"
          >
            <Download className="w-4 h-4 mr-1.5" /> Export CSV
          </Button>
          {canEdit && (
            <Button
              data-testid="tk-verify-batch-btn"
              onClick={() => { setBatchOpen(true); setBatchResult(null); }}
              variant="outline"
              className="mono text-xs uppercase tracking-widest border-emerald-500/40 bg-emerald-500/5 hover:bg-emerald-500/10 text-emerald-300"
            >
              <Radar className="w-4 h-4 mr-1.5" /> Verify Semua URL
            </Button>
          )}
          {canEdit && (
            <Button
              data-testid="tk-import-btn"
              onClick={openImport}
              variant="outline"
              className="mono text-xs uppercase tracking-widest border-cyan-500/40 bg-cyan-500/5 hover:bg-cyan-500/10 text-cyan-300"
            >
              <FileUp className="w-4 h-4 mr-1.5" /> Import CSV/Excel
            </Button>
          )}
          {canEdit && (
            <Button
              data-testid="tk-add-btn"
              onClick={openCreate}
              className="mono text-xs uppercase tracking-widest bg-cyan-500 hover:bg-cyan-400 text-slate-950"
            >
              <Plus className="w-4 h-4 mr-1.5" /> Ajukan Takedown
            </Button>
          )}
        </div>
      </div>

      {/* Alert */}
      <AlertBar alerts={alerts} />

      {/* KPI Cards */}
      {stats && (
        <div className="grid grid-cols-2 sm:grid-cols-3 lg:grid-cols-6 gap-2 sm:gap-3">
          <KpiCard testId="kpi-total" label="Total Pengajuan" value={stats.total} icon={FileText} tone="cyan" sub="Semua Laporan" />
          <KpiCard testId="kpi-processed" label="Diproses Komdigi" value={stats.processed_by_komdigi} icon={Send} tone="blue" sub="Sedang/Selesai" />
          <KpiCard testId="kpi-takendown" label="Berhasil Takedown" value={stats.taken_down} icon={CheckCircle2} tone="emerald" sub={`${stats.success_rate}% success rate`} />
          <KpiCard testId="kpi-pending" label="Masih Tertunda" value={stats.pending} icon={Clock} tone="yellow" sub="Belum Selesai" />
          <KpiCard testId="kpi-overdue" label="Melewati SLA" value={stats.overdue} icon={AlertTriangle} tone="red" sub=">7 hari" />
          <KpiCard testId="kpi-avg-days" label="Rata-rata Proses" value={`${stats.avg_duration_days}`} icon={TrendingUp} tone="orange" sub="Hari (completed)" />
        </div>
      )}

      {/* Platform breakdown quick view */}
      {stats && stats.platforms.length > 0 && (
        <div className="border border-slate-800 bg-slate-900/40 rounded-lg p-4">
          <div className="mono text-[11px] uppercase tracking-widest text-cyan-400 font-semibold mb-3">
            Platform Terlapor Terbanyak
          </div>
          <div className="grid grid-cols-2 md:grid-cols-5 gap-2">
            {stats.platforms.slice(0, 5).map((p, idx) => {
              const max = stats.platforms[0]?.value || 1;
              return (
                <div key={p.name} className="border border-slate-800 rounded p-2.5 bg-slate-950/40">
                  <div className="flex justify-between items-baseline">
                    <div className="mono text-[11px] text-slate-300 uppercase tracking-wider">{p.name}</div>
                    <div className="mono text-lg font-bold text-cyan-400">{p.value}</div>
                  </div>
                  <div className="h-1 bg-slate-800 rounded mt-1.5 overflow-hidden">
                    <div className="h-full bg-gradient-to-r from-cyan-400 to-blue-500" style={{ width: `${(p.value / max) * 100}%` }} />
                  </div>
                </div>
              );
            })}
          </div>
        </div>
      )}

      {/* Filters */}
      <div className="border border-slate-800 bg-slate-900/40 rounded-lg p-4">
        <div className="grid grid-cols-1 md:grid-cols-5 gap-3">
          <div className="relative">
            <Search className="w-4 h-4 absolute left-2.5 top-1/2 -translate-y-1/2 text-slate-500" />
            <Input
              data-testid="tk-search"
              placeholder="Cari nomor, pelapor, URL..."
              value={search}
              onChange={(e) => setSearch(e.target.value)}
              className="pl-9 bg-slate-950/60 border-slate-800 mono text-sm"
            />
          </div>
          <Select value={fStatus} onValueChange={setFStatus}>
            <SelectTrigger data-testid="tk-filter-status" className="bg-slate-950/60 border-slate-800 mono text-sm">
              <Filter className="w-3.5 h-3.5 mr-2 text-slate-500" />
              <SelectValue placeholder="Status" />
            </SelectTrigger>
            <SelectContent className="bg-slate-900 border-slate-800">
              <SelectItem value="all" className="mono text-xs">Semua Status</SelectItem>
              {(ref.takedown_statuses || []).map((s) => (
                <SelectItem key={s} value={s} className="mono text-xs">{STATUS_META[s]?.label || s}</SelectItem>
              ))}
            </SelectContent>
          </Select>
          <Select value={fPlatform} onValueChange={setFPlatform}>
            <SelectTrigger data-testid="tk-filter-platform" className="bg-slate-950/60 border-slate-800 mono text-sm">
              <SelectValue placeholder="Platform" />
            </SelectTrigger>
            <SelectContent className="bg-slate-900 border-slate-800">
              <SelectItem value="all" className="mono text-xs">Semua Platform</SelectItem>
              {(ref.takedown_platforms || []).map((p) => (
                <SelectItem key={p} value={p} className="mono text-xs">{p}</SelectItem>
              ))}
            </SelectContent>
          </Select>
          <Select value={fCategory} onValueChange={setFCategory}>
            <SelectTrigger data-testid="tk-filter-category" className="bg-slate-950/60 border-slate-800 mono text-sm">
              <SelectValue placeholder="Kategori" />
            </SelectTrigger>
            <SelectContent className="bg-slate-900 border-slate-800">
              <SelectItem value="all" className="mono text-xs">Semua Kategori</SelectItem>
              {(ref.takedown_categories || []).map((c) => (
                <SelectItem key={c} value={c} className="mono text-xs">{c}</SelectItem>
              ))}
            </SelectContent>
          </Select>
          <button
            data-testid="tk-filter-overdue"
            onClick={() => setShowOverdueOnly((v) => !v)}
            className={`mono text-[11px] uppercase tracking-widest px-3 py-2 rounded border transition-colors ${showOverdueOnly ? "border-red-500/50 bg-red-500/10 text-red-400" : "border-slate-800 bg-slate-950/60 text-slate-400 hover:border-red-500/30"}`}
          >
            <AlertTriangle className="w-3.5 h-3.5 inline mr-1.5" />
            {showOverdueOnly ? "Hanya Overdue" : "Overdue Filter Off"}
          </button>
        </div>
      </div>

      {/* Table */}
      <div className="border border-slate-800 rounded-lg overflow-hidden bg-slate-900/40">
        <div className="overflow-x-auto">
          <table className="w-full min-w-[900px]">
            <thead className="bg-slate-950/60">
              <tr>
                {["No. Laporan", "Tanggal", "Pelapor", "Platform", "Kategori", "URL Konten", "No. Komdigi", "Status", "Durasi", "Aksi"].map((h) => (
                  <th key={h} className="px-3 py-3 text-left mono text-[10px] uppercase tracking-widest text-slate-500 font-semibold whitespace-nowrap">{h}</th>
                ))}
              </tr>
            </thead>
            <tbody>
              {loading && (
                <tr><td colSpan={10} className="p-8 text-center mono text-xs text-slate-500 blink-dot">LOADING...</td></tr>
              )}
              {!loading && filtered.length === 0 && (
                <tr><td colSpan={10} className="p-8 text-center mono text-xs text-slate-500">Tidak ada data</td></tr>
              )}
              {!loading && filtered.map((t) => (
                <tr key={t.id} data-testid={`tk-row-${t.id}`} className={`border-t border-slate-800 hover:bg-slate-900/60 ${t.is_overdue ? "bg-red-500/5" : ""}`}>
                  <td className="px-3 py-2.5">
                    <div className="mono text-xs text-slate-100 font-medium">{t.report_number}</div>
                    {t.is_overdue && <div className="mono text-[9px] uppercase tracking-widest text-red-400 mt-0.5">OVERDUE</div>}
                  </td>
                  <td className="px-3 py-2.5 mono text-[11px] text-slate-400 whitespace-nowrap">
                    {new Date(t.created_at).toLocaleDateString("id-ID", { day: "2-digit", month: "short", year: "2-digit" })}
                  </td>
                  <td className="px-3 py-2.5 text-xs text-slate-300 max-w-[140px] truncate mono">{t.reporter}</td>
                  <td className="px-3 py-2.5 mono text-xs text-slate-300 whitespace-nowrap">{t.platform}</td>
                  <td className="px-3 py-2.5 mono text-[11px] text-slate-400 uppercase tracking-wider whitespace-nowrap">{t.category}</td>
                  <td className="px-3 py-2.5 max-w-[200px]">
                    <a
                      href={t.content_url} target="_blank" rel="noreferrer"
                      className="mono text-[11px] text-cyan-400 hover:text-cyan-300 truncate flex items-center gap-1"
                      onClick={(e) => e.stopPropagation()}
                    >
                      <span className="truncate">{t.content_url}</span>
                      <ExternalLink className="w-3 h-3 shrink-0" />
                    </a>
                  </td>
                  <td className="px-3 py-2.5 mono text-[11px] text-slate-400 whitespace-nowrap">{t.komdigi_ticket || "-"}</td>
                  <td className="px-3 py-2.5"><StatusBadge status={t.status} testId={`tk-status-${t.id}`} /></td>
                  <td className="px-3 py-2.5 mono text-[11px] whitespace-nowrap">
                    <span className={t.is_overdue ? "text-red-400 font-bold" : "text-slate-400"}>
                      {t.duration_days !== null ? `${t.duration_days} hari` : "-"}
                    </span>
                  </td>
                  <td className="px-3 py-2.5">
                    {canEdit ? (
                      <div className="flex gap-1">
                        {["submitted", "in_progress", "needs_retry"].includes(t.status) && (
                          <button
                            data-testid={`tk-verify-${t.id}`}
                            onClick={() => verifyOne(t.id)}
                            disabled={verifyingId === t.id}
                            title="Cek URL — auto-set Berhasil Ditakedown jika tidak accessible"
                            className="w-7 h-7 rounded border border-slate-800 hover:border-emerald-500/50 hover:text-emerald-400 flex items-center justify-center text-slate-400 disabled:opacity-50"
                          >
                            {verifyingId === t.id ? <Loader2 className="w-3.5 h-3.5 animate-spin" /> : <Radar className="w-3.5 h-3.5" />}
                          </button>
                        )}
                        <button
                          data-testid={`tk-edit-${t.id}`}
                          onClick={() => openEdit(t)}
                          className="w-7 h-7 rounded border border-slate-800 hover:border-cyan-500/50 hover:text-cyan-400 flex items-center justify-center text-slate-400"
                        >
                          <Edit3 className="w-3.5 h-3.5" />
                        </button>
                        <button
                          data-testid={`tk-delete-${t.id}`}
                          onClick={() => setDeleteId(t.id)}
                          className="w-7 h-7 rounded border border-slate-800 hover:border-red-500/50 hover:text-red-400 flex items-center justify-center text-slate-400"
                        >
                          <Trash2 className="w-3.5 h-3.5" />
                        </button>
                      </div>
                    ) : (
                      <span className="mono text-[10px] text-slate-600">READ-ONLY</span>
                    )}
                  </td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      </div>

      {/* Create/Edit dialog */}
      <Dialog open={modalOpen} onOpenChange={setModalOpen}>
        <DialogContent className="bg-slate-900 border-slate-800 max-w-2xl w-[95vw] sm:w-full max-h-[90vh] overflow-y-auto">
          <DialogHeader>
            <DialogTitle className="mono uppercase tracking-widest text-cyan-400 text-sm">
              {editing ? "Edit Pengajuan Takedown" : "Ajukan Takedown Baru"}
            </DialogTitle>
          </DialogHeader>
          <form onSubmit={submit} className="space-y-3" data-testid="tk-form">
            <div className="grid grid-cols-2 gap-3">
              <div>
                <Label className="mono text-[10px] uppercase tracking-widest text-slate-400">Pelapor</Label>
                <Input
                  data-testid="tk-form-reporter"
                  required
                  value={form.reporter}
                  onChange={(e) => setForm({ ...form, reporter: e.target.value })}
                  className="mt-1 bg-slate-950/60 border-slate-800 mono text-sm"
                />
              </div>
              <div>
                <Label className="mono text-[10px] uppercase tracking-widest text-slate-400">Platform</Label>
                <Select value={form.platform} onValueChange={(v) => setForm({ ...form, platform: v })}>
                  <SelectTrigger data-testid="tk-form-platform" className="mt-1 bg-slate-950/60 border-slate-800 mono text-sm">
                    <SelectValue />
                  </SelectTrigger>
                  <SelectContent className="bg-slate-900 border-slate-800">
                    {(ref.takedown_platforms || []).map((p) => <SelectItem key={p} value={p} className="mono text-xs">{p}</SelectItem>)}
                  </SelectContent>
                </Select>
              </div>
              <div>
                <Label className="mono text-[10px] uppercase tracking-widest text-slate-400">Kategori Pelanggaran</Label>
                <Select value={form.category} onValueChange={(v) => setForm({ ...form, category: v })}>
                  <SelectTrigger data-testid="tk-form-category" className="mt-1 bg-slate-950/60 border-slate-800 mono text-sm">
                    <SelectValue />
                  </SelectTrigger>
                  <SelectContent className="bg-slate-900 border-slate-800">
                    {(ref.takedown_categories || []).map((c) => <SelectItem key={c} value={c} className="mono text-xs">{c}</SelectItem>)}
                  </SelectContent>
                </Select>
              </div>
              <div>
                <Label className="mono text-[10px] uppercase tracking-widest text-slate-400">Status</Label>
                <Select value={form.status} onValueChange={(v) => setForm({ ...form, status: v })}>
                  <SelectTrigger data-testid="tk-form-status" className="mt-1 bg-slate-950/60 border-slate-800 mono text-sm">
                    <SelectValue />
                  </SelectTrigger>
                  <SelectContent className="bg-slate-900 border-slate-800">
                    {(ref.takedown_statuses || []).map((s) => <SelectItem key={s} value={s} className="mono text-xs">{STATUS_META[s]?.label || s}</SelectItem>)}
                  </SelectContent>
                </Select>
              </div>
            </div>
            <div>
              <Label className="mono text-[10px] uppercase tracking-widest text-slate-400">URL Konten</Label>
              <Input
                data-testid="tk-form-url"
                required
                type="url"
                placeholder="https://..."
                value={form.content_url}
                onChange={(e) => setForm({ ...form, content_url: e.target.value })}
                className="mt-1 bg-slate-950/60 border-slate-800 mono text-sm"
              />
            </div>
            <div>
              <Label className="mono text-[10px] uppercase tracking-widest text-slate-400">Nomor Pengajuan Komdigi</Label>
              <Input
                data-testid="tk-form-komdigi"
                placeholder="KMDG-xxxxx"
                value={form.komdigi_ticket}
                onChange={(e) => setForm({ ...form, komdigi_ticket: e.target.value })}
                className="mt-1 bg-slate-950/60 border-slate-800 mono text-sm"
              />
            </div>
            <div>
              <Label className="mono text-[10px] uppercase tracking-widest text-slate-400">Deskripsi</Label>
              <Textarea
                data-testid="tk-form-description"
                rows={2}
                value={form.description}
                onChange={(e) => setForm({ ...form, description: e.target.value })}
                className="mt-1 bg-slate-950/60 border-slate-800 mono text-sm"
              />
            </div>
            <div>
              <Label className="mono text-[10px] uppercase tracking-widest text-slate-400">Catatan</Label>
              <Textarea
                data-testid="tk-form-notes"
                rows={2}
                value={form.notes}
                onChange={(e) => setForm({ ...form, notes: e.target.value })}
                className="mt-1 bg-slate-950/60 border-slate-800 mono text-sm"
              />
            </div>
            <DialogFooter>
              <Button type="button" variant="ghost" onClick={() => setModalOpen(false)} className="mono text-xs uppercase tracking-widest text-slate-400">
                Batal
              </Button>
              <Button
                type="submit"
                data-testid="tk-form-submit"
                disabled={saving}
                className="mono text-xs uppercase tracking-widest bg-cyan-500 text-slate-950 hover:bg-cyan-400"
              >
                {saving ? "Menyimpan..." : editing ? "Update" : "Simpan"}
              </Button>
            </DialogFooter>
          </form>
        </DialogContent>
      </Dialog>

      {/* Batch Verify Dialog */}
      <Dialog open={batchOpen} onOpenChange={(o) => { setBatchOpen(o); if (!o) setBatchResult(null); }}>
        <DialogContent className="bg-slate-900 border-slate-800 max-w-2xl w-[95vw] sm:w-full max-h-[90vh] overflow-y-auto" data-testid="tk-batch-verify-dialog">
          <DialogHeader>
            <DialogTitle className="mono uppercase tracking-widest text-emerald-400 text-sm flex items-center gap-2">
              <Radar className="w-4 h-4" /> Verify Semua URL — Auto-Takedown Detection
            </DialogTitle>
          </DialogHeader>

          <div className="space-y-4">
            <div className="border border-slate-800 bg-slate-950/60 rounded p-3">
              <div className="mono text-[11px] uppercase tracking-widest text-emerald-400 mb-2">Cara Kerja</div>
              <div className="text-xs text-slate-400 space-y-1.5">
                <div>Sistem akan cek semua takedown dengan status <span className="mono text-blue-400">Diajukan</span>, <span className="mono text-yellow-400">Dalam Proses</span>, atau <span className="mono text-orange-400">Perlu Tindakan Ulang</span> (max 50 sekaligus).</div>
                <div className="mono text-[10px] text-slate-500 mt-2">Auto-flip ke <span className="text-emerald-400 font-bold">BERHASIL DITAKEDOWN</span> jika URL:</div>
                <ul className="mono text-[10px] text-slate-400 space-y-0.5 pl-3">
                  <li>• Return HTTP 404 / 410 / 451 (konten dihapus)</li>
                  <li>• Return HTTP 403 (akses diblokir)</li>
                  <li>• Return HTTP 4xx lainnya</li>
                  <li>• Timeout ({">"} 12 detik)</li>
                  <li>• DNS/connection error (domain tidak ada)</li>
                </ul>
                <div className="mono text-[10px] text-slate-500 mt-1">TIDAK auto-flip jika HTTP 2xx/3xx (online) atau 5xx (server error - inconclusive).</div>
              </div>
            </div>

            {!batchResult && !batching && (
              <div className="flex justify-center">
                <Button
                  data-testid="tk-batch-verify-start"
                  onClick={verifyBatch}
                  className="mono text-xs uppercase tracking-widest bg-emerald-500 hover:bg-emerald-400 text-slate-950"
                >
                  <Radar className="w-4 h-4 mr-1.5" /> Mulai Verifikasi
                </Button>
              </div>
            )}

            {batching && (
              <div className="border border-emerald-500/30 bg-emerald-500/5 rounded p-6 text-center">
                <Loader2 className="w-8 h-8 text-emerald-400 animate-spin mx-auto mb-2" />
                <div className="mono text-xs uppercase tracking-widest text-emerald-400 blink-dot">Memverifikasi URL...</div>
                <div className="mono text-[10px] text-slate-500 mt-1">Bisa memakan waktu 30-60 detik</div>
              </div>
            )}

            {batchResult && (
              <div data-testid="tk-batch-verify-result" className="border border-slate-800 rounded overflow-hidden">
                <div className="grid grid-cols-3 divide-x divide-slate-800">
                  <div className="p-3 bg-cyan-500/5">
                    <div className="mono text-[10px] uppercase tracking-widest text-slate-400">Diperiksa</div>
                    <div className="mono text-2xl font-bold text-cyan-400 mt-1">{batchResult.checked}</div>
                  </div>
                  <div className="p-3 bg-emerald-500/5">
                    <div className="mono text-[10px] uppercase tracking-widest text-slate-400">Auto Takedown</div>
                    <div className="mono text-2xl font-bold text-emerald-400 mt-1">{batchResult.auto_taken_down}</div>
                  </div>
                  <div className="p-3 bg-slate-800/40">
                    <div className="mono text-[10px] uppercase tracking-widest text-slate-400">Masih Online</div>
                    <div className="mono text-2xl font-bold text-slate-200 mt-1">{batchResult.still_online}</div>
                  </div>
                </div>

                {batchResult.results && batchResult.results.length > 0 && (
                  <div className="border-t border-slate-800 bg-slate-950/60 max-h-72 overflow-y-auto">
                    <div className="p-2 mono text-[10px] uppercase tracking-widest text-slate-400 bg-slate-900/60 border-b border-slate-800">
                      Detail Hasil
                    </div>
                    <div className="p-2 space-y-1.5">
                      {batchResult.results.map((r, i) => (
                        <div key={i} className={`flex items-start gap-2 p-2 rounded border ${r.auto_taken_down ? "border-emerald-500/40 bg-emerald-500/5" : r.is_down ? "border-orange-500/30 bg-orange-500/5" : "border-slate-800 bg-slate-900/40"}`}>
                          {r.auto_taken_down ? <CheckCircle2 className="w-3.5 h-3.5 text-emerald-400 shrink-0 mt-0.5" /> :
                           r.is_down ? <AlertTriangle className="w-3.5 h-3.5 text-orange-400 shrink-0 mt-0.5" /> :
                           <Zap className="w-3.5 h-3.5 text-slate-500 shrink-0 mt-0.5" />}
                          <div className="min-w-0 flex-1">
                            <div className="mono text-[10px] text-slate-300">
                              <span className="text-cyan-400">{r.report_number}</span>
                              {r.http_code && <span className="text-slate-500"> · HTTP {r.http_code}</span>}
                              {r.auto_taken_down && <span className="text-emerald-400 font-bold ml-1">→ AUTO TAKEDOWN</span>}
                            </div>
                            <div className="mono text-[10px] text-slate-500 truncate">{r.url}</div>
                            <div className="mono text-[10px] text-slate-400">{r.reason}</div>
                          </div>
                        </div>
                      ))}
                    </div>
                  </div>
                )}
              </div>
            )}
          </div>

          <DialogFooter>
            <Button
              type="button"
              variant="ghost"
              onClick={() => setBatchOpen(false)}
              className="mono text-xs uppercase tracking-widest text-slate-400"
            >
              Tutup
            </Button>
            {batchResult && (
              <Button
                data-testid="tk-batch-verify-again"
                onClick={verifyBatch}
                disabled={batching}
                className="mono text-xs uppercase tracking-widest bg-emerald-500 text-slate-950 hover:bg-emerald-400"
              >
                Jalankan Lagi
              </Button>
            )}
          </DialogFooter>
        </DialogContent>
      </Dialog>

      {/* Import CSV Dialog */}
      <Dialog open={importOpen} onOpenChange={setImportOpen}>
        <DialogContent className="bg-slate-900 border-slate-800 max-w-2xl w-[95vw] sm:w-full max-h-[90vh] overflow-y-auto" data-testid="tk-import-dialog">
          <DialogHeader>
            <DialogTitle className="mono uppercase tracking-widest text-cyan-400 text-sm flex items-center gap-2">
              <FileUp className="w-4 h-4" /> Import Takedowns dari CSV atau Excel
            </DialogTitle>
          </DialogHeader>

          <div className="space-y-4">
            {/* Instructions + template */}
            <div className="border border-slate-800 bg-slate-950/60 rounded p-3">
              <div className="mono text-[10px] uppercase tracking-widest text-cyan-400 mb-2">Format File</div>
              <div className="text-xs text-slate-400 space-y-1">
                <div>
                  <span className="mono text-slate-300">Diterima:</span>{" "}
                  <span className="mono text-cyan-400">.csv, .xlsx</span>
                  <span className="mono text-slate-500"> (max 10MB)</span>
                </div>
                <div>
                  <span className="mono text-slate-300">Kolom wajib:</span>{" "}
                  <span className="mono text-cyan-400">reporter, platform, category, content_url</span>
                </div>
                <div>
                  <span className="mono text-slate-300">Kolom opsional:</span>{" "}
                  <span className="mono text-slate-500">komdigi_ticket, status, description, notes</span>
                </div>
                <div className="mono text-[10px] text-slate-500 mt-2">
                  Status default: <span className="text-slate-300">draft</span> · Encoding CSV: UTF-8
                </div>
              </div>
              <div className="mt-3 flex flex-wrap gap-3">
                <button
                  data-testid="tk-download-template-btn"
                  onClick={() => downloadTemplate("csv")}
                  className="mono text-[11px] uppercase tracking-widest text-cyan-400 hover:text-cyan-300 flex items-center gap-1.5"
                >
                  <Download className="w-3.5 h-3.5" />
                  Template CSV
                </button>
                <button
                  data-testid="tk-download-template-xlsx-btn"
                  onClick={() => downloadTemplate("xlsx")}
                  className="mono text-[11px] uppercase tracking-widest text-emerald-400 hover:text-emerald-300 flex items-center gap-1.5"
                >
                  <Download className="w-3.5 h-3.5" />
                  Template Excel (.xlsx)
                </button>
              </div>
            </div>

            {/* File picker */}
            <div>
              <input
                type="file"
                accept=".csv,.xlsx,text/csv,application/vnd.openxmlformats-officedocument.spreadsheetml.sheet"
                onChange={pickImportFile}
                className="hidden"
                id="tk-import-file-input"
                data-testid="tk-import-file-input"
              />
              {!importFile ? (
                <label
                  htmlFor="tk-import-file-input"
                  data-testid="tk-import-pick-file"
                  className="w-full border border-dashed border-slate-700 hover:border-cyan-500/50 rounded p-6 text-slate-400 hover:text-cyan-400 flex flex-col items-center gap-2 cursor-pointer mono text-xs"
                >
                  <Upload className="w-8 h-8" />
                  <span className="uppercase tracking-widest text-center">Klik untuk pilih file CSV atau Excel</span>
                  <span className="text-[10px] text-slate-500">.csv, .xlsx · max 10MB</span>
                </label>
              ) : (
                <div className="border border-slate-800 bg-slate-950/60 rounded p-3 flex items-center gap-3">
                  <FileCheck2 className="w-6 h-6 text-cyan-400 shrink-0" />
                  <div className="flex-1 min-w-0">
                    <div className="mono text-sm text-slate-100 truncate">{importFile.name}</div>
                    <div className="mono text-[10px] text-slate-500">
                      {(importFile.size / 1024).toFixed(1)} KB · {importFile.name.toLowerCase().endsWith(".xlsx") ? "Excel" : "CSV"}
                    </div>
                  </div>
                  <button
                    onClick={() => { setImportFile(null); setImportResult(null); }}
                    data-testid="tk-import-clear-file"
                    className="text-slate-500 hover:text-red-400"
                  >
                    <X className="w-4 h-4" />
                  </button>
                </div>
              )}
            </div>

            {/* Import results */}
            {importResult && (
              <div data-testid="tk-import-result" className="border border-slate-800 rounded overflow-hidden">
                <div className="grid grid-cols-3 divide-x divide-slate-800">
                  <div className="p-3 bg-emerald-500/5">
                    <div className="mono text-[10px] uppercase tracking-widest text-slate-400">Valid</div>
                    <div className="mono text-2xl font-bold text-emerald-400 mt-1">{importResult.valid_count}</div>
                  </div>
                  <div className="p-3 bg-red-500/5">
                    <div className="mono text-[10px] uppercase tracking-widest text-slate-400">Skipped</div>
                    <div className="mono text-2xl font-bold text-red-400 mt-1">{importResult.skipped}</div>
                  </div>
                  <div className="p-3 bg-cyan-500/5">
                    <div className="mono text-[10px] uppercase tracking-widest text-slate-400">
                      {importResult.dry_run ? "Preview" : "Imported"}
                    </div>
                    <div className="mono text-2xl font-bold text-cyan-400 mt-1">
                      {importResult.dry_run ? "—" : importResult.created}
                    </div>
                  </div>
                </div>

                {importResult.errors && importResult.errors.length > 0 && (
                  <div className="border-t border-slate-800 bg-slate-950/60 max-h-48 overflow-y-auto">
                    <div className="p-2 mono text-[10px] uppercase tracking-widest text-red-400 bg-red-500/5 border-b border-slate-800">
                      Detail Error ({importResult.total_errors})
                    </div>
                    <div className="p-3 space-y-2">
                      {importResult.errors.map((err, i) => (
                        <div key={i} className="border-l-2 border-red-500/50 pl-3 py-1">
                          <div className="mono text-[10px] text-slate-500">
                            Baris <span className="text-red-400 font-bold">{err.row}</span>
                            {err.reporter && <> · {err.reporter}</>}
                          </div>
                          {err.errors.map((e, j) => (
                            <div key={j} className="mono text-xs text-red-300 mt-0.5">• {e}</div>
                          ))}
                        </div>
                      ))}
                    </div>
                  </div>
                )}
              </div>
            )}
          </div>

          <DialogFooter>
            <Button
              type="button"
              variant="ghost"
              onClick={() => setImportOpen(false)}
              className="mono text-xs uppercase tracking-widest text-slate-400"
            >
              Tutup
            </Button>
            <Button
              type="button"
              data-testid="tk-import-validate-btn"
              onClick={() => doImport(true)}
              disabled={!importFile || importing}
              variant="outline"
              className="mono text-xs uppercase tracking-widest border-slate-700 bg-slate-900 hover:bg-slate-800 text-slate-200"
            >
              Validasi (Dry Run)
            </Button>
            <Button
              type="button"
              data-testid="tk-import-submit-btn"
              onClick={() => doImport(false)}
              disabled={!importFile || importing}
              className="mono text-xs uppercase tracking-widest bg-cyan-500 text-slate-950 hover:bg-cyan-400"
            >
              {importing ? "Importing..." : "Import Data"}
            </Button>
          </DialogFooter>
        </DialogContent>
      </Dialog>

      {/* Delete confirmation */}
      <AlertDialog open={!!deleteId} onOpenChange={(o) => !o && setDeleteId(null)}>        <AlertDialogContent className="bg-slate-900 border-slate-800">
          <AlertDialogHeader>
            <AlertDialogTitle className="mono uppercase tracking-widest text-red-400">Hapus Pengajuan Takedown?</AlertDialogTitle>
            <AlertDialogDescription className="text-slate-400">
              Tindakan ini tidak dapat dibatalkan.
            </AlertDialogDescription>
          </AlertDialogHeader>
          <AlertDialogFooter>
            <AlertDialogCancel data-testid="tk-delete-cancel" className="mono text-xs uppercase tracking-widest bg-slate-800 border-slate-700 hover:bg-slate-700">Batal</AlertDialogCancel>
            <AlertDialogAction
              data-testid="tk-delete-confirm"
              onClick={doDelete}
              className="mono text-xs uppercase tracking-widest bg-red-500 hover:bg-red-400 text-slate-950"
            >
              Ya, Hapus
            </AlertDialogAction>
          </AlertDialogFooter>
        </AlertDialogContent>
      </AlertDialog>
    </div>
  );
}
