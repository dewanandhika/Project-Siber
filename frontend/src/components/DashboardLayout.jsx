import { Outlet, NavLink, useLocation } from "react-router-dom";
import { Shield, LayoutDashboard, ShieldAlert, Map, LogOut, Bell, User, ChevronRight, Briefcase, FileText, Ban, Menu, X } from "lucide-react";
import { useEffect, useState } from "react";
import { useAuth } from "@/lib/auth";
import api from "@/lib/api";
import ThemeToggle from "@/components/ThemeToggle";
import {
  DropdownMenu, DropdownMenuContent, DropdownMenuItem,
  DropdownMenuLabel, DropdownMenuSeparator, DropdownMenuTrigger,
} from "@/components/ui/dropdown-menu";

const NAV = [
  { to: "/", label: "Executive Overview", icon: LayoutDashboard, end: true, badge: null },
  { to: "/threats", label: "Threat Monitoring", icon: ShieldAlert, badge: null },
  { to: "/incidents", label: "Incident Management", icon: Briefcase, badge: null },
  { to: "/takedowns", label: "Takedown Monitoring", icon: Ban, badge: null },
  { to: "/map", label: "Digital Threat Map", icon: Map, badge: null },
  { to: "/reports", label: "Intelligence Report", icon: FileText, badge: null },
];

const DEFERRED = [
  { label: "Statistics", tag: "P2" },
  { label: "User Management", tag: "P2" },
];

const ROLE_LABEL = {
  super_admin: "Super Admin",
  analyst: "Analyst Cyber",
  executive: "Executive",
};

function getPageTitle(pathname) {
  if (pathname === "/") return "Executive Overview";
  if (pathname.startsWith("/reports")) return "Intelligence Report";
  if (pathname.startsWith("/takedowns")) return "Takedown Monitoring";
  if (pathname.startsWith("/threats") || pathname.startsWith("/incidents")) {
    return pathname.match(/\/(threats|incidents)\/[^/]+/) ? "Incident Detail" : "Threat Monitoring";
  }
  return "Digital Threat Map";
}

