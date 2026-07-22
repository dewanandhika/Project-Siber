import { useEffect, useRef, useState } from "react";
import { useParams, Link, useNavigate } from "react-router-dom";
import {
  ArrowLeft, FileText, MessageSquarePlus, Upload, User, Clock,
  Activity, FilePlus2, ArrowRightLeft, ShieldAlert, Download, Paperclip, X,
} from "lucide-react";
import { toast } from "sonner";
import api, { API, formatApiError } from "@/lib/api";
import { useAuth } from "@/lib/auth";
import { Button } from "@/components/ui/button";
import { Textarea } from "@/components/ui/textarea";
import { Select, SelectContent, SelectItem, SelectTrigger, SelectValue } from "@/components/ui/select";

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

const EVENT_ICON = {
  created: ShieldAlert,
  status_change: ArrowRightLeft,
  note: MessageSquarePlus,
  document: FilePlus2,
};

const EVENT_TONE = {
  created: "text-cyan-400 border-cyan-500/40 bg-cyan-500/10",
  status_change: "text-purple-400 border-purple-500/40 bg-purple-500/10",
  note: "text-emerald-400 border-emerald-500/40 bg-emerald-500/10",
  document: "text-orange-400 border-orange-500/40 bg-orange-500/10",
};

const STATUSES = ["new", "investigating", "analysis", "resolved"];

function formatBytes(n) {
  if (n < 1024) return `${n} B`;
  if (n < 1024 * 1024) return `${(n / 1024).toFixed(1)} KB`;
  return `${(n / (1024 * 1024)).toFixed(2)} MB`;
}

function formatTime(iso) {
  const d = new Date(iso);
  return d.toLocaleString("id-ID", { day: "2-digit", month: "short", year: "numeric", hour: "2-digit", minute: "2-digit" });
}

