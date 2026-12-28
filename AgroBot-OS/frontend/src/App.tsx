import { useCallback, useEffect, useRef, useState } from "react";
import {
  Activity,
  BookOpen,
  BrainCircuit,
  ChartNoAxesCombined,
  ChevronRight,
  CircleHelp,
  Droplets,
  Gamepad2,
  LayoutDashboard,
  Leaf,
  Maximize2,
  Menu,
  Moon,
  PanelLeftClose,
  PanelLeftOpen,
  Route,
  Settings as SettingsIcon,
  ShieldAlert,
  Sun,
  X,
} from "lucide-react";
import { AgroBotLogo } from "./components/AgroBotLogo";
import { api, token } from "./services/api";
import { useAgroBotSocket } from "./hooks/useAgroBotSocket";
import { Dashboard } from "./pages/Dashboard";
import { ManualDrive } from "./pages/ManualDrive";
import { RouteBuilder } from "./pages/RouteBuilder";
import { DiseaseDetection } from "./pages/DiseaseDetection";
import { DiseaseLibrary } from "./pages/DiseaseLibrary";
import { SmartSpraying } from "./pages/SmartSpraying";
import { Reports } from "./pages/Reports";
import { HardwareMonitoring } from "./pages/HardwareMonitoring";
import { ModelCentre } from "./pages/ModelCentre";
import { Settings } from "./pages/Settings";
import { About } from "./pages/About";
import { Presentation } from "./pages/Presentation";
import { Action, Badge, Card, Empty, Loading, Notice, Toast } from "./ui";

