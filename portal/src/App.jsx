import { useCallback, useEffect, useState } from 'react';
import {
  Activity,
  AlertTriangle,
  BadgeCheck,
  BedDouble,
  Briefcase,
  CheckCircle2,
  Droplets,
  ExternalLink,
  Fuel,
  HeartPulse,
  KeyRound,
  Layers,
  Lock,
  LogOut,
  Mail,
  Plane,
  Plus,
  RefreshCw,
  Server,
  ShieldAlert,
  ShieldCheck,
  UserCheck,
  Users,
  UserX,
} from 'lucide-react';

const GATEWAY_URL = (import.meta.env.VITE_GATEWAY_URL ?? 'http://localhost:8000').replace(/\/$/, '');

const ICONS = {
  oil: Droplets,
  leave: Plane,
  hazard: ShieldAlert,
  camp: BedDouble,
  recruitment: Briefcase,
  ftw: HeartPulse,
  permit: BadgeCheck,
  fuel: Fuel,
};

const DEMO_ACCOUNTS = [
  { label: 'Platform Admin', email: 'admin@mining.co.id' },
  { label: 'HSE Manager / KTT', email: 'hse.manager@mining.co.id' },
  { label: 'HRGA Manager', email: 'hrga.manager@mining.co.id' },
  { label: 'HRD Recruiter', email: 'hrd@mining.co.id' },
  { label: 'Permit & Camp Officer', email: 'permit.officer@mining.co.id' },
  { label: 'Superior Ops', email: 'superior.ops@mining.co.id' },
  { label: 'Employee (Ahmad)', email: 'employee1@mining.co.id' },
];

