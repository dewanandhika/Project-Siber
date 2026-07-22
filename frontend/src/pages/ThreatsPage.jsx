import { useEffect, useMemo, useState } from "react";
import { Plus, Search, Filter, Trash2, Edit3, Download, X, Eye } from "lucide-react";
import { toast } from "sonner";
import { Link } from "react-router-dom";
import api, { formatApiError } from "@/lib/api";
import { useAuth } from "@/lib/auth";
import { Button } from "@/components/ui/button";
import { Input } from "@/components/ui/input";
import { Label } from "@/components/ui/label";
import { Textarea } from "@/components/ui/textarea";
import { Select, SelectContent, SelectItem, SelectTrigger, SelectValue } from "@/components/ui/select";
import { Dialog, DialogContent, DialogFooter, DialogHeader, DialogTitle } from "@/components/ui/dialog";
import {
  AlertDialog, AlertDialogAction, AlertDialogCancel, AlertDialogContent,
  AlertDialogDescription, AlertDialogFooter, AlertDialogHeader, AlertDialogTitle,
} from "@/components/ui/alert-dialog";

const SEV_COLOR = {
  Critical: "text-red-400 border-red-500/40 bg-red-500/10",
  High: "text-orange-400 border-orange-500/40 bg-orange-500/10",
  Medium: "text-yellow-400 border-yellow-500/40 bg-yellow-500/10",
  Low: "text-blue-400 border-blue-500/40 bg-blue-500/10",
};

const STATUS_COLOR = {
  new: "text-cyan-400 border-cyan-500/30 bg-cyan-500/10",
  investigating: "text-yellow-400 border-yellow-500/30 bg-yellow-500/10",
  analysis: "text-purple-400 border-purple-500/30 bg-purple-500/10",
  resolved: "text-emerald-400 border-emerald-500/30 bg-emerald-500/10",
};

const INDO_CITIES = [
  { name: "Jakarta", lat: -6.2088, lng: 106.8456 },
  { name: "Surabaya", lat: -7.2575, lng: 112.7521 },
  { name: "Bandung", lat: -6.9175, lng: 107.6191 },
  { name: "Medan", lat: 3.5952, lng: 98.6722 },
  { name: "Semarang", lat: -6.9667, lng: 110.4167 },
  { name: "Makassar", lat: -5.1477, lng: 119.4327 },
  { name: "Denpasar", lat: -8.6705, lng: 115.2126 },
  { name: "Yogyakarta", lat: -7.7956, lng: 110.3695 },
  { name: "Palembang", lat: -2.9909, lng: 104.7566 },
  { name: "Balikpapan", lat: -1.2379, lng: 116.8529 },
];

const EMPTY_FORM = {
  title: "", category: "Phishing", severity: "Medium",
  region: "Jakarta", platform: "WhatsApp", description: "",
  latitude: -6.2088, longitude: 106.8456, reporter: "",
};