const groups = [
  {
    label: "Operations",
    items: [
      { id: "overview", title: "Overview", icon: LayoutDashboard },
      { id: "rover", title: "Rover Control", icon: Gamepad2 },
      { id: "missions", title: "Autonomous Missions", icon: Route },
    ],
  },
  {
    label: "Crop intelligence",
    items: [
      { id: "scanner", title: "AI Crop Scanner", icon: Leaf },
      { id: "library", title: "Disease Library", icon: BookOpen },
      { id: "spray", title: "Smart Spraying", icon: Droplets },
      { id: "analytics", title: "Field Analytics", icon: ChartNoAxesCombined },
    ],
  },
  {
    label: "System",
    items: [
      { id: "hardware", title: "Hardware Monitor", icon: Activity },
      { id: "models", title: "AI Model Centre", icon: BrainCircuit },
      { id: "settings", title: "System Settings", icon: SettingsIcon },
    ],
  },
  {
    label: "Evaluation",
    items: [
      { id: "presentation", title: "Presentation Mode", icon: Maximize2 },
      { id: "about", title: "About AgroBot", icon: CircleHelp },
    ],
  },
];
const pages = groups.flatMap((g) => g.items);
function App() {
  const [page, setPage] = useState("overview"),
    [theme, setTheme] = useState(
      localStorage.getItem("agrobot_theme") || "dark",
    ),
    [mobile, setMobile] = useState(false),
    [collapsed, setCollapsed] = useState(
      localStorage.getItem("agrobot_sidebar_collapsed") === "true",
    ),
    [splash, setSplash] = useState(true),
    [full, setFull] = useState(false);
  const [filter, setFilter] = useState(""),
    [lease, setLease] = useState(false),
    [auth, setAuth] = useState<boolean | null>(null),
    [logged, setLogged] = useState(Boolean(token())),
    [pin, setPin] = useState("");
  const [toast, setToast] = useState<{
      message: string;
      kind: "success" | "error";
    } | null>(null),
    toastTimer = useRef<number | undefined>(undefined);
  const { state, connected, history } = useAgroBotSocket();
  const notify = useCallback(
    (message: string, kind: "success" | "error" = "success") => {
      setToast({ message, kind });
      clearTimeout(toastTimer.current);
      toastTimer.current = window.setTimeout(() => setToast(null), 4000);
    },
    [],
  );
  useEffect(() => {
    document.documentElement.dataset.theme = theme;
    localStorage.setItem("agrobot_theme", theme);
  }, [theme]);
  useEffect(() => {
    localStorage.setItem("agrobot_sidebar_collapsed", String(collapsed));
  }, [collapsed]);
  useEffect(() => {
    const t = window.setTimeout(() => setSplash(false), 520);
    return () => clearTimeout(t);
  }, []);
  useEffect(() => {
    if (connected)
      api
        .getHealth()
        .then((h) => setAuth(h.auth_enabled))
        .catch(() => {});
  }, [connected]);
  useEffect(() => {
    if (!connected || auth === null || (auth && !logged)) {
      setLease(false);
      return;
    }
    let running = true,
      focused = document.hasFocus() && !document.hidden;
    let busy = false;
    const ping = async () => {
      if (!running || busy || !focused || document.hidden) return;
      busy = true;
      try {
        const status = await api.heartbeat();
        if (running && focused) setLease(status.active);
      } catch (e) {
        if (running) setLease(false);
        if (e instanceof Error && e.message.includes("authentication")) {
          sessionStorage.removeItem("agrobot_token");
          setLogged(false);
        }
      } finally {
        busy = false;
      }
    };
    const release = () => {
      focused = false;
      setLease(false);
      void api.release().catch(() => {});
    };
    const focus = () => {
      focused = true;
      void ping();
    };
    const visibility = () => {
      if (document.hidden) release();
      else focus();
    };
    window.addEventListener("blur", release);
    window.addEventListener("focus", focus);
    window.addEventListener("pagehide", release);
    document.addEventListener("visibilitychange", visibility);
    void ping();
    const id = window.setInterval(ping, 400);
    return () => {
      running = false;
      clearInterval(id);
      window.removeEventListener("blur", release);
      window.removeEventListener("focus", focus);
      window.removeEventListener("pagehide", release);
      document.removeEventListener("visibilitychange", visibility);
      setLease(false);
    };
  }, [connected, auth, logged]);
  useEffect(() => {
    const callback = () => {
      if (!document.fullscreenElement) setFull(false);
    };
    document.addEventListener("fullscreenchange", callback);
    return () => document.removeEventListener("fullscreenchange", callback);
  }, []);
  const navigate = useCallback((p: string) => {
    setPage(p);
    setMobile(false);
    setFull(false);
    if (document.fullscreenElement)
      void document.exitFullscreen().catch(() => {});
    if (p !== "analytics") setFilter("");
  }, []);
  const ready = connected && lease && (!auth || logged);
  const runtime = state && (
    <>
      {!connected && (
        <Notice danger>
          Live connection lost. Displayed telemetry may be stale. Operator
          controls are locked.
        </Notice>
      )}
      {state.safety.estop_latched && (
        <Notice danger>
          Emergency stop latched ·{" "}
          {state.safety.estop_reason || "Operator reset required"}
        </Notice>
      )}
      {page === "overview" && (
        <Dashboard
          state={state}
          connected={connected}
          ready={ready}
          history={history}
          notify={notify}
          onNavigate={navigate}
        />
      )}
      {page === "rover" && (
        <ManualDrive state={state} ready={ready} notify={notify} />
      )}
      {page === "missions" && (
        <RouteBuilder state={state} ready={ready} notify={notify} />
      )}
      {page === "scanner" && (
        <DiseaseDetection state={state} notify={notify} ready={ready} />
      )}
      {page === "spray" && (
        <SmartSpraying state={state} ready={ready} notify={notify} />
      )}
      {page === "hardware" && (
        <HardwareMonitoring
          state={state}
          history={history}
          connected={connected}
        />
      )}
      {page === "presentation" && (
        <Presentation
          state={state}
          notify={notify}
          onNavigate={navigate}
          full={full}
          setFull={setFull}
        />
      )}
    </>
  );
  const independent = [
    "library",
    "analytics",
    "models",
    "settings",
    "about",
  ].includes(page);
  return (
    <div
      className={
        "shell " +
        (collapsed ? "sidebar-collapsed " : "") +
        (full && page === "presentation" ? "presentation-full" : "")
      }
    >
      {splash && (
        <div className="startup-splash" aria-hidden="true">
          <div className="startup-card">
            <div className="brand-mark">
              <AgroBotLogo size={30} />
            </div>
            <div>
              <strong>
                AgroBot <span style={{ color: "var(--accent)" }}>OS</span> 2.1
              </strong>
              <small>Precision Agriculture &amp; Edge AI</small>
            </div>
          </div>
        </div>
      )}
      {mobile && (
        <div
          className="sidebar-backdrop"
          onClick={() => setMobile(false)}
          aria-hidden="true"
        />
      )}
      <aside className={"sidebar " + (mobile ? "open" : "")}>
        <div className="brand">
          <div className="brand-mark">
            <AgroBotLogo size={26} />
          </div>
          <div className="brand-text">
            <strong>
              AgroBot <span style={{ color: "var(--accent)" }}>OS</span>
            </strong>
            <small>PRECISION AGRICULTURE</small>
          </div>
          <button
            className="icon-button desktop-collapse"
            title={collapsed ? "Expand sidebar" : "Collapse sidebar"}
            aria-label={collapsed ? "Expand sidebar" : "Collapse sidebar"}
            onClick={() => setCollapsed((c) => !c)}
          >
            {collapsed ? (
              <PanelLeftOpen size={15} />
            ) : (
              <PanelLeftClose size={15} />
            )}
          </button>
          <button
            className="icon-button menu-toggle"
            title="Close menu"
            onClick={() => setMobile(false)}
          >
            <X size={15} />
          </button>
        </div>
        <nav className="nav" aria-label="Main navigation">
          {groups.map((g) => (
            <div key={g.label}>
              <div className="nav-label">{g.label}</div>
              {g.items.map((item) => (
                <button
                  key={item.id}
                  title={item.title}
                  aria-current={page === item.id ? "page" : undefined}
                  className={page === item.id ? "active" : ""}
                  onClick={() => navigate(item.id)}
                >
                  <item.icon size={18} />
                  <span className="nav-text">{item.title}</span>
                </button>
              ))}
            </div>
          ))}
        </nav>
        <div className="sidebar-bottom">
          <div className="brand-mark" style={{ height: 32, width: 32 }}>
            <Activity size={18} />
          </div>
          <div className="sidebar-bottom-text">
            <strong>Edge AI platform</strong>
            <small>Version 2.1 · Local operation</small>
          </div>
        </div>
      </aside>
      <div className="body">
        <header className="topbar">
          <div className="topbar-title">
            <button
              className="icon-button menu-toggle"
              title="Menu"
              onClick={() => setMobile(true)}
            >
              <Menu size={20} />
            </button>
            <span style={{ color: "var(--muted)" }}>AgroBot OS</span>
            <ChevronRight size={14} color="var(--muted)" />
            <span>{pages.find((p) => p.id === page)?.title}</span>
          </div>
          <div className="topbar-actions">
            <Badge tone={connected ? "good" : "danger"}>
              {connected ? "Live link" : "Disconnected"}
            </Badge>
            {state && (
              <Badge tone={state.simulation_mode ? "warn" : "good"}>
                {state.simulation_mode ? "SIMULATION" : "HARDWARE"}
              </Badge>
            )}
            {connected && auth === true && !logged && (
              <form
                className="login"
                onSubmit={async (e) => {
                  e.preventDefault();
                  try {
                    const r = await api.login(pin);
                    sessionStorage.setItem("agrobot_token", r.token);
                    setLogged(true);
                    setPin("");
                    notify("Operator authenticated");
                  } catch (e) {
                    notify(
                      e instanceof Error ? e.message : "Login failed",
                      "error",
                    );
                  }
                }}
              >
                <input
                  className="input"
                  type="password"
                  aria-label="Operator PIN"
                  placeholder="Operator PIN"
                  value={pin}
                  onChange={(e) => setPin(e.target.value)}
                />
                <button className="button primary">Unlock</button>
              </form>
            )}
            {connected && auth === true && logged && (
              <button
                className="button ghost"
                onClick={() => {
                  void api.release().catch(() => {});
                  sessionStorage.removeItem("agrobot_token");
                  setLogged(false);
                  setLease(false);
                }}
              >
                Lock
              </button>
            )}
            <button
              className="icon-button"
              title="Toggle theme"
              aria-label="Toggle light or dark theme"
              onClick={() => setTheme(theme === "dark" ? "light" : "dark")}
            >
              {theme === "dark" ? <Sun size={17} /> : <Moon size={17} />}
            </button>
            {state?.safety.estop_latched && (
              <Action
                disabled={!ready}
                notify={notify}
                variant="secondary"
                onClick={api.resetEstop}
              >
                Reset E-stop
              </Action>
            )}
            <Action
              notify={notify}
              variant="danger"
              onClick={api.triggerEstop}
              success="Emergency stop requested"
            >
              <ShieldAlert size={16} /> E-STOP
            </Action>
          </div>
        </header>
        <main className="content" id="main-content">
          {!independent &&
            (runtime || (
              <Card title="Connecting to AgroBot OS">
                <Loading />
                <Empty
                  text="Waiting for backend telemetry"
                  detail="Start the local backend or configure its origin."
                />
                <button
                  className="button primary"
                  onClick={() => navigate("settings")}
                >
                  Connection settings
                </button>
              </Card>
            ))}
          {page === "library" && (
            <DiseaseLibrary
              onHistory={(label) => {
                setFilter(label);
                setPage("analytics");
              }}
            />
          )}
          {page === "analytics" && (
            <Reports key={filter} initialLabel={filter} />
          )}
          {page === "models" && <ModelCentre />}
          {page === "settings" && (
            <Settings
              ready={ready}
              theme={theme}
              setTheme={setTheme}
              notify={notify}
            />
          )}
          {page === "about" && <About />}
        </main>
      </div>
      {toast && <Toast {...toast} />}
    </div>
  );
}
export default App;