export default function IncidentDetailPage() {
  const { id } = useParams();
  const nav = useNavigate();
  const { user } = useAuth();
  const canEdit = user?.role === "super_admin" || user?.role === "analyst";

  const [threat, setThreat] = useState(null);
  const [events, setEvents] = useState([]);
  const [loading, setLoading] = useState(true);
  const [note, setNote] = useState("");
  const [posting, setPosting] = useState(false);
  const [uploading, setUploading] = useState(false);
  const [updatingStatus, setUpdatingStatus] = useState(false);
  const [file, setFile] = useState(null);
  const [fileDesc, setFileDesc] = useState("");
  const fileInputRef = useRef(null);

  const load = async () => {
    try {
      const { data } = await api.get(`/threats/${id}/timeline`);
      setThreat(data.threat);
      setEvents(data.events);
    } catch (e) {
      toast.error("Insiden tidak ditemukan");
      nav("/threats");
    } finally {
      setLoading(false);
    }
  };

  useEffect(() => {
    setLoading(true);
    load();
    // eslint-disable-next-line
  }, [id]);

  const postNote = async (e) => {
    e.preventDefault();
    const content = note.trim();
    if (!content) return;
    setPosting(true);
    try {
      await api.post(`/threats/${id}/timeline`, { content });
      setNote("");
      toast.success("Catatan ditambahkan");
      load();
    } catch (e) {
      toast.error(formatApiError(e.response?.data?.detail) || "Gagal");
    }
    setPosting(false);
  };

  const changeStatus = async (newStatus) => {
    if (newStatus === threat.status) return;
    setUpdatingStatus(true);
    try {
      await api.put(`/threats/${id}`, { status: newStatus });
      toast.success(`Status → ${newStatus}`);
      load();
    } catch (e) {
      toast.error(formatApiError(e.response?.data?.detail) || "Gagal");
    }
    setUpdatingStatus(false);
  };

  const pickFile = (e) => {
    const f = e.target.files?.[0];
    if (!f) return;
    if (f.size > 5 * 1024 * 1024) {
      toast.error("File melebihi batas 5MB");
      return;
    }
    setFile(f);
  };

  const uploadFile = async () => {
    if (!file) return;
    setUploading(true);
    try {
      const fd = new FormData();
      fd.append("file", file);
      fd.append("description", fileDesc);
      await api.post(`/threats/${id}/documents`, fd, {
        headers: { "Content-Type": "multipart/form-data" },
      });
      toast.success("Dokumen diunggah");
      setFile(null);
      setFileDesc("");
      if (fileInputRef.current) fileInputRef.current.value = "";
      load();
    } catch (e) {
      toast.error(formatApiError(e.response?.data?.detail) || "Gagal upload");
    }
    setUploading(false);
  };

  const downloadDoc = (docId, filename) => {
    const token = localStorage.getItem("ceid_token");
    const url = `${API}/documents/${docId}`;
    // Use fetch with auth then trigger download
    fetch(url, { headers: { Authorization: `Bearer ${token}` }, credentials: "include" })
      .then((r) => {
        if (!r.ok) throw new Error("Gagal");
        return r.blob();
      })
      .then((blob) => {
        const u = URL.createObjectURL(blob);
        const a = document.createElement("a");
        a.href = u;
        a.download = filename || "document";
        a.click();
        URL.revokeObjectURL(u);
      })
      .catch(() => toast.error("Gagal mengunduh dokumen"));
  };

  if (loading) {
    return <div className="mono text-slate-500 text-sm blink-dot">LOADING INCIDENT...</div>;
  }
  if (!threat) return null;

  const documents = events.filter((e) => e.type === "document" && e.document);

  return (
    <div className="space-y-4" data-testid="incident-detail-page">
      {/* Header */}
      <div className="flex items-center gap-3">
        <Link
          to="/threats"
          data-testid="back-to-threats"
          className="w-9 h-9 rounded border border-slate-800 hover:border-cyan-500/50 bg-slate-900/60 flex items-center justify-center text-slate-400 hover:text-cyan-400"
        >
          <ArrowLeft className="w-4 h-4" />
        </Link>
        <div>
          <div className="mono text-[10px] uppercase tracking-widest text-slate-500">Incident ID · {threat.id.slice(0, 8)}</div>
          <h1 className="mono text-xl font-bold text-slate-100 tracking-tight leading-tight">{threat.title}</h1>
        </div>
      </div>

      {/* Meta card */}
      <div className="border border-slate-800 bg-slate-900/40 rounded-lg p-4">
        <div className="grid grid-cols-2 sm:grid-cols-3 md:grid-cols-6 gap-3 sm:gap-4">
          <MetaItem label="Kategori" value={threat.category} />
          <MetaItem label="Severity">
            <span className={`mono text-[11px] uppercase tracking-widest font-bold px-2 py-0.5 rounded border ${SEV_COLOR[threat.severity]}`}>
              {threat.severity}
            </span>
          </MetaItem>
          <MetaItem label="Wilayah" value={threat.region} />
          <MetaItem label="Platform" value={threat.platform} />
          <MetaItem label="Pelapor" value={threat.reporter} />
          <MetaItem label="Status">
            {canEdit ? (
              <Select value={threat.status} onValueChange={changeStatus} disabled={updatingStatus}>
                <SelectTrigger data-testid="status-select" className="h-7 w-full bg-slate-950/60 border-slate-800 mono text-xs uppercase tracking-widest">
                  <SelectValue />
                </SelectTrigger>
                <SelectContent className="bg-slate-900 border-slate-800">
                  {STATUSES.map((s) => <SelectItem key={s} value={s} className="mono text-xs">{s}</SelectItem>)}
                </SelectContent>
              </Select>
            ) : (
              <span className={`mono text-[11px] uppercase tracking-widest px-2 py-0.5 rounded border ${STATUS_COLOR[threat.status]}`}>
                {threat.status}
              </span>
            )}
          </MetaItem>
        </div>
        {threat.description && (
          <div className="mt-4 pt-4 border-t border-slate-800">
            <div className="mono text-[10px] uppercase tracking-widest text-slate-500 mb-1">Deskripsi</div>
            <div className="text-sm text-slate-300">{threat.description}</div>
          </div>
        )}
      </div>

      <div className="grid grid-cols-1 lg:grid-cols-3 gap-4">
        {/* Timeline */}
        <div className="lg:col-span-2 border border-slate-800 bg-slate-900/40 rounded-lg p-4">
          <div className="flex items-center justify-between mb-4">
            <div>
              <div className="mono text-[11px] uppercase tracking-widest text-cyan-400 font-semibold">Timeline Penanganan</div>
              <div className="text-xs text-slate-500 mt-0.5">{events.length} peristiwa tercatat</div>
            </div>
            <Activity className="w-4 h-4 text-cyan-400" />
          </div>

          {/* Note composer */}
          {canEdit && (
            <form onSubmit={postNote} className="mb-5 border border-slate-800 bg-slate-950/40 rounded p-3" data-testid="note-composer">
              <div className="mono text-[10px] uppercase tracking-widest text-slate-500 mb-2 flex items-center gap-1.5">
                <MessageSquarePlus className="w-3 h-3 text-emerald-400" />
                Tambah Catatan Analyst
              </div>
              <Textarea
                data-testid="note-input"
                rows={2}
                placeholder="Tulis catatan investigasi, temuan, atau langkah tindak lanjut..."
                value={note}
                onChange={(e) => setNote(e.target.value)}
                className="bg-slate-950/80 border-slate-800 mono text-sm resize-none"
              />
              <div className="flex justify-end mt-2">
                <Button
                  type="submit"
                  data-testid="post-note-btn"
                  disabled={posting || !note.trim()}
                  size="sm"
                  className="mono text-[11px] uppercase tracking-widest bg-emerald-500 text-slate-950 hover:bg-emerald-400"
                >
                  {posting ? "Posting..." : "Post Note"}
                </Button>
              </div>
            </form>
          )}

          {/* Timeline events */}
          <div className="relative">
            {events.length === 0 && (
              <div className="mono text-xs text-slate-500 text-center py-6">Belum ada peristiwa</div>
            )}
            <div className="space-y-3">
              {events.map((ev, idx) => {
                const Icon = EVENT_ICON[ev.type] || Activity;
                const tone = EVENT_TONE[ev.type] || EVENT_TONE.note;
                return (
                  <div key={ev.id} data-testid={`event-${ev.type}`} className="relative flex gap-3">
                    {/* Rail */}
                    <div className="flex flex-col items-center">
                      <div className={`w-8 h-8 rounded-full border flex items-center justify-center ${tone} shrink-0`}>
                        <Icon className="w-3.5 h-3.5" />
                      </div>
                      {idx < events.length - 1 && <div className="flex-1 w-px bg-slate-800 mt-1" />}
                    </div>

                    {/* Body */}
                    <div className="flex-1 pb-3 min-w-0">
                      <div className="flex items-start justify-between gap-2 flex-wrap">
                        <div className="mono text-[11px] uppercase tracking-widest text-slate-200 font-semibold">
                          {ev.title}
                        </div>
                        <div className="mono text-[10px] text-slate-500 flex items-center gap-1">
                          <Clock className="w-3 h-3" />
                          {formatTime(ev.created_at)}
                        </div>
                      </div>
                      {ev.content && (
                        <div className="text-sm text-slate-300 mt-1 whitespace-pre-wrap break-words">{ev.content}</div>
                      )}
                      {ev.document && (
                        <button
                          data-testid={`download-doc-${ev.document.id}`}
                          onClick={() => downloadDoc(ev.document.id, ev.document.filename)}
                          className="mt-2 inline-flex items-center gap-2 px-2.5 py-1.5 rounded border border-slate-800 hover:border-orange-500/50 bg-slate-950/60 text-xs mono text-slate-300 hover:text-orange-400"
                        >
                          <FileText className="w-3.5 h-3.5" />
                          <span className="truncate max-w-[240px]">{ev.document.filename}</span>
                          <span className="text-slate-500">·</span>
                          <span className="text-slate-500">{formatBytes(ev.document.size)}</span>
                          <Download className="w-3 h-3 ml-1" />
                        </button>
                      )}
                      <div className="mono text-[10px] text-slate-500 mt-1 flex items-center gap-1.5">
                        <User className="w-3 h-3" />
                        {ev.author_name} <span className="text-slate-700">·</span> {ev.author_role}
                      </div>
                    </div>
                  </div>
                );
              })}
            </div>
          </div>
        </div>

        {/* Sidebar: docs + upload */}
        <div className="space-y-4">
          {canEdit && (
            <div className="border border-slate-800 bg-slate-900/40 rounded-lg p-4" data-testid="upload-card">
              <div className="mono text-[11px] uppercase tracking-widest text-cyan-400 font-semibold flex items-center gap-1.5">
                <Upload className="w-3.5 h-3.5" /> Upload Dokumen
              </div>
              <div className="text-[11px] text-slate-500 mt-0.5 mb-3">PDF, gambar, atau file bukti (max 5MB)</div>

              <input
                ref={fileInputRef}
                type="file"
                onChange={pickFile}
                data-testid="file-input"
                className="hidden"
              />
              {!file ? (
                <button
                  type="button"
                  data-testid="pick-file-btn"
                  onClick={() => fileInputRef.current?.click()}
                  className="w-full border border-dashed border-slate-700 hover:border-cyan-500/50 rounded p-4 text-slate-400 hover:text-cyan-400 flex flex-col items-center gap-1 mono text-xs"
                >
                  <Paperclip className="w-5 h-5" />
                  <span>Pilih File</span>
                </button>
              ) : (
                <div className="space-y-2">
                  <div className="flex items-center gap-2 border border-slate-800 bg-slate-950/60 rounded p-2">
                    <FileText className="w-4 h-4 text-cyan-400 shrink-0" />
                    <div className="min-w-0 flex-1">
                      <div className="mono text-xs text-slate-200 truncate">{file.name}</div>
                      <div className="mono text-[10px] text-slate-500">{formatBytes(file.size)}</div>
                    </div>
                    <button
                      type="button"
                      data-testid="clear-file-btn"
                      onClick={() => { setFile(null); if (fileInputRef.current) fileInputRef.current.value = ""; }}
                      className="text-slate-500 hover:text-red-400"
                    >
                      <X className="w-4 h-4" />
                    </button>
                  </div>
                  <Textarea
                    data-testid="file-desc"
                    rows={2}
                    placeholder="Deskripsi dokumen (opsional)..."
                    value={fileDesc}
                    onChange={(e) => setFileDesc(e.target.value)}
                    className="bg-slate-950/80 border-slate-800 mono text-xs resize-none"
                  />
                  <Button
                    data-testid="upload-btn"
                    onClick={uploadFile}
                    disabled={uploading}
                    size="sm"
                    className="w-full mono text-[11px] uppercase tracking-widest bg-cyan-500 text-slate-950 hover:bg-cyan-400"
                  >
                    {uploading ? "Uploading..." : "Upload"}
                  </Button>
                </div>
              )}
            </div>
          )}

          {/* Documents list */}
          <div className="border border-slate-800 bg-slate-900/40 rounded-lg p-4">
            <div className="mono text-[11px] uppercase tracking-widest text-cyan-400 font-semibold flex items-center gap-1.5">
              <FileText className="w-3.5 h-3.5" /> Dokumen Terlampir
            </div>
            <div className="text-[11px] text-slate-500 mt-0.5 mb-3">{documents.length} file</div>
            {documents.length === 0 && (
              <div className="mono text-xs text-slate-500 text-center py-4">Belum ada dokumen</div>
            )}
            <div className="space-y-2">
              {documents.map((ev) => (
                <button
                  key={ev.id}
                  data-testid={`doc-item-${ev.document.id}`}
                  onClick={() => downloadDoc(ev.document.id, ev.document.filename)}
                  className="w-full text-left flex items-center gap-2 border border-slate-800 hover:border-cyan-500/50 bg-slate-950/60 rounded p-2 group"
                >
                  <FileText className="w-4 h-4 text-cyan-400 shrink-0" />
                  <div className="min-w-0 flex-1">
                    <div className="mono text-xs text-slate-200 truncate group-hover:text-cyan-300">{ev.document.filename}</div>
                    <div className="mono text-[10px] text-slate-500">{formatBytes(ev.document.size)} · {formatTime(ev.created_at)}</div>
                  </div>
                  <Download className="w-3.5 h-3.5 text-slate-500 group-hover:text-cyan-400" />
                </button>
              ))}
            </div>
          </div>
        </div>
      </div>
    </div>
  );
}

function MetaItem({ label, value, children }) {
  return (
    <div>
      <div className="mono text-[10px] uppercase tracking-widest text-slate-500">{label}</div>
      <div className="mt-1 text-sm text-slate-200">{children ?? value}</div>
    </div>
  );
}