export default function ThreatsPage() {
  const { user } = useAuth();
  const canEdit = user?.role === "super_admin" || user?.role === "analyst";

  const [threats, setThreats] = useState([]);
  const [loading, setLoading] = useState(true);
  const [ref, setRef] = useState({ categories: [], severities: [], platforms: [], statuses: [] });

  const [search, setSearch] = useState("");
  const [fCategory, setFCategory] = useState("all");
  const [fSeverity, setFSeverity] = useState("all");
  const [fStart, setFStart] = useState("");
  const [fEnd, setFEnd] = useState("");

  const [modalOpen, setModalOpen] = useState(false);
  const [editing, setEditing] = useState(null);
  const [form, setForm] = useState(EMPTY_FORM);
  const [saving, setSaving] = useState(false);

  const [deleteId, setDeleteId] = useState(null);

  const load = async () => {
    setLoading(true);
    try {
      const params = {};
      if (fCategory !== "all") params.category = fCategory;
      if (fSeverity !== "all") params.severity = fSeverity;
      if (fStart) params.start_date = fStart;
      if (fEnd) params.end_date = fEnd + "T23:59:59";
      const { data } = await api.get("/threats", { params });
      setThreats(data);
    } catch (e) {
      toast.error("Gagal memuat data ancaman");
    }
    setLoading(false);
  };

  useEffect(() => {
    api.get("/reference/options").then(({ data }) => setRef(data));
  }, []);

  useEffect(() => { load(); /* eslint-disable-next-line */ }, [fCategory, fSeverity, fStart, fEnd]);

  const filtered = useMemo(() => {
    const s = search.trim().toLowerCase();
    if (!s) return threats;
    return threats.filter((t) =>
      t.title.toLowerCase().includes(s) ||
      t.region.toLowerCase().includes(s) ||
      t.platform.toLowerCase().includes(s) ||
      t.category.toLowerCase().includes(s)
    );
  }, [search, threats]);

  const openCreate = () => {
    setEditing(null);
    setForm(EMPTY_FORM);
    setModalOpen(true);
  };
  const openEdit = (t) => {
    setEditing(t);
    setForm({ ...t });
    setModalOpen(true);
  };

  const submit = async (e) => {
    e.preventDefault();
    setSaving(true);
    try {
      if (editing) {
        await api.put(`/threats/${editing.id}`, form);
        toast.success("Data ancaman diperbarui");
      } else {
        await api.post("/threats", form);
        toast.success("Ancaman baru ditambahkan");
      }
      setModalOpen(false);
      load();
    } catch (e) {
      toast.error(formatApiError(e.response?.data?.detail) || "Gagal menyimpan");
    }
    setSaving(false);
  };

  const doDelete = async () => {
    try {
      await api.delete(`/threats/${deleteId}`);
      toast.success("Data dihapus");
      setDeleteId(null);
      load();
    } catch (e) {
      toast.error(formatApiError(e.response?.data?.detail) || "Gagal menghapus");
    }
  };

  const exportCsv = () => {
    const headers = ["ID", "Title", "Category", "Severity", "Region", "Platform", "Status", "Reporter", "Created"];
    const rows = filtered.map((t) => [
      t.id, `"${t.title}"`, t.category, t.severity, t.region, t.platform, t.status, t.reporter, t.created_at
    ]);
    const csv = [headers.join(","), ...rows.map((r) => r.join(","))].join("\n");
    const blob = new Blob([csv], { type: "text/csv" });
    const url = URL.createObjectURL(blob);
    const a = document.createElement("a");
    a.href = url;
    a.download = `ceid-threats-${new Date().toISOString().slice(0, 10)}.csv`;
    a.click();
    URL.revokeObjectURL(url);
    toast.success(`Exported ${filtered.length} records`);
  };

  const pickCity = (name) => {
    const c = INDO_CITIES.find((x) => x.name === name);
    setForm((f) => ({ ...f, region: name, latitude: c?.lat || f.latitude, longitude: c?.lng || f.longitude }));
  };

  return (
    <div className="space-y-4" data-testid="threats-page">
      {/* Header */}
      <div className="flex flex-col sm:flex-row sm:items-center gap-3">
        <div>
          <h1 className="mono text-xl font-bold text-slate-100 tracking-tight">Threat Monitoring</h1>
          <div className="mono text-[11px] uppercase tracking-widest text-slate-500 mt-1">
            {filtered.length} records · filter aktif
          </div>
        </div>
        <div className="sm:ml-auto flex gap-2">
          <Button
            data-testid="export-csv-btn"
            variant="outline"
            onClick={exportCsv}
            className="mono text-xs uppercase tracking-widest border-slate-700 bg-slate-900 hover:bg-slate-800 text-slate-200"
          >
            <Download className="w-4 h-4 mr-1.5" /> Export CSV
          </Button>
          {canEdit && (
            <Button
              data-testid="add-threat-btn"
              onClick={openCreate}
              className="mono text-xs uppercase tracking-widest bg-cyan-500 hover:bg-cyan-400 text-slate-950"
            >
              <Plus className="w-4 h-4 mr-1.5" /> Tambah Ancaman
            </Button>
          )}
        </div>
      </div>

      {/* Filters */}
      <div className="border border-slate-800 bg-slate-900/40 rounded-lg p-4">
        <div className="grid grid-cols-1 md:grid-cols-5 gap-3">
          <div className="md:col-span-1 relative">
            <Search className="w-4 h-4 absolute left-2.5 top-1/2 -translate-y-1/2 text-slate-500" />
            <Input
              data-testid="search-input"
              placeholder="Cari judul, wilayah..."
              value={search}
              onChange={(e) => setSearch(e.target.value)}
              className="pl-9 bg-slate-950/60 border-slate-800 text-slate-100 mono text-sm"
            />
          </div>

          <Select value={fCategory} onValueChange={setFCategory}>
            <SelectTrigger data-testid="filter-category" className="bg-slate-950/60 border-slate-800 mono text-sm">
              <Filter className="w-3.5 h-3.5 mr-2 text-slate-500" />
              <SelectValue placeholder="Kategori" />
            </SelectTrigger>
            <SelectContent className="bg-slate-900 border-slate-800">
              <SelectItem value="all" className="mono text-xs">Semua Kategori</SelectItem>
              {ref.categories.map((c) => <SelectItem key={c} value={c} className="mono text-xs">{c}</SelectItem>)}
            </SelectContent>
          </Select>

          <Select value={fSeverity} onValueChange={setFSeverity}>
            <SelectTrigger data-testid="filter-severity" className="bg-slate-950/60 border-slate-800 mono text-sm">
              <SelectValue placeholder="Severity" />
            </SelectTrigger>
            <SelectContent className="bg-slate-900 border-slate-800">
              <SelectItem value="all" className="mono text-xs">Semua Severity</SelectItem>
              {ref.severities.map((s) => <SelectItem key={s} value={s} className="mono text-xs">{s}</SelectItem>)}
            </SelectContent>
          </Select>

          <Input
            data-testid="filter-start"
            type="date"
            value={fStart}
            onChange={(e) => setFStart(e.target.value)}
            className="bg-slate-950/60 border-slate-800 mono text-sm text-slate-200"
          />
          <Input
            data-testid="filter-end"
            type="date"
            value={fEnd}
            onChange={(e) => setFEnd(e.target.value)}
            className="bg-slate-950/60 border-slate-800 mono text-sm text-slate-200"
          />
        </div>
      </div>

      {/* Table */}
      <div className="border border-slate-800 rounded-lg overflow-hidden bg-slate-900/40">
        <div className="overflow-x-auto">
          <table className="w-full min-w-[800px]">
            <thead className="bg-slate-950/60">
              <tr className="text-left">
                {["Kasus", "Kategori", "Severity", "Wilayah", "Platform", "Status", "Waktu", "Aksi"].map((h) => (
                  <th key={h} className="px-4 py-3 mono text-[10px] uppercase tracking-widest text-slate-500 font-semibold">{h}</th>
                ))}
              </tr>
            </thead>
            <tbody>
              {loading && (
                <tr><td colSpan={8} className="p-8 text-center mono text-xs text-slate-500 blink-dot">LOADING...</td></tr>
              )}
              {!loading && filtered.length === 0 && (
                <tr><td colSpan={8} className="p-8 text-center mono text-xs text-slate-500">Tidak ada data yang cocok</td></tr>
              )}
              {!loading && filtered.map((t) => (
                <tr key={t.id} data-testid={`threat-row-${t.id}`} className="border-t border-slate-800 hover:bg-slate-900/60">
                  <td className="px-4 py-3">
                    <div className="text-sm text-slate-100 font-medium mono">{t.title}</div>
                    <div className="text-[10px] text-slate-500 mono mt-0.5">by {t.reporter}</div>
                  </td>
                  <td className="px-4 py-3"><span className="mono text-[10px] uppercase tracking-widest text-slate-300">{t.category}</span></td>
                  <td className="px-4 py-3">
                    <span className={`mono text-[10px] uppercase tracking-widest font-bold px-2 py-0.5 rounded border ${SEV_COLOR[t.severity]}`}>
                      {t.severity}
                    </span>
                  </td>
                  <td className="px-4 py-3 mono text-xs text-slate-300">{t.region}</td>
                  <td className="px-4 py-3 mono text-xs text-slate-400">{t.platform}</td>
                  <td className="px-4 py-3">
                    <span className={`mono text-[10px] uppercase tracking-widest px-2 py-0.5 rounded border ${STATUS_COLOR[t.status] || ""}`}>
                      {t.status}
                    </span>
                  </td>
                  <td className="px-4 py-3 mono text-[10px] text-slate-500">
                    {new Date(t.created_at).toLocaleString("id-ID", { day: "2-digit", month: "short", hour: "2-digit", minute: "2-digit" })}
                  </td>
                  <td className="px-4 py-3">
                    <div className="flex gap-1">
                      <Link
                        to={`/threats/${t.id}`}
                        data-testid={`view-btn-${t.id}`}
                        className="w-7 h-7 rounded border border-slate-800 hover:border-cyan-500/50 hover:text-cyan-400 flex items-center justify-center text-slate-400"
                        title="Buka Timeline"
                      >
                        <Eye className="w-3.5 h-3.5" />
                      </Link>
                      {canEdit ? (
                        <>
                          <button
                            data-testid={`edit-btn-${t.id}`}
                            onClick={() => openEdit(t)}
                            className="w-7 h-7 rounded border border-slate-800 hover:border-cyan-500/50 hover:text-cyan-400 flex items-center justify-center text-slate-400"
                          >
                            <Edit3 className="w-3.5 h-3.5" />
                          </button>
                          <button
                            data-testid={`delete-btn-${t.id}`}
                            onClick={() => setDeleteId(t.id)}
                            className="w-7 h-7 rounded border border-slate-800 hover:border-red-500/50 hover:text-red-400 flex items-center justify-center text-slate-400"
                          >
                            <Trash2 className="w-3.5 h-3.5" />
                          </button>
                        </>
                      ) : (
                        <span className="mono text-[10px] text-slate-600 self-center ml-1">READ-ONLY</span>
                      )}
                    </div>
                  </td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      </div>

      {/* Create/Edit Modal */}
      <Dialog open={modalOpen} onOpenChange={setModalOpen}>
        <DialogContent className="bg-slate-900 border-slate-800 max-w-2xl w-[95vw] sm:w-full max-h-[90vh] overflow-y-auto">
          <DialogHeader>
            <DialogTitle className="mono uppercase tracking-widest text-cyan-400 text-sm">
              {editing ? "Edit Ancaman" : "Tambah Ancaman Baru"}
            </DialogTitle>
          </DialogHeader>
          <form onSubmit={submit} className="space-y-3" data-testid="threat-form">
            <div>
              <Label className="mono text-[10px] uppercase tracking-widest text-slate-400">Judul Kasus</Label>
              <Input
                data-testid="form-title"
                required
                value={form.title}
                onChange={(e) => setForm({ ...form, title: e.target.value })}
                className="mt-1 bg-slate-950/60 border-slate-800 mono text-sm"
              />
            </div>
            <div className="grid grid-cols-2 gap-3">
              <div>
                <Label className="mono text-[10px] uppercase tracking-widest text-slate-400">Kategori</Label>
                <Select value={form.category} onValueChange={(v) => setForm({ ...form, category: v })}>
                  <SelectTrigger data-testid="form-category" className="mt-1 bg-slate-950/60 border-slate-800 mono text-sm">
                    <SelectValue />
                  </SelectTrigger>
                  <SelectContent className="bg-slate-900 border-slate-800">
                    {ref.categories.map((c) => <SelectItem key={c} value={c} className="mono text-xs">{c}</SelectItem>)}
                  </SelectContent>
                </Select>
              </div>
              <div>
                <Label className="mono text-[10px] uppercase tracking-widest text-slate-400">Severity</Label>
                <Select value={form.severity} onValueChange={(v) => setForm({ ...form, severity: v })}>
                  <SelectTrigger data-testid="form-severity" className="mt-1 bg-slate-950/60 border-slate-800 mono text-sm">
                    <SelectValue />
                  </SelectTrigger>
                  <SelectContent className="bg-slate-900 border-slate-800">
                    {ref.severities.map((s) => <SelectItem key={s} value={s} className="mono text-xs">{s}</SelectItem>)}
                  </SelectContent>
                </Select>
              </div>
              <div>
                <Label className="mono text-[10px] uppercase tracking-widest text-slate-400">Wilayah</Label>
                <Select value={form.region} onValueChange={pickCity}>
                  <SelectTrigger data-testid="form-region" className="mt-1 bg-slate-950/60 border-slate-800 mono text-sm">
                    <SelectValue />
                  </SelectTrigger>
                  <SelectContent className="bg-slate-900 border-slate-800">
                    {INDO_CITIES.map((c) => <SelectItem key={c.name} value={c.name} className="mono text-xs">{c.name}</SelectItem>)}
                  </SelectContent>
                </Select>
              </div>
              <div>
                <Label className="mono text-[10px] uppercase tracking-widest text-slate-400">Platform</Label>
                <Select value={form.platform} onValueChange={(v) => setForm({ ...form, platform: v })}>
                  <SelectTrigger data-testid="form-platform" className="mt-1 bg-slate-950/60 border-slate-800 mono text-sm">
                    <SelectValue />
                  </SelectTrigger>
                  <SelectContent className="bg-slate-900 border-slate-800">
                    {ref.platforms.map((p) => <SelectItem key={p} value={p} className="mono text-xs">{p}</SelectItem>)}
                  </SelectContent>
                </Select>
              </div>
              {editing && (
                <div>
                  <Label className="mono text-[10px] uppercase tracking-widest text-slate-400">Status</Label>
                  <Select value={form.status} onValueChange={(v) => setForm({ ...form, status: v })}>
                    <SelectTrigger data-testid="form-status" className="mt-1 bg-slate-950/60 border-slate-800 mono text-sm">
                      <SelectValue />
                    </SelectTrigger>
                    <SelectContent className="bg-slate-900 border-slate-800">
                      {ref.statuses.map((s) => <SelectItem key={s} value={s} className="mono text-xs">{s}</SelectItem>)}
                    </SelectContent>
                  </Select>
                </div>
              )}
              <div>
                <Label className="mono text-[10px] uppercase tracking-widest text-slate-400">Pelapor</Label>
                <Input
                  data-testid="form-reporter"
                  value={form.reporter}
                  onChange={(e) => setForm({ ...form, reporter: e.target.value })}
                  className="mt-1 bg-slate-950/60 border-slate-800 mono text-sm"
                />
              </div>
            </div>
            <div>
              <Label className="mono text-[10px] uppercase tracking-widest text-slate-400">Deskripsi</Label>
              <Textarea
                data-testid="form-description"
                rows={3}
                value={form.description || ""}
                onChange={(e) => setForm({ ...form, description: e.target.value })}
                className="mt-1 bg-slate-950/60 border-slate-800 mono text-sm"
              />
            </div>
            <DialogFooter>
              <Button type="button" variant="ghost" onClick={() => setModalOpen(false)} className="mono text-xs uppercase tracking-widest text-slate-400">
                Batal
              </Button>
              <Button
                data-testid="form-submit-btn"
                type="submit"
                disabled={saving}
                className="mono text-xs uppercase tracking-widest bg-cyan-500 text-slate-950 hover:bg-cyan-400"
              >
                {saving ? "Menyimpan..." : editing ? "Update" : "Simpan"}
              </Button>
            </DialogFooter>
          </form>
        </DialogContent>
      </Dialog>

      {/* Delete confirmation */}
      <AlertDialog open={!!deleteId} onOpenChange={(o) => !o && setDeleteId(null)}>
        <AlertDialogContent className="bg-slate-900 border-slate-800">
          <AlertDialogHeader>
            <AlertDialogTitle className="mono uppercase tracking-widest text-red-400">Hapus Ancaman?</AlertDialogTitle>
            <AlertDialogDescription className="text-slate-400">
              Tindakan ini tidak dapat dibatalkan. Data ancaman akan dihapus permanen.
            </AlertDialogDescription>
          </AlertDialogHeader>
          <AlertDialogFooter>
            <AlertDialogCancel data-testid="delete-cancel-btn" className="mono text-xs uppercase tracking-widest bg-slate-800 border-slate-700 hover:bg-slate-700">Batal</AlertDialogCancel>
            <AlertDialogAction
              data-testid="delete-confirm-btn"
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
