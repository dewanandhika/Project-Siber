import { useState } from "react";
import { useNavigate, Navigate } from "react-router-dom";
import { Shield, Terminal, Lock, Eye, EyeOff } from "lucide-react";
import { toast } from "sonner";
import { useAuth } from "@/lib/auth";
import ThemeToggle from "@/components/ThemeToggle";
import { Button } from "@/components/ui/button";
import { Input } from "@/components/ui/input";
import { Label } from "@/components/ui/label";

const DEMOS = [
  { label: "Super Admin", email: "admin@ceid.id", pass: "Admin@2026" },
  { label: "Analyst", email: "analyst@ceid.id", pass: "Analyst@2026" },
  { label: "Executive", email: "executive@ceid.id", pass: "Executive@2026" },
];

export default function LoginPage() {
  const { user, login, error } = useAuth();
  const nav = useNavigate();
  const [email, setEmail] = useState("");
  const [password, setPassword] = useState("");
  const [showPw, setShowPw] = useState(false);
  const [loading, setLoading] = useState(false);

  if (user && user !== null) return <Navigate to="/" replace />;

  const handleSubmit = async (e) => {
    e.preventDefault();
    setLoading(true);
    const ok = await login(email, password);
    setLoading(false);
    if (ok) {
      toast.success("Akses diberikan. Memasuki command center.");
      nav("/");
    } else {
      toast.error("Autentikasi gagal.");
    }
  };

  const quickFill = (d) => {
    setEmail(d.email);
    setPassword(d.pass);
  };

  return (
    <div className="min-h-screen relative flex items-center justify-center bg-background overflow-hidden">
      <div className="absolute inset-0 cyber-grid opacity-40" />
      <div className="absolute top-0 left-0 right-0 h-px bg-gradient-to-r from-transparent via-cyan-500/60 to-transparent" />
      <div className="absolute bottom-0 left-0 right-0 h-px bg-gradient-to-r from-transparent via-blue-500/60 to-transparent" />

      {/* Theme toggle top-right */}
      <div className="absolute top-4 right-4 z-20">
        <ThemeToggle />
      </div>

      <div className="relative z-10 w-full max-w-md mx-4">
        {/* Brand */}
        <div className="mb-8 text-center">
          <div className="inline-flex items-center gap-3 mb-3">
            <div className="w-11 h-11 rounded border border-cyan-500/40 flex items-center justify-center bg-cyan-500/10">
              <Shield className="w-6 h-6 text-cyan-400" />
            </div>
            <div className="text-left">
              <div className="mono text-2xl font-bold tracking-tight text-slate-100">CEID</div>
              <div className="mono text-[10px] tracking-[0.3em] text-cyan-400/80 uppercase">Cyber Executive Intelligence</div>
            </div>
          </div>
          <div className="mono text-xs text-slate-500 tracking-widest uppercase">// Secure Access Terminal</div>
        </div>

        {/* Card */}
        <form
          onSubmit={handleSubmit}
          className="relative bg-slate-900/70 backdrop-blur border border-slate-800 rounded-lg p-7"
          data-testid="login-form"
        >
          <div className="absolute -top-px left-6 right-6 h-px bg-gradient-to-r from-transparent via-cyan-400 to-transparent" />

          <div className="flex items-center gap-2 mb-6">
            <Terminal className="w-4 h-4 text-cyan-400" />
            <div className="mono text-xs uppercase tracking-widest text-slate-400">Authenticate</div>
            <div className="ml-auto flex items-center gap-1.5">
              <span className="w-2 h-2 rounded-full bg-emerald-400 blink-dot" />
              <span className="mono text-[10px] uppercase tracking-widest text-emerald-400">Online</span>
            </div>
          </div>

          <div className="space-y-4">
            <div>
              <Label htmlFor="email" className="mono text-[11px] uppercase tracking-widest text-slate-400">Email</Label>
              <Input
                id="email"
                data-testid="login-email-input"
                type="email"
                required
                autoComplete="email"
                value={email}
                onChange={(e) => setEmail(e.target.value)}
                className="mt-1.5 bg-slate-950/60 border-slate-800 text-slate-100 mono focus-visible:ring-cyan-500"
                placeholder="operator@ceid.id"
              />
            </div>
            <div>
              <Label htmlFor="password" className="mono text-[11px] uppercase tracking-widest text-slate-400">Password</Label>
              <div className="relative mt-1.5">
                <Input
                  id="password"
                  data-testid="login-password-input"
                  type={showPw ? "text" : "password"}
                  required
                  value={password}
                  onChange={(e) => setPassword(e.target.value)}
                  className="bg-slate-950/60 border-slate-800 text-slate-100 mono pr-10 focus-visible:ring-cyan-500"
                  placeholder="••••••••"
                />
                <button
                  type="button"
                  data-testid="login-toggle-pw-btn"
                  onClick={() => setShowPw((s) => !s)}
                  className="absolute right-2 top-1/2 -translate-y-1/2 text-slate-500 hover:text-cyan-400"
                >
                  {showPw ? <EyeOff className="w-4 h-4" /> : <Eye className="w-4 h-4" />}
                </button>
              </div>
            </div>

            {error && (
              <div data-testid="login-error" className="mono text-xs text-red-400 border border-red-500/30 bg-red-500/10 rounded p-2">
                {error}
              </div>
            )}

            <Button
              type="submit"
              data-testid="login-submit-btn"
              disabled={loading}
              className="w-full mono uppercase tracking-widest bg-cyan-500 text-slate-950 hover:bg-cyan-400 border-0"
            >
              <Lock className="w-4 h-4 mr-2" />
              {loading ? "Verifying..." : "Access Command Center"}
            </Button>
          </div>

          <div className="mt-6 border-t border-slate-800 pt-4">
            <div className="mono text-[10px] uppercase tracking-widest text-slate-500 mb-2">// Demo Access</div>
            <div className="grid grid-cols-3 gap-2">
              {DEMOS.map((d) => (
                <button
                  key={d.email}
                  type="button"
                  data-testid={`demo-${d.label.toLowerCase().replace(" ", "-")}-btn`}
                  onClick={() => quickFill(d)}
                  className="mono text-[10px] uppercase tracking-wider text-slate-400 hover:text-cyan-400 border border-slate-800 hover:border-cyan-500/50 rounded px-2 py-1.5 transition-colors bg-slate-950/40"
                >
                  {d.label}
                </button>
              ))}
            </div>
          </div>
        </form>

        <div className="mt-6 text-center mono text-[10px] uppercase tracking-widest text-slate-600">
          CLASSIFIED · Access Restricted · v1.0
        </div>
      </div>
    </div>
  );
}