export default function App() {
  const [user, setUser] = useState(null);
  const [checkingAuth, setCheckingAuth] = useState(true);
  const [tab, setTab] = useState('apps');

  // SSO Login state
  const [email, setEmail] = useState('admin@mining.co.id');
  const [password, setPassword] = useState('password123');
  const [loginBusy, setLoginBusy] = useState(false);
  const [loginError, setLoginError] = useState('');

  // Gateway health & Redis Event Bus state
  const [health, setHealth] = useState(null);
  const [loadingHealth, setLoadingHealth] = useState(false);
  const [healthError, setHealthError] = useState('');
  const [lastChecked, setLastChecked] = useState('');
  const [eventData, setEventData] = useState({ redis_status: 'UNKNOWN', channels: [], items: [] });
  const [loadingEvents, setLoadingEvents] = useState(false);

  // Centralized Identity Directory (Admin)
  const [dirUsers, setDirUsers] = useState([]);
  const [dirMeta, setDirMeta] = useState({ sites: [], departments: [], roles: [] });
  const [dirMsg, setDirMsg] = useState('');
  const [showAddUser, setShowAddUser] = useState(false);
  const [newUser, setNewUser] = useState({
    employee_code: '',
    full_name: '',
    email: '',
    position_title: '',
    password: 'password123',
    site_id: '',
    department_id: '',
    role_id: '',
  });

  const isAdmin = Boolean(
    user?.permissions?.includes('*') || user?.permissions?.includes('rbac:manage')
  );

  const checkSession = useCallback(async () => {
    setCheckingAuth(true);
    try {
      const res = await fetch(`${GATEWAY_URL}/auth/me`, { credentials: 'include' });
      if (res.ok) {
        const data = await res.json();
        setUser(data.user || null);
      } else {
        setUser(null);
      }
    } catch {
      setUser(null);
    } finally {
      setCheckingAuth(false);
    }
  }, []);

  const loadHealth = useCallback(async () => {
    setLoadingHealth(true);
    setHealthError('');
    try {
      const res = await fetch(`${GATEWAY_URL}/gateway/health`, { credentials: 'include' });
      if (!res.ok) throw new Error(`HTTP ${res.status}`);
      setHealth(await res.json());
      setLastChecked(new Date().toLocaleTimeString());
    } catch {
      setHealthError(`Cannot reach BFF API Gateway at ${GATEWAY_URL}. Run .\\start-all.cmd first.`);
    } finally {
      setLoadingHealth(false);
    }
  }, []);

  const loadDirectory = useCallback(async () => {
    if (!isAdmin) return;
    try {
      const [uRes, mRes] = await Promise.all([
        fetch(`${GATEWAY_URL}/svc/identity/api/v1/users`, { credentials: 'include' }),
        fetch(`${GATEWAY_URL}/svc/identity/api/v1/directory/meta`, { credentials: 'include' }),
      ]);
      if (uRes.ok) setDirUsers((await uRes.json()).items || []);
      if (mRes.ok) {
        const meta = await mRes.json();
        setDirMeta(meta);
        setNewUser((p) => ({
          ...p,
          site_id: p.site_id || meta.sites?.[0]?.id || '',
          department_id: p.department_id || meta.departments?.[0]?.id || '',
          role_id: p.role_id || meta.roles?.[0]?.id || '',
        }));
      }
    } catch {
      // Ignore if offline
    }
  }, [isAdmin]);

  const loadEvents = useCallback(async () => {
    setLoadingEvents(true);
    try {
      const res = await fetch(`${GATEWAY_URL}/gateway/events?limit=30`, { credentials: 'include' });
      if (res.ok) setEventData(await res.json());
    } catch {
      // Ignore if offline
    } finally {
      setLoadingEvents(false);
    }
  }, []);

  useEffect(() => {
    checkSession();
    loadHealth();
  }, [checkSession, loadHealth]);

  useEffect(() => {
    if (user && tab === 'directory' && isAdmin) {
      loadDirectory();
    }
    if (user && tab === 'events') {
      loadEvents();
    }
  }, [user, tab, isAdmin, loadDirectory, loadEvents]);

  const handleLogin = async (e) => {
    e.preventDefault();
    setLoginBusy(true);
    setLoginError('');
    try {
      const res = await fetch(`${GATEWAY_URL}/auth/login`, {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        credentials: 'include',
        body: JSON.stringify({ email: email.trim(), password }),
      });
      const data = await res.json().catch(() => null);
      if (!res.ok) throw new Error(data?.detail || `Sign-in failed (HTTP ${res.status}).`);
      setUser(data.user);
      loadHealth();
    } catch (err) {
      setLoginError(err.message || 'Unable to sign in via SSO.');
    } finally {
      setLoginBusy(false);
    }
  };

  const handleSingleLogout = async () => {
    try {
      await fetch(`${GATEWAY_URL}/auth/logout`, { method: 'POST', credentials: 'include' });
    } catch {
      // Ignore
    }
    setUser(null);
    setTab('apps');
  };

  const handleCreateUser = async (e) => {
    e.preventDefault();
    setDirMsg('');
    try {
      const res = await fetch(`${GATEWAY_URL}/svc/identity/api/v1/users`, {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        credentials: 'include',
        body: JSON.stringify({
          employee_code: newUser.employee_code,
          full_name: newUser.full_name,
          email: newUser.email,
          position_title: newUser.position_title,
          password: newUser.password,
          site_id: newUser.site_id || null,
          department_id: newUser.department_id || null,
          role_ids: newUser.role_id ? [newUser.role_id] : [],
        }),
      });
      const data = await res.json().catch(() => null);
      if (!res.ok) throw new Error(data?.detail || 'Failed to create SSO user.');
      setDirMsg(`SSO User "${data.full_name}" (${data.employee_code}) created — immediately active across all 7 apps!`);
      setShowAddUser(false);
      setNewUser((p) => ({ ...p, employee_code: '', full_name: '', email: '', position_title: '' }));
      loadDirectory();
    } catch (err) {
      setDirMsg(`Error: ${err.message}`);
    }
  };

  const handleToggleActive = async (u) => {
    try {
      const res = await fetch(`${GATEWAY_URL}/svc/identity/api/v1/users/${u.id}`, {
        method: 'PATCH',
        headers: { 'Content-Type': 'application/json' },
        credentials: 'include',
        body: JSON.stringify({ is_active: !u.is_active }),
      });
      if (res.ok) {
        setDirMsg(`User ${u.full_name} is now ${!u.is_active ? 'ACTIVE' : 'DEACTIVATED (all SSO sessions revoked)'}.`);
        loadDirectory();
      }
    } catch {
      // Ignore
    }
  };

  if (checkingAuth) {
    return (
      <div className="min-h-screen bg-canvas flex items-center justify-center p-6">
        <div className="bg-surface shadow-sm p-6 text-[14px] font-bold text-brand">
          Verifying OIDC RS256 Single Sign-On session...
        </div>
      </div>
    );
  }

  if (!user) {
    return (
      <div className="min-h-screen bg-canvas flex items-center justify-center p-4">
        <div className="w-full max-w-[490px] bg-surface shadow-md p-6 sm:p-8 flex flex-col gap-5">
          <div className="w-full h-[3px] bg-sky -mt-6 sm:-mt-8 mb-1" />
          <div className="flex items-center gap-3">
            <div className="w-10 h-10 bg-brand text-surface flex items-center justify-center">
              <ShieldCheck className="w-6 h-6" />
            </div>
            <div>
              <div className="font-extrabold text-[19px] text-ink leading-tight">
                Mining Operations Platform SSO
              </div>
              <div className="text-[12px] text-ink-muted">
                Industry-Standard OIDC RS256 + JWKS + HttpOnly BFF Cookie
              </div>
            </div>
          </div>

          <div className="bg-sky-tint p-3 text-[12px] text-ink-secondary leading-relaxed">
            <strong className="text-brand">One Login for All 8 Microservices:</strong> Sign in once here and open
            OilFlow, RosterFlow, HazardFlow, CampFlow, TalentFlow, SafeFit, MinePass, or FuelFlow automatically — with{' '}
            <strong>zero tokens stored in localStorage</strong>.
          </div>

          {loginError && (
            <div className="bg-danger-soft text-danger p-3 text-[13px] font-semibold">
              {loginError}
            </div>
          )}

          <form onSubmit={handleLogin} className="flex flex-col gap-3.5">
            <div>
              <label className="block text-[12px] font-bold text-ink mb-1">Work Email</label>
              <div className="relative">
                <Mail className="w-4 h-4 text-ink-muted absolute left-3 top-2.5" />
                <input
                  type="email"
                  value={email}
                  onChange={(e) => setEmail(e.target.value)}
                  required
                  className="w-full bg-canvas pl-9 pr-3 py-2 text-[14px] text-ink focus:outline-none focus:ring-2 focus:ring-sky"
                />
              </div>
            </div>
            <div>
              <label className="block text-[12px] font-bold text-ink mb-1">Password</label>
              <div className="relative">
                <Lock className="w-4 h-4 text-ink-muted absolute left-3 top-2.5" />
                <input
                  type="password"
                  value={password}
                  onChange={(e) => setPassword(e.target.value)}
                  required
                  className="w-full bg-canvas pl-9 pr-3 py-2 text-[14px] text-ink focus:outline-none focus:ring-2 focus:ring-sky"
                />
              </div>
            </div>
            <button
              type="submit"
              disabled={loginBusy}
              className="w-full bg-brand text-surface py-2.5 font-bold text-[14px] hover:opacity-95 cursor-pointer disabled:opacity-60 mt-1"
            >
              {loginBusy ? 'Signing in via OIDC RS256...' : 'Sign In Once (SSO)'}
            </button>
          </form>

          <div className="bg-canvas p-3.5 text-[12px] flex flex-col gap-1.5">
            <div className="font-bold text-brand">Centralized SSO Accounts (Password: password123)</div>
            <div className="flex flex-wrap gap-1.5">
              {DEMO_ACCOUNTS.map((acc) => (
                <button
                  key={acc.email}
                  type="button"
                  onClick={() => {
                    setEmail(acc.email);
                    setPassword('password123');
                  }}
                  className="bg-surface shadow-xs px-2.5 py-1 text-[11px] font-bold text-brand hover:bg-sky-tint cursor-pointer"
                >
                  {acc.label}
                </button>
              ))}
            </div>
          </div>
        </div>
      </div>
    );
  }

  const services = health?.services || [];
  const idp = health?.identity_provider;

  return (
    <div className="min-h-screen bg-canvas text-ink">
      <header className="bg-surface shadow-sm sticky top-0 z-20">
        <div className="max-w-[1280px] mx-auto px-5 sm:px-8 h-16 flex items-center justify-between gap-4">
          <div className="flex items-center gap-3">
            <div className="w-9 h-9 bg-brand text-surface flex items-center justify-center shadow-xs">
              <Layers className="w-5 h-5" />
            </div>
            <div>
              <div className="font-extrabold text-[17px] text-ink leading-tight">
                Mining Operations Platform
              </div>
              <div className="text-[11px] text-ink-muted">
                OIDC RS256 JWKS &bull; HttpOnly BFF Cookie SSO &bull; Zero-Trust Microservices
              </div>
            </div>
          </div>

          <div className="flex items-center gap-3">
            <div className="hidden sm:block text-right">
              <div className="text-[13px] font-bold text-ink">{user.full_name}</div>
              <div className="text-[11px] text-ink-muted">
                {user.employee_code} &bull; {(user.roles || []).map((r) => r.name).join(', ')}
              </div>
            </div>
            <button
              type="button"
              onClick={handleSingleLogout}
              className="inline-flex items-center gap-1.5 bg-canvas text-danger px-3 py-2 text-[12px] font-bold hover:bg-danger-soft cursor-pointer"
              title="Revoke SSO session across all 7 applications"
            >
              <LogOut className="w-3.5 h-3.5" />
              Single Logout
            </button>
          </div>
        </div>
      </header>

      <main className="max-w-[1280px] mx-auto px-5 sm:px-8 py-7 flex flex-col gap-6">
        {/* Nav Tabs + Live Health Pill */}
        <div className="flex flex-wrap items-center justify-between gap-3">
          <div className="flex flex-wrap gap-2">
            <button
              type="button"
              onClick={() => setTab('apps')}
              className={`inline-flex items-center gap-2 px-4 py-2 text-[13px] font-bold cursor-pointer ${
                tab === 'apps' ? 'bg-brand text-surface shadow-xs' : 'bg-surface text-ink shadow-xs'
              }`}
            >
              <Server className="w-4 h-4" />
              Applications &amp; Health ({health?.up_count ?? 0}/{health?.total_services ?? 8})
            </button>
            <button
              type="button"
              onClick={() => setTab('events')}
              className={`inline-flex items-center gap-2 px-4 py-2 text-[13px] font-bold cursor-pointer ${
                tab === 'events' ? 'bg-brand text-surface shadow-xs' : 'bg-surface text-ink shadow-xs'
              }`}
            >
              <Activity className="w-4 h-4" />
              Redis Event Bus ({health?.redis_event_bus?.events_logged ?? eventData.items.length})
            </button>
            {isAdmin && (
              <button
                type="button"
                onClick={() => setTab('directory')}
                className={`inline-flex items-center gap-2 px-4 py-2 text-[13px] font-bold cursor-pointer ${
                  tab === 'directory' ? 'bg-brand text-surface shadow-xs' : 'bg-surface text-ink shadow-xs'
                }`}
              >
                <Users className="w-4 h-4" />
                Centralized Identity Directory
              </button>
            )}
          </div>

          <div className="flex flex-wrap items-center gap-2">
            {health?.redis_event_bus && (
              <span
                className={`inline-flex items-center gap-1.5 px-3 py-1.5 text-[12px] font-bold ${
                  health.redis_event_bus.status === 'UP' ? 'bg-sky-tint text-brand' : 'bg-danger-soft text-danger'
                }`}
              >
                <Activity className="w-3.5 h-3.5" />
                Redis Pub/Sub: {health.redis_event_bus.status}
              </span>
            )}
            {idp && (
              <span
                className={`inline-flex items-center gap-1.5 px-3 py-1.5 text-[12px] font-bold ${
                  idp.status === 'UP' ? 'bg-sky-tint text-brand' : 'bg-danger-soft text-danger'
                }`}
              >
                <KeyRound className="w-3.5 h-3.5" />
                Identity RS256: {idp.status} ({idp.latency_ms}ms)
              </span>
            )}
            <button
              type="button"
              onClick={loadHealth}
              disabled={loadingHealth}
              className="inline-flex items-center gap-1.5 bg-surface shadow-xs px-3 py-1.5 text-[12px] font-bold text-brand hover:bg-sky-tint cursor-pointer"
            >
              <RefreshCw className={`w-3.5 h-3.5 ${loadingHealth ? 'animate-spin' : ''}`} />
              Refresh
            </button>
          </div>
        </div>

        {healthError && (
          <div className="bg-surface shadow-sm p-4 border-l-4 border-danger text-danger text-[13px] font-bold">
            {healthError}
          </div>
        )}

        {tab === 'apps' && (
          <>
            <section className="bg-surface shadow-sm p-5 flex flex-wrap items-center justify-between gap-4">
              <div>
                <div className="inline-flex items-center gap-1.5 text-[11px] font-extrabold uppercase text-brand bg-sky-tint px-2.5 py-1 mb-1.5">
                  <CheckCircle2 className="w-3.5 h-3.5" />
                  SSO Active — HttpOnly Cookie (Zero Tokens in localStorage)
                </div>
                <h1 className="text-[20px] font-extrabold text-ink">
                  Click any application below to launch directly without logging in again
                </h1>
                <p className="text-[13px] text-ink-muted mt-0.5">
                  Every request is verified cryptographically with RS256 JWKS at both the Gateway and downstream microservice (Zero-Trust).
                </p>
              </div>
              {lastChecked && (
                <div className="text-[12px] text-ink-muted">
                  Last checked: <strong className="text-ink">{lastChecked}</strong>
                </div>
              )}
            </section>

            <section className="grid grid-cols-1 md:grid-cols-2 xl:grid-cols-3 gap-5">
              {services.map((svc) => {
                const IconComp = ICONS[svc.slug] || Server;
                const isUp = svc.status === 'UP';
                return (
                  <div key={svc.slug} className="bg-surface shadow-sm p-5 flex flex-col gap-3.5">
                    <div className="flex items-start justify-between gap-3">
                      <div className="flex items-center gap-3">
                        <div className="w-10 h-10 bg-sky-tint text-brand flex items-center justify-center shrink-0">
                          <IconComp className="w-5 h-5" />
                        </div>
                        <div>
                          <div className="text-[11px] font-bold uppercase text-ink-muted">{svc.category}</div>
                          <h2 className="text-[16px] font-extrabold text-ink">{svc.brand}</h2>
                        </div>
                      </div>
                      <span
                        className={`px-2.5 py-1 text-[11px] font-extrabold ${
                          isUp ? 'bg-sky-tint text-brand' : 'bg-canvas text-ink-muted'
                        }`}
                      >
                        {isUp ? `ONLINE • ${svc.latency_ms}ms` : 'OFFLINE'}
                      </span>
                    </div>

                    <div>
                      <div className="font-bold text-[14px] text-ink">{svc.name}</div>
                      <p className="text-[13px] text-ink-muted mt-1 leading-relaxed">{svc.description}</p>
                    </div>

                    <div className="bg-canvas p-2.5 text-[11px] font-mono text-ink-secondary">
                      <div>{svc.gateway_api_base}</div>
                      <div className="text-ink-muted">
                        Upstream :{svc.backend_port} &bull; UI :{svc.frontend_port} &bull; DB {svc.database}
                      </div>
                    </div>

                    <div className="mt-auto flex items-center gap-2 pt-1">
                      <a
                        href={svc.frontend_url}
                        target="_blank"
                        rel="noopener noreferrer"
                        className="inline-flex items-center justify-center gap-1.5 flex-1 bg-brand text-surface px-3.5 py-2 text-[13px] font-bold hover:opacity-90"
                      >
                        Open {svc.brand} (SSO)
                        <ExternalLink className="w-3.5 h-3.5" />
                      </a>
                      <a
                        href={`${GATEWAY_URL}/svc/${svc.slug}/docs`}
                        target="_blank"
                        rel="noopener noreferrer"
                        className="inline-flex items-center gap-1 bg-canvas text-brand px-3 py-2 text-[12px] font-bold hover:bg-sky-tint"
                      >
                        <Activity className="w-3.5 h-3.5" />
                        API
                      </a>
                    </div>
                  </div>
                );
              })}
            </section>
          </>
        )}

        {tab === 'directory' && isAdmin && (
          <section className="flex flex-col gap-5">
            <div className="bg-surface shadow-sm p-5 flex flex-wrap items-center justify-between gap-3">
              <div>
                <h2 className="text-[18px] font-extrabold text-ink">
                  Centralized Identity Directory (Single Source of Truth — mining_identity_db)
                </h2>
                <p className="text-[13px] text-ink-muted">
                  Create, deactivate, or update users once here — changes apply immediately across all 7 microservices with JIT sync.
                </p>
              </div>
              <button
                type="button"
                onClick={() => setShowAddUser((v) => !v)}
                className="inline-flex items-center gap-1.5 bg-brand text-surface px-4 py-2 text-[13px] font-bold cursor-pointer"
              >
                <Plus className="w-4 h-4" />
                {showAddUser ? 'Close Form' : 'Add SSO User'}
              </button>
            </div>

            {dirMsg && (
              <div className="bg-sky-tint text-brand p-3.5 text-[13px] font-bold">{dirMsg}</div>
            )}

            {showAddUser && (
              <form
                onSubmit={handleCreateUser}
                className="bg-surface shadow-md p-5 grid grid-cols-1 md:grid-cols-4 gap-3.5 items-end"
              >
                <div>
                  <label className="block text-[12px] font-bold mb-1">Employee ID (NIK)</label>
                  <input
                    value={newUser.employee_code}
                    onChange={(e) => setNewUser((p) => ({ ...p, employee_code: e.target.value }))}
                    placeholder="EMP-099"
                    required
                    className="w-full bg-canvas px-3 py-2 text-[13px]"
                  />
                </div>
                <div>
                  <label className="block text-[12px] font-bold mb-1">Full Name</label>
                  <input
                    value={newUser.full_name}
                    onChange={(e) => setNewUser((p) => ({ ...p, full_name: e.target.value }))}
                    placeholder="Andi Saputra"
                    required
                    className="w-full bg-canvas px-3 py-2 text-[13px]"
                  />
                </div>
                <div>
                  <label className="block text-[12px] font-bold mb-1">Work Email</label>
                  <input
                    type="email"
                    value={newUser.email}
                    onChange={(e) => setNewUser((p) => ({ ...p, email: e.target.value }))}
                    placeholder="andi@mining.co.id"
                    required
                    className="w-full bg-canvas px-3 py-2 text-[13px]"
                  />
                </div>
                <div>
                  <label className="block text-[12px] font-bold mb-1">Initial Password</label>
                  <input
                    type="password"
                    value={newUser.password}
                    onChange={(e) => setNewUser((p) => ({ ...p, password: e.target.value }))}
                    required
                    className="w-full bg-canvas px-3 py-2 text-[13px]"
                  />
                </div>
                <div>
                  <label className="block text-[12px] font-bold mb-1">Site</label>
                  <select
                    value={newUser.site_id}
                    onChange={(e) => setNewUser((p) => ({ ...p, site_id: e.target.value }))}
                    className="w-full bg-canvas px-3 py-2 text-[13px]"
                  >
                    {dirMeta.sites.map((s) => (
                      <option key={s.id} value={s.id}>
                        {s.code} — {s.name}
                      </option>
                    ))}
                  </select>
                </div>
                <div>
                  <label className="block text-[12px] font-bold mb-1">Department</label>
                  <select
                    value={newUser.department_id}
                    onChange={(e) => setNewUser((p) => ({ ...p, department_id: e.target.value }))}
                    className="w-full bg-canvas px-3 py-2 text-[13px]"
                  >
                    {dirMeta.departments.map((d) => (
                      <option key={d.id} value={d.id}>
                        {d.name}
                      </option>
                    ))}
                  </select>
                </div>
                <div>
                  <label className="block text-[12px] font-bold mb-1">Platform Role</label>
                  <select
                    value={newUser.role_id}
                    onChange={(e) => setNewUser((p) => ({ ...p, role_id: e.target.value }))}
                    className="w-full bg-canvas px-3 py-2 text-[13px]"
                  >
                    {dirMeta.roles.map((r) => (
                      <option key={r.id} value={r.id}>
                        {r.name}
                      </option>
                    ))}
                  </select>
                </div>
                <button
                  type="submit"
                  className="bg-brand text-surface py-2 px-4 font-bold text-[13px] cursor-pointer"
                >
                  Save SSO User
                </button>
              </form>
            )}

            <div className="bg-surface shadow-sm overflow-x-auto">
              <table className="w-full text-left border-collapse text-[13px]">
                <thead>
                  <tr className="bg-canvas text-ink-muted text-[11px] uppercase">
                    <th className="p-3.5">NIK / Name</th>
                    <th className="p-3.5">Email</th>
                    <th className="p-3.5">Platform Roles</th>
                    <th className="p-3.5">Site / Dept</th>
                    <th className="p-3.5">Status</th>
                    <th className="p-3.5">Action</th>
                  </tr>
                </thead>
                <tbody>
                  {dirUsers.map((u) => (
                    <tr key={u.id} className="border-t border-canvas">
                      <td className="p-3.5">
                        <div className="font-bold text-ink">{u.full_name}</div>
                        <div className="text-[11px] text-ink-muted">{u.employee_code}</div>
                      </td>
                      <td className="p-3.5">{u.email}</td>
                      <td className="p-3.5">
                        <div className="flex flex-wrap gap-1">
                          {(u.roles || []).map((r) => (
                            <span key={r.id} className="bg-sky-tint text-brand px-2 py-0.5 text-[11px] font-bold">
                              {r.name}
                            </span>
                          ))}
                        </div>
                      </td>
                      <td className="p-3.5 text-[12px] text-ink-secondary">
                        {u.site_name || '-'} / {u.department_name || '-'}
                      </td>
                      <td className="p-3.5">
                        <span
                          className={`px-2 py-0.5 text-[11px] font-bold ${
                            u.is_active ? 'bg-sky-tint text-brand' : 'bg-danger-soft text-danger'
                          }`}
                        >
                          {u.is_active ? 'ACTIVE' : 'INACTIVE'}
                        </span>
                      </td>
                      <td className="p-3.5">
                        <button
                          type="button"
                          onClick={() => handleToggleActive(u)}
                          className="inline-flex items-center gap-1 bg-canvas px-2.5 py-1 text-[12px] font-bold text-ink hover:bg-sky-tint cursor-pointer"
                        >
                          {u.is_active ? <UserX className="w-3.5 h-3.5 text-danger" /> : <UserCheck className="w-3.5 h-3.5 text-brand" />}
                          {u.is_active ? 'Deactivate' : 'Activate'}
                        </button>
                      </td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
          </section>
        )}

        {tab === 'events' && (
          <section className="flex flex-col gap-5">
            <div className="bg-surface shadow-sm p-5 flex flex-wrap items-center justify-between gap-4">
              <div>
                <div className="inline-flex items-center gap-1.5 text-[11px] font-extrabold uppercase text-brand bg-sky-tint px-2.5 py-1 mb-1.5">
                  <Activity className="w-3.5 h-3.5" />
                  Redis Pub/Sub Cross-Service Event Bus ({eventData.redis_status})
                </div>
                <h2 className="text-[18px] font-extrabold text-ink">
                  Automated Cross-Service Transactions
                </h2>
                <p className="text-[13px] text-ink-muted mt-0.5">
                  Domain events published by Recruitment, Leave, Fit-To-Work, and Hazard automatically synchronize Identity, Camp Mess/Catering, and Permit Cards in real time.
                </p>
              </div>
              <button
                type="button"
                onClick={loadEvents}
                disabled={loadingEvents}
                className="inline-flex items-center gap-1.5 bg-brand text-surface px-4 py-2 text-[12px] font-bold hover:opacity-90 cursor-pointer"
              >
                <RefreshCw className={`w-3.5 h-3.5 ${loadingEvents ? 'animate-spin' : ''}`} />
                Refresh Feed
              </button>
            </div>

            <div className="grid grid-cols-1 md:grid-cols-2 xl:grid-cols-3 gap-4">
              {(eventData.channels || []).map((ch) => (
                <div key={ch.channel} className="bg-surface shadow-sm p-4 flex flex-col gap-2">
                  <div className="text-[11px] font-mono font-bold text-brand break-all">{ch.channel}</div>
                  <div className="text-[12px] text-ink">
                    <span className="font-bold">Publisher:</span> {ch.publisher}
                  </div>
                  <div className="text-[12px] text-ink-muted">
                    <span className="font-bold text-ink">Subscribers:</span>
                    <ul className="list-disc pl-4 mt-1 space-y-0.5">
                      {(ch.subscribers || []).map((s) => (
                        <li key={s}>{s}</li>
                      ))}
                    </ul>
                  </div>
                </div>
              ))}
            </div>

            <div className="bg-surface shadow-sm overflow-x-auto">
              <div className="px-4 py-3 border-b border-canvas flex items-center justify-between">
                <span className="text-[13px] font-extrabold text-ink">Recent Cross-Service Events ({eventData.items.length})</span>
                <span className="text-[11px] font-mono text-ink-muted">{eventData.redis_url}</span>
              </div>
              {eventData.items.length === 0 ? (
                <div className="p-6 text-[13px] text-ink-muted">
                  No events published yet. Try hiring a candidate in TalentFlow, approving leave in RosterFlow, or submitting an UNFIT Fit-To-Work check in SafeFit.
                </div>
              ) : (
                <table className="w-full text-left border-collapse text-[12px]">
                  <thead className="bg-canvas text-ink-muted uppercase text-[11px]">
                    <tr>
                      <th className="p-3">Time (UTC)</th>
                      <th className="p-3">Event Type</th>
                      <th className="p-3">Source Service</th>
                      <th className="p-3">Payload Details</th>
                    </tr>
                  </thead>
                  <tbody className="divide-y divide-canvas">
                    {eventData.items.map((ev) => (
                      <tr key={ev.event_id}>
                        <td className="p-3 font-mono whitespace-nowrap text-ink-muted">
                          {(ev.timestamp || '').replace('T', ' ').slice(0, 19)}
                        </td>
                        <td className="p-3 font-mono font-bold text-brand whitespace-nowrap">{ev.event_type}</td>
                        <td className="p-3 font-bold text-ink whitespace-nowrap">{ev.source}</td>
                        <td className="p-3 font-mono text-[11px] text-ink-secondary break-all">
                          {JSON.stringify(ev.payload)}
                        </td>
                      </tr>
                    ))}
                  </tbody>
                </table>
              )}
            </div>
          </section>
        )}
      </main>
    </div>
  );
}