export default function DashboardLayout() {
  const { user, logout } = useAuth();
  const [alerts, setAlerts] = useState({ alerts: [], count: 0 });
  const [sidebarOpen, setSidebarOpen] = useState(false);
  const location = useLocation();

  useEffect(() => {
    let alive = true;
    const load = async () => {
      try {
        const { data } = await api.get("/dashboard/alerts");
        if (alive) setAlerts(data);
      } catch { /* ignore */ }
    };
    load();
    const t = setInterval(load, 60000);
    return () => { alive = false; clearInterval(t); };
  }, [location.pathname]);

  // Close sidebar on route change (mobile)
  useEffect(() => { setSidebarOpen(false); }, [location.pathname]);

  const initials = (user?.name || "?").split(" ").map((s) => s[0]).slice(0, 2).join("").toUpperCase();

  const sidebarContent = (
    <>
      <div className="p-5 border-b border-slate-800 flex items-center justify-between">
        <div className="flex items-center gap-2.5">
          <div className="w-9 h-9 rounded border border-cyan-500/50 bg-cyan-500/10 flex items-center justify-center">
            <Shield className="w-5 h-5 text-cyan-400" />
          </div>
          <div>
            <div className="mono font-bold text-lg leading-none tracking-tight">CEID</div>
            <div className="mono text-[9px] tracking-[0.25em] uppercase text-cyan-400/70 mt-1">Command Center</div>
          </div>
        </div>
        {/* Close button on mobile */}
        <button
          data-testid="close-sidebar-btn"
          onClick={() => setSidebarOpen(false)}
          className="lg:hidden w-8 h-8 rounded border border-slate-800 flex items-center justify-center text-slate-400 hover:text-red-400 hover:border-red-500/50"
        >
          <X className="w-4 h-4" />
        </button>
      </div>

      <nav className="p-3 flex-1 overflow-y-auto">
        <div className="mono text-[10px] uppercase tracking-widest text-slate-600 px-3 py-2">Operations</div>
        {NAV.map((item) => (
          <NavLink
            key={item.to}
            to={item.to}
            end={item.end}
            data-testid={`nav-${item.label.toLowerCase().replace(/\s+/g, "-")}`}
            className={({ isActive }) =>
              `group flex items-center gap-3 px-3 py-2.5 rounded text-sm mono relative border border-transparent ${
                isActive
                  ? "bg-cyan-500/10 text-cyan-300 border-cyan-500/30"
                  : "text-slate-400 hover:text-slate-100 hover:bg-slate-800/50"
              }`
            }
          >
            {({ isActive }) => (
              <>
                {isActive && <span className="absolute left-0 top-2 bottom-2 w-0.5 bg-cyan-400 rounded-r" />}
                <item.icon className="w-4 h-4 shrink-0" />
                <span className="uppercase text-[11px] tracking-wider">{item.label}</span>
                {isActive && <ChevronRight className="w-3.5 h-3.5 ml-auto" />}
              </>
            )}
          </NavLink>
        ))}

        <div className="mono text-[10px] uppercase tracking-widest text-slate-600 px-3 py-2 mt-6">Phase 2 — Coming</div>
        {DEFERRED.map((d) => (
          <div
            key={d.label}
            className="flex items-center gap-3 px-3 py-2 rounded text-slate-600 mono text-[11px] uppercase tracking-wider cursor-not-allowed"
          >
            <div className="w-4 h-4 rounded-sm border border-slate-800 shrink-0" />
            <span>{d.label}</span>
            <span className="ml-auto text-[9px] px-1.5 py-0.5 rounded bg-slate-900 border border-slate-800 text-slate-500">
              {d.tag}
            </span>
          </div>
        ))}
      </nav>

      <div className="p-3 border-t border-slate-800">
        <div className="mono text-[10px] text-slate-600 uppercase tracking-widest px-2 py-1 flex items-center">
          <span className="w-1.5 h-1.5 rounded-full bg-emerald-400 blink-dot mr-1.5" />
          System Online
        </div>
      </div>
    </>
  );

  return (
    <div className="min-h-screen flex bg-background text-slate-100">
      {/* Desktop sidebar */}
      <aside className="hidden lg:flex w-64 shrink-0 border-r border-slate-800 bg-slate-950/60 backdrop-blur flex-col">
        {sidebarContent}
      </aside>

      {/* Mobile sidebar drawer */}
      {sidebarOpen && (
        <div
          className="lg:hidden fixed inset-0 z-40 bg-black/60 backdrop-blur-sm"
          onClick={() => setSidebarOpen(false)}
          data-testid="sidebar-overlay"
        />
      )}
      <aside
        data-testid="mobile-sidebar"
        className={`lg:hidden fixed inset-y-0 left-0 z-50 w-72 border-r border-slate-800 bg-slate-950 flex flex-col transition-transform duration-200 ${
          sidebarOpen ? "translate-x-0" : "-translate-x-full"
        }`}
      >
        {sidebarContent}
      </aside>

      {/* Main */}
      <div className="flex-1 flex flex-col min-w-0">
        {/* Navbar */}
        <header className="h-14 border-b border-slate-800 bg-slate-950/70 backdrop-blur flex items-center px-3 sm:px-6 sticky top-0 z-30 gap-2">
          {/* Hamburger button - mobile only */}
          <button
            data-testid="open-sidebar-btn"
            onClick={() => setSidebarOpen(true)}
            className="lg:hidden w-9 h-9 rounded border border-slate-800 hover:border-cyan-500/50 bg-slate-900/50 flex items-center justify-center text-slate-300 shrink-0"
          >
            <Menu className="w-4 h-4" />
          </button>

          <div className="mono text-[10px] sm:text-[11px] uppercase tracking-widest text-slate-500 truncate min-w-0">
            <span className="text-cyan-400 hidden sm:inline">//</span>
            <span className="hidden sm:inline"> Command Center</span>
            <span className="text-slate-700 mx-2 hidden sm:inline">/</span>
            <span className="text-slate-300">{getPageTitle(location.pathname)}</span>
          </div>

          <div className="ml-auto flex items-center gap-2 shrink-0">
            <div className="mono text-[11px] text-slate-500 hidden xl:block">
              <span className="text-slate-400">{new Date().toLocaleDateString("id-ID", { weekday: "short", year: "numeric", month: "short", day: "numeric" })}</span>
              <span className="text-slate-700 mx-2">·</span>
              <span className="text-cyan-400">{new Date().toLocaleTimeString("id-ID", { hour: "2-digit", minute: "2-digit" })} WIB</span>
            </div>

            <ThemeToggle />

            <DropdownMenu>
              <DropdownMenuTrigger asChild>
                <button
                  data-testid="notifications-btn"
                  className="relative w-9 h-9 rounded border border-slate-800 hover:border-cyan-500/50 bg-slate-900/50 flex items-center justify-center"
                >
                  <Bell className="w-4 h-4 text-slate-300" />
                  {alerts.count > 0 && (
                    <span className="absolute -top-1 -right-1 min-w-[18px] h-[18px] rounded-full bg-red-500 mono text-[10px] font-bold flex items-center justify-center px-1 pulse-critical">
                      {alerts.count}
                    </span>
                  )}
                </button>
              </DropdownMenuTrigger>
              <DropdownMenuContent align="end" className="w-72 sm:w-80 bg-slate-900 border-slate-800">
                <DropdownMenuLabel className="mono text-[10px] uppercase tracking-widest text-cyan-400">
                  Early Warning Alerts
                </DropdownMenuLabel>
                <DropdownMenuSeparator className="bg-slate-800" />
                {alerts.alerts.length === 0 && (
                  <div className="p-4 mono text-xs text-slate-500 text-center">Tidak ada peringatan aktif</div>
                )}
                {alerts.alerts.slice(0, 6).map((a) => (
                  <div key={a.id} className="p-3 border-b border-slate-800 last:border-0">
                    <div className={`mono text-[10px] uppercase tracking-widest font-bold ${a.level === "critical" ? "text-red-400" : a.level === "high" ? "text-orange-400" : "text-yellow-400"}`}>
                      {a.title}
                    </div>
                    <div className="text-xs text-slate-300 mt-1">{a.message}</div>
                  </div>
                ))}
              </DropdownMenuContent>
            </DropdownMenu>

            <DropdownMenu>
              <DropdownMenuTrigger asChild>
                <button
                  data-testid="user-menu-btn"
                  className="flex items-center gap-2 h-9 px-2 sm:px-2.5 rounded border border-slate-800 hover:border-cyan-500/50 bg-slate-900/50"
                >
                  <div className="w-6 h-6 rounded-sm bg-gradient-to-br from-cyan-500 to-blue-600 mono text-[10px] font-bold flex items-center justify-center text-slate-950 shrink-0">
                    {initials}
                  </div>
                  <div className="text-left hidden md:block">
                    <div className="text-xs text-slate-100 leading-none mono truncate max-w-[120px]">{user?.name}</div>
                    <div className="text-[9px] mono uppercase tracking-widest text-cyan-400/70 mt-0.5">{ROLE_LABEL[user?.role] || user?.role}</div>
                  </div>
                </button>
              </DropdownMenuTrigger>
              <DropdownMenuContent align="end" className="bg-slate-900 border-slate-800 w-56">
                <DropdownMenuLabel className="mono text-xs">
                  <div className="text-slate-100 truncate">{user?.email}</div>
                  <div className="text-[10px] uppercase tracking-widest text-cyan-400/70 mt-0.5">{ROLE_LABEL[user?.role]}</div>
                </DropdownMenuLabel>
                <DropdownMenuSeparator className="bg-slate-800" />
                <DropdownMenuItem className="mono text-xs cursor-default text-slate-400">
                  <User className="w-4 h-4 mr-2" /> Profile (P2)
                </DropdownMenuItem>
                <DropdownMenuItem
                  data-testid="logout-btn"
                  onClick={logout}
                  className="mono text-xs text-red-400 focus:text-red-300 focus:bg-red-500/10 cursor-pointer"
                >
                  <LogOut className="w-4 h-4 mr-2" /> Logout
                </DropdownMenuItem>
              </DropdownMenuContent>
            </DropdownMenu>
          </div>
        </header>

        <main className="flex-1 overflow-auto p-3 sm:p-4 lg:p-6">
          <Outlet />
        </main>
      </div>
    </div>
  );
}
