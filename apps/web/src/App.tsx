import React, { useEffect, useMemo, useState } from 'react';
import {
  Activity,
  Bookmark,
  Calendar,
  CheckCircle2,
  Clapperboard,
  Compass,
  FolderKanban,
  Globe,
  IndianRupee,
  LayoutDashboard,
  LogOut,
  Plus,
  Search,
  ShieldCheck,
  Sparkles,
  UserCheck,
  Wallet,
  X,
  Youtube,
} from 'lucide-react';
import {
  analyzeYouTubeChannel,
  approvePersona,
  createBrand,
  createContact,
  createDeal,
  createInvoice,
  fetchConnections,
  fetchPersona,
  fetchRevenue,
  fetchToday,
  formatINR,
  getSession,
  issueInvoice,
  listBrands,
  listContacts,
  login,
  logout,
  previewReminder,
  recordPayment,
  runPipeline,
  saveReminderDraft,
  sendReminder,
  setItemStatus,
  signup,
  type ContactRow,
  type InvoiceRow,
  type PersonaRecord,
  type ProviderCap,
  type ReminderPreview,
  type RevenueReport,
  type SessionInfo,
  type TodaySnapshot,
  type TopicItem,
} from './api';

type ViewId = 'overview' | 'sources' | 'production' | 'persona' | 'revenue';

export default function App() {
  const [view, setView] = useState<ViewId>('overview');
  const [booting, setBooting] = useState(true);
  const [authMode, setAuthMode] = useState<'signup' | 'login'>('signup');
  const [authEmail, setAuthEmail] = useState('');
  const [authPassword, setAuthPassword] = useState('');
  const [authName, setAuthName] = useState('');
  const [authWorkspace, setAuthWorkspace] = useState('');
  const [authError, setAuthError] = useState<string | null>(null);

  const [session, setSession] = useState<SessionInfo | null>(null);
  const [persona, setPersona] = useState<PersonaRecord | null>(null);
  const [snapshot, setSnapshot] = useState<TodaySnapshot>({ qualifying_count: 0, target_count: 10, items: [], rejected_audit: [], coverage: {} });
  const [providers, setProviders] = useState<ProviderCap[]>([]);
  const [revenue, setRevenue] = useState<RevenueReport>({
    currency: 'INR',
    summary: { contracted_value_minor: 0, invoiced_taxable_minor: 0, tax_collected_minor: 0, cash_received_minor: 0, accepted_tds_minor: 0, open_receivables_minor: 0, overdue_minor: 0 },
    deals: [],
    invoices: [],
  });
  const [brands, setBrands] = useState<Array<{ id: string; name: string }>>([]);
  const [contacts, setContacts] = useState<ContactRow[]>([]);
  const [cBrandId, setCBrandId] = useState('');
  const [cName, setCName] = useState('');
  const [cRole, setCRole] = useState('Marketing Manager');
  const [cEmail, setCEmail] = useState('');
  const [cPhone, setCPhone] = useState('');

  // Partial Payment / TDS modal
  const [payInv, setPayInv] = useState<InvoiceRow | null>(null);
  const [payType, setPayType] = useState<'receipt' | 'withholding_credit' | 'credit_note'>('receipt');
  const [payAmountRupees, setPayAmountRupees] = useState('');
  const [payVerified, setPayVerified] = useState(true);
  const [payRef, setPayRef] = useState('');

  // Reminder Preview & Approve modal
  const [remInv, setRemInv] = useState<InvoiceRow | null>(null);
  const [remRecipient, setRemRecipient] = useState('');
  const [remSlot, setRemSlot] = useState('due+7');
  const [remPreview, setRemPreview] = useState<ReminderPreview | null>(null);

  const [searchText, setSearchText] = useState('');
  const [fetchLimit, setFetchLimit] = useState(50);
  const [runningPipeline, setRunningPipeline] = useState(false);
  const [notice, setNotice] = useState<string | null>(null);
  const [selectedTopic, setSelectedTopic] = useState<TopicItem | null>(null);

  // Forced Persona Onboarding Wizard state
  const [obStep, setObStep] = useState<1 | 2 | 3>(1);
  const [obPositioning, setObPositioning] = useState('');
  const [obPillars, setObPillars] = useState('');
  const [obAudience, setObAudience] = useState('');
  const [obRegion, setObRegion] = useState('IN');
  const [obLang, setObLang] = useState('en-IN');
  const [obScript, setObScript] = useState('Latin');
  const [obExclusions, setObExclusions] = useState('');
  const [obSeed, setObSeed] = useState('');
  const [obBusy, setObBusy] = useState(false);
  const [obYtHandle, setObYtHandle] = useState('');
  const [obAnalyzing, setObAnalyzing] = useState(false);
  const [obObservedNote, setObObservedNote] = useState<string | null>(null);

  // Quick Revenue form state
  const [newBrandName, setNewBrandName] = useState('');
  const [newDealTitle, setNewDealTitle] = useState('');
  const [newDealFee, setNewDealFee] = useState('100000');
  const [newDealBrandId, setNewDealBrandId] = useState('');
  const [newInvNum, setNewInvNum] = useState('BR/26-27/001');
  const [newInvTax, setNewInvTax] = useState('18');
  const [newInvAnchor, setNewInvAnchor] = useState(new Date().toISOString().slice(0, 10));

  const ws = session?.workspaces[0];
  const prof = ws?.profiles[0];

  const loadAll = async (sess: SessionInfo) => {
    const w = sess.workspaces[0];
    const p = w?.profiles[0];
    if (!w || !p) return;
    setSession(sess);
    const [pv, today, conns, rev, brs, cts] = await Promise.all([
      fetchPersona(w.id, p.id),
      fetchToday(w.id, p.id),
      fetchConnections(w.id, p.id),
      fetchRevenue(w.id, w.default_currency),
      listBrands(w.id),
      listContacts(w.id),
    ]);
    setPersona(pv);
    setSnapshot(today);
    setProviders(conns.providers);
    setRevenue(rev);
    setBrands(brs);
    setContacts(cts);
    if (brs[0] && !newDealBrandId) setNewDealBrandId(brs[0].id);
    if (brs[0] && !cBrandId) setCBrandId(brs[0].id);
    if (pv?.config?.search_seed) setObSeed(pv.config.search_seed);
  };

  useEffect(() => {
    (async () => {
      try {
        const s = await getSession();
        await loadAll(s);
      } catch {
        setSession(null);
      } finally {
        setBooting(false);
      }
    })();
  }, []);

  const flash = (msg: string) => {
    setNotice(msg);
    setTimeout(() => setNotice(null), 5500);
  };

  const handleAuth = async (e: React.FormEvent) => {
    e.preventDefault();
    setAuthError(null);
    try {
      const s = authMode === 'signup'
        ? await signup({ email: authEmail, full_name: authName, password: authPassword, workspace_name: authWorkspace || `${authName}'s Studio` })
        : await login({ email: authEmail, password: authPassword });
      await loadAll(s);
    } catch (err) {
      setAuthError(err instanceof Error ? err.message : 'Authentication failed');
    }
  };

  const handleLogout = async () => {
    try { await logout(); } catch { /* ignore */ }
    setSession(null);
    setPersona(null);
  };

  const handleRunDiscovery = async (overrideSeed?: string) => {
    if (!ws || !prof) return;
    const seed = (overrideSeed || obSeed || persona?.config?.search_seed || persona?.config?.pillars?.[0] || '').trim();
    if (!seed) { flash('Enter a search topic or update your persona pillars first.'); return; }
    setRunningPipeline(true);
    flash(`Collecting up to ${fetchLimit} fresh (<144h) YouTube videos for "${seed}" → Jev → Blinded Gemini Validator → Brief Writer...`);
    try {
      const res = await runPipeline(ws.id, prof.id, { search_seed: seed, fetch_limit: fetchLimit, max_to_validate: 15 });
      setSnapshot(res);
      flash(`Done: ${res.coverage.collected_count ?? 0} YouTube fetched → ${res.qualifying_count} qualified (>5.0/10), ${res.rejected_audit.length} rejected.`);
    } catch (err) {
      flash(err instanceof Error ? err.message : 'Pipeline failed');
    } finally {
      setRunningPipeline(false);
    }
  };

  const handleFinishOnboarding = async (e: React.FormEvent) => {
    e.preventDefault();
    if (!ws || !prof) return;
    setObBusy(true);
    try {
      const pillarsList = obPillars.split(',').map((s) => s.trim()).filter(Boolean);
      const exclList = obExclusions.split(',').map((s) => s.trim()).filter(Boolean);
      await approvePersona(ws.id, prof.id, {
        desired_positioning: obPositioning,
        category: obPillars,
        pillars: pillarsList,
        audience: obAudience,
        region: obRegion,
        spoken_language: obLang,
        written_style: obLang,
        script: obScript,
        exclusions: exclList,
        search_seed: obSeed || pillarsList[0] || obPositioning,
      });
      const pv = await fetchPersona(ws.id, prof.id);
      setPersona(pv);
      await handleRunDiscovery(obSeed || pillarsList[0] || obPositioning);
    } catch (err) {
      flash(err instanceof Error ? err.message : 'Failed to save persona');
    } finally {
      setObBusy(false);
    }
  };

  const handleStatusChange = async (itemId: string, status: string) => {
    if (!ws) return;
    await setItemStatus(ws.id, itemId, status);
    setSnapshot((prev) => ({
      ...prev,
      items: prev.items.map((it) => (it.id === itemId ? { ...it, status: status as TopicItem['status'] } : it)),
    }));
    if (selectedTopic?.id === itemId) setSelectedTopic({ ...selectedTopic, status: status as TopicItem['status'] });
  };

  const refreshRevenue = async () => {
    if (!ws) return;
    const [rev, brs, cts] = await Promise.all([fetchRevenue(ws.id, ws.default_currency), listBrands(ws.id), listContacts(ws.id)]);
    setRevenue(rev);
    setBrands(brs);
    setContacts(cts);
  };

  // Real computed metrics (ZERO hardcoded fake numbers!)
  const collectedCount = snapshot.coverage.collected_count ?? 0;
  const qualifiedCount = snapshot.items.length;
  const rejectedCount = snapshot.rejected_audit.length;
  const savedCount = snapshot.items.filter((i) => i.status === 'saved').length;
  const prodCount = snapshot.items.filter((i) => i.status === 'production').length;
  const qualRate = collectedCount > 0 ? Math.round((qualifiedCount / Math.max(1, snapshot.coverage.shortlisted_for_validator ?? qualifiedCount)) * 100) : 0;

  const filteredItems = useMemo(() => {
    const q = searchText.trim().toLowerCase();
    if (!q) return snapshot.items;
    return snapshot.items.filter((t) => t.title.toLowerCase().includes(q) || t.pillar.toLowerCase().includes(q));
  }, [snapshot.items, searchText]);

  // SVG sparkline from real snapshot history
  const chartPoints = useMemo(() => {
    const hist = snapshot.history && snapshot.history.length > 0 ? snapshot.history : [{ date: 'Now', qualifying_count: qualifiedCount, collected: collectedCount }];
    const pts = hist.length === 1 ? [hist[0], hist[0]] : hist;
    const maxY = Math.max(10, ...pts.map((p) => p.qualifying_count));
    return pts.map((p, idx) => {
      const x = 18 + (idx / (pts.length - 1)) * 304;
      const y = 112 - (p.qualifying_count / maxY) * 86;
      return `${x.toFixed(1)},${y.toFixed(1)}`;
    }).join(' ');
  }, [snapshot.history, qualifiedCount, collectedCount]);

  if (booting) {
    return <div className="backdrop"><div style={{ color: '#98b39e' }}>Loading Brahma...</div></div>;
  }

  // --- Auth Screen (No silent demo login!) ---
  if (!session) {
    return (
      <div className="backdrop">
        <div className="panel" style={{ width: 'min(430px, 94vw)', padding: 32 }}>
          <div className="brand-row" style={{ padding: 0, marginBottom: 16 }}>
            <div className="brand-badge"><Sparkles size={18} /></div>
            <div className="brand-word">Brahma<span>.</span></div>
          </div>
          <h2 style={{ fontSize: 22 }}>{authMode === 'signup' ? 'Create your workspace' : 'Welcome back'}</h2>
          <p style={{ fontSize: 13, color: '#98b39e', marginTop: 4 }}>
            Real-time YouTube &lt;144h discovery · Jev · Blinded Gemini Validator. Zero fake demo data.
          </p>
          <div style={{ display: 'flex', gap: 8, marginTop: 16 }}>
            <button type="button" className={`nav-btn ${authMode === 'signup' ? 'active' : ''}`} style={{ justifyContent: 'center' }} onClick={() => setAuthMode('signup')}>Sign Up</button>
            <button type="button" className={`nav-btn ${authMode === 'login' ? 'active' : ''}`} style={{ justifyContent: 'center' }} onClick={() => setAuthMode('login')}>Log In</button>
          </div>
          <form onSubmit={handleAuth} style={{ display: 'flex', flexDirection: 'column', gap: 11, marginTop: 16 }}>
            {authMode === 'signup' && (
              <>
                <input className="input" required placeholder="Full name" value={authName} onChange={(e) => setAuthName(e.target.value)} />
                <input className="input" placeholder="Workspace / Studio name" value={authWorkspace} onChange={(e) => setAuthWorkspace(e.target.value)} />
              </>
            )}
            <input className="input" required type="email" placeholder="Email address" value={authEmail} onChange={(e) => setAuthEmail(e.target.value)} />
            <input className="input" required minLength={8} type="password" placeholder="Password (min 8 chars)" value={authPassword} onChange={(e) => setAuthPassword(e.target.value)} />
            {authError && <div style={{ color: '#f87171', fontSize: 12 }}>{authError}</div>}
            <button type="submit" className="btn-emerald" style={{ justifyContent: 'center', marginTop: 6 }}>
              {authMode === 'signup' ? 'Create Workspace →' : 'Sign In →'}
            </button>
          </form>
        </div>
      </div>
    );
  }

  // --- Forced Guided Persona Onboarding for New Users ---
  if (!persona) {
    return (
      <div className="backdrop">
        <div className="panel" style={{ width: 'min(560px, 94vw)', padding: 32 }}>
          <div style={{ display: 'flex', justifyContent: 'space-between', alignItems: 'center' }}>
            <span className="chip">Step {obStep} of 3 · Persona Onboarding</span>
            <button className="btn-ghost" onClick={handleLogout} style={{ padding: '5px 10px', fontSize: 11 }}><LogOut size={12} /> Sign out</button>
          </div>
          <h2 style={{ fontSize: 24, marginTop: 14 }}>Set up your creator persona</h2>
          <p style={{ fontSize: 13, color: '#98b39e', marginTop: 4 }}>
            Brahma uses your exact pillars, audience &amp; language to build a 70/20/10 YouTube query plan and validate real &lt;144h topics.
          </p>
          <form onSubmit={handleFinishOnboarding} style={{ display: 'flex', flexDirection: 'column', gap: 14, marginTop: 18 }}>
            {obStep === 1 && (
              <>
                <div className="box" style={{ marginTop: 0, background: 'rgba(50, 215, 75, 0.06)', borderColor: '#296b3a' }}>
                  <div style={{ fontSize: 12.5, fontWeight: 700, color: '#4ef065' }}>
                    Already have a YouTube channel? Auto-fill your persona
                  </div>
                  <p style={{ fontSize: 11.5, color: '#98b39e', marginTop: 4 }}>
                    We observe your latest public videos to pre-fill your niche, pillars &amp; audience (editable before saving).
                  </p>
                  <div style={{ display: 'flex', gap: 8, marginTop: 10 }}>
                    <input
                      className="input"
                      placeholder="@yourhandle or youtube.com/@yourhandle"
                      value={obYtHandle}
                      onChange={(e) => setObYtHandle(e.target.value)}
                    />
                    <button
                      type="button"
                      className="btn-emerald"
                      disabled={obAnalyzing || !obYtHandle.trim()}
                      onClick={async () => {
                        if (!ws || !prof || !obYtHandle.trim()) return;
                        setObAnalyzing(true);
                        setObObservedNote(null);
                        try {
                          const res = await analyzeYouTubeChannel(ws.id, prof.id, obYtHandle.trim());
                          setObPositioning(res.inferred.observed_positioning);
                          setObPillars(res.inferred.pillars.join(', '));
                          setObAudience(res.inferred.audience_guess);
                          setObLang(res.inferred.language_guess || 'en-IN');
                          setObSeed(res.inferred.search_seed || res.inferred.pillars[0] || '');
                          setObObservedNote(
                            `Observed ${res.channel.title} (${res.analyzed_video_count} public videos · ${res.channel.subscriber_count?.toLocaleString() ?? 'N/A'} subs). Inferred from public metadata — edit anything before approving!`,
                          );
                        } catch (err) {
                          setObObservedNote(err instanceof Error ? err.message : 'Channel lookup failed');
                        } finally {
                          setObAnalyzing(false);
                        }
                      }}
                    >
                      {obAnalyzing ? 'Analyzing...' : 'Analyze'}
                    </button>
                  </div>
                  {obObservedNote && <div style={{ fontSize: 11.5, color: '#eef7f0', marginTop: 8 }}>{obObservedNote}</div>}
                </div>

                <label style={{ fontSize: 12.5, color: '#98b39e' }}>
                  Niche / desired positioning *
                  <input className="input" required style={{ marginTop: 6 }} placeholder="e.g. Explain AI & hardware through accessible stories" value={obPositioning} onChange={(e) => setObPositioning(e.target.value)} />
                </label>
                <label style={{ fontSize: 12.5, color: '#98b39e' }}>
                  Content pillars (comma-separated) *
                  <input className="input" required style={{ marginTop: 6 }} placeholder="e.g. AI chips, AI tools, Robotics" value={obPillars} onChange={(e) => setObPillars(e.target.value)} />
                </label>
                <button type="button" className="btn-emerald" style={{ justifyContent: 'center' }} onClick={() => obPositioning && obPillars && setObStep(2)}>
                  Next: Audience &amp; Language →
                </button>
              </>
            )}
            {obStep === 2 && (
              <>
                <label style={{ fontSize: 12.5, color: '#98b39e' }}>
                  Target audience *
                  <input className="input" required style={{ marginTop: 6 }} placeholder="e.g. Curious beginners & developers aged 18–35" value={obAudience} onChange={(e) => setObAudience(e.target.value)} />
                </label>
                <div style={{ display: 'grid', gridTemplateColumns: '1fr 1fr 1fr', gap: 10 }}>
                  <label style={{ fontSize: 12, color: '#98b39e' }}>Region<input className="input" style={{ marginTop: 6 }} value={obRegion} onChange={(e) => setObRegion(e.target.value)} /></label>
                  <label style={{ fontSize: 12, color: '#98b39e' }}>Language<input className="input" style={{ marginTop: 6 }} value={obLang} onChange={(e) => setObLang(e.target.value)} /></label>
                  <label style={{ fontSize: 12, color: '#98b39e' }}>Script<input className="input" style={{ marginTop: 6 }} value={obScript} onChange={(e) => setObScript(e.target.value)} /></label>
                </div>
                <div style={{ display: 'flex', gap: 10 }}>
                  <button type="button" className="btn-ghost" onClick={() => setObStep(1)}>← Back</button>
                  <button type="button" className="btn-emerald" style={{ flex: 1, justifyContent: 'center' }} onClick={() => obAudience && setObStep(3)}>Next: First YouTube Scan →</button>
                </div>
              </>
            )}
            {obStep === 3 && (
              <>
                <label style={{ fontSize: 12.5, color: '#98b39e' }}>
                  Main search topic seed *
                  <input className="input" required style={{ marginTop: 6 }} placeholder="e.g. AI hardware" value={obSeed} onChange={(e) => setObSeed(e.target.value)} />
                </label>
                <label style={{ fontSize: 12.5, color: '#98b39e' }}>
                  Topics to exclude (comma-separated, optional)
                  <input className="input" style={{ marginTop: 6 }} placeholder="e.g. crypto scams, politics" value={obExclusions} onChange={(e) => setObExclusions(e.target.value)} />
                </label>
                <label style={{ fontSize: 12.5, color: '#98b39e' }}>
                  YouTube fetch target per run ({fetchLimit} fresh videos, max 100)
                  <input type="range" min={10} max={100} step={10} value={fetchLimit} onChange={(e) => setFetchLimit(Number(e.target.value))} style={{ width: '100%', marginTop: 6 }} />
                </label>
                <div style={{ display: 'flex', gap: 10 }}>
                  <button type="button" className="btn-ghost" onClick={() => setObStep(2)}>← Back</button>
                  <button type="submit" disabled={obBusy} className="btn-emerald" style={{ flex: 1, justifyContent: 'center' }}>
                    {obBusy ? 'Saving & Running Live Scan...' : 'Approve Persona & Scan YouTube →'}
                  </button>
                </div>
              </>
            )}
          </form>
        </div>
      </div>
    );
  }

  return (
    <div className="orbit-shell">
      {/* Dark Emerald Sidebar */}
      <aside className="sidebar">
        <div className="brand-row">
          <div className="brand-badge"><Globe size={18} /></div>
          <div className="brand-word">Brahma<span>.</span></div>
        </div>

        <div className="ws-card">
          <div className="ws-icon"><Sparkles size={16} /></div>
          <div>
            <div className="ws-name">{ws?.name}</div>
            <div className="ws-sub">{qualifiedCount} qualified topics</div>
          </div>
        </div>

        <div>
          <div className="nav-label">Workspace</div>
          <div className="nav-stack">
            <button className={`nav-btn ${view === 'overview' ? 'active' : ''}`} onClick={() => setView('overview')}><LayoutDashboard size={16} /> Overview</button>
            <button className={`nav-btn ${view === 'production' ? 'active' : ''}`} onClick={() => setView('production')}><Clapperboard size={16} /> Production</button>
            <button className={`nav-btn ${view === 'sources' ? 'active' : ''}`} onClick={() => setView('sources')}><Compass size={16} /> Sources</button>
            <button className={`nav-btn ${view === 'persona' ? 'active' : ''}`} onClick={() => setView('persona')}><UserCheck size={16} /> Persona v{persona.version}</button>
            <button className={`nav-btn ${view === 'revenue' ? 'active' : ''}`} onClick={() => setView('revenue')}><IndianRupee size={16} /> Brand Revenue</button>
          </div>
        </div>

        <div>
          <div className="nav-label">Quick Filters</div>
          <div className="filter-row"><span className="dot" style={{ background: '#32d74b' }} /> Qualified <span className="count-pill">{qualifiedCount}</span></div>
          <div className="filter-row"><span className="dot" style={{ background: '#2dd4bf' }} /> Saved <span className="count-pill">{savedCount}</span></div>
          <div className="filter-row"><span className="dot" style={{ background: '#f59e0b' }} /> In Production <span className="count-pill">{prodCount}</span></div>
          <div className="filter-row"><span className="dot" style={{ background: '#f87171' }} /> Rejected <span className="count-pill">{rejectedCount}</span></div>
        </div>

        <div style={{ marginTop: 'auto' }}>
          <button className="nav-btn" onClick={handleLogout}><LogOut size={15} /> Sign Out</button>
        </div>
      </aside>

      {/* Main Content */}
      <div className="main-pane">
        <header className="topbar">
          <div className="search-box">
            <Search size={14} color="#5f7a66" />
            <input placeholder="Search topics..." value={searchText} onChange={(e) => setSearchText(e.target.value)} />
          </div>
          <button className="btn-emerald" disabled={runningPipeline} onClick={() => handleRunDiscovery()}>
            <Plus size={15} />
            {runningPipeline ? 'Running Scan...' : `Run YouTube Scan (${fetchLimit})`}
          </button>
          <div className="avatar-ring" title={session.user.full_name}>{session.user.full_name.slice(0, 2).toUpperCase()}</div>
        </header>

        <main className="content">
          <div className="page-head">
            <div>
              <div className="eyebrow">Workspace · Real-Time YouTube + Jev + Gemini</div>
              <h1 className="page-title">
                {view === 'overview' && 'Performance overview'}
                {view === 'production' && 'Production queue'}
                {view === 'sources' && 'Source coverage & policy'}
                {view === 'persona' && `Persona · v${persona.version}`}
                {view === 'revenue' && 'Brand Revenue & Ledger'}
              </h1>
            </div>
            <div className="date-chip">
              <Calendar size={12} style={{ verticalAlign: 'middle', marginRight: 5 }} />
              Rolling 144h window
              <strong>{new Date().toLocaleDateString('en-IN', { weekday: 'long', month: 'short', day: 'numeric', year: 'numeric' })}</strong>
            </div>
          </div>

          {notice && <div className="notice">{notice}</div>}

          {view === 'overview' && (
            <>
              {/* Hero Pulse Card (Orbit reference centerpiece) */}
              <section className="hero-pulse">
                <div>
                  <div className="pulse-badge"><span className="dot" style={{ background: '#32d74b' }} /> WORKSPACE PULSE</div>
                  <div className="hero-welcome">Welcome back, {session.user.full_name}!</div>
                  <p className="hero-copy">
                    See live YouTube &lt;144h discoveries ranked by <strong>Jev</strong>, challenged by a blinded <strong>Gemini</strong> validator, and turned into original briefs.
                  </p>
                  <div className="hero-mini-kpis">
                    <div className="mini-kpi">
                      <div className="mini-kpi-val" style={{ color: '#4ef065' }}>{qualRate}%</div>
                      <div className="mini-kpi-lbl">Validator pass rate</div>
                    </div>
                    <div className="mini-kpi">
                      <div className="mini-kpi-val">{collectedCount}</div>
                      <div className="mini-kpi-lbl">YouTube videos scanned</div>
                    </div>
                  </div>
                </div>

                <div className="chart-panel">
                  <div className="chart-head">
                    <div>
                      <div style={{ fontSize: 13.5, fontWeight: 700 }}>Snapshot activity</div>
                      <div style={{ fontSize: 11, color: '#32d74b' }}>● Qualified topics (&gt;5.0/10)</div>
                    </div>
                    <span className="chip neutral">Real DB history</span>
                  </div>
                  <svg viewBox="0 0 340 130" width="100%" height="130">
                    <defs>
                      <linearGradient id="emeraldFill" x1="0" y1="0" x2="0" y2="1">
                        <stop offset="0%" stopColor="rgba(50,215,75,0.32)" />
                        <stop offset="100%" stopColor="rgba(50,215,75,0.0)" />
                      </linearGradient>
                    </defs>
                    <line x1="18" y1="30" x2="322" y2="30" stroke="#183020" strokeDasharray="3 4" />
                    <line x1="18" y1="70" x2="322" y2="70" stroke="#183020" strokeDasharray="3 4" />
                    <line x1="18" y1="112" x2="322" y2="112" stroke="#183020" />
                    <polyline fill="none" stroke="#32d74b" strokeWidth="2.8" strokeLinecap="round" strokeLinejoin="round" points={chartPoints} />
                  </svg>
                </div>
              </section>

              {/* 4-Column Computed Metric Strip */}
              <section className="metric-strip">
                <div className="metric-card">
                  <div className="metric-icon"><Youtube size={18} /></div>
                  <div>
                    <div className="metric-lbl">YouTube Fetched</div>
                    <div className="metric-val">{collectedCount}</div>
                    <div className="metric-sub">Fresh &lt;144h unique videos</div>
                  </div>
                </div>
                <div className="metric-card">
                  <div className="metric-icon"><CheckCircle2 size={18} /></div>
                  <div>
                    <div className="metric-lbl">Qualified (&gt;5.0)</div>
                    <div className="metric-val">{qualifiedCount} / 10</div>
                    <div className="metric-sub">Never padded with weak items</div>
                  </div>
                </div>
                <div className="metric-card">
                  <div className="metric-icon"><ShieldCheck size={18} /></div>
                  <div>
                    <div className="metric-lbl">Rejected</div>
                    <div className="metric-val">{rejectedCount}</div>
                    <div className="metric-sub">Blocked by blinded validator</div>
                  </div>
                </div>
                <div className="metric-card">
                  <div className="metric-icon"><Wallet size={18} /></div>
                  <div>
                    <div className="metric-lbl">Cash Received</div>
                    <div className="metric-val">{formatINR(revenue.summary.cash_received_minor)}</div>
                    <div className="metric-sub">Open: {formatINR(revenue.summary.open_receivables_minor)}</div>
                  </div>
                </div>
              </section>

              {/* Qualified Topic Cards */}
              <div className="section-h">
                <span>Topic insights ({filteredItems.length} qualified)</span>
                <div style={{ display: 'flex', gap: 8, alignItems: 'center' }}>
                  <select className="input" style={{ width: 'auto', padding: '6px 10px', fontSize: 12 }} value={fetchLimit} onChange={(e) => setFetchLimit(Number(e.target.value))}>
                    <option value={20}>Fetch 20</option>
                    <option value={50}>Fetch 50</option>
                    <option value={100}>Fetch 100</option>
                  </select>
                </div>
              </div>

              {filteredItems.length === 0 ? (
                <div className="panel" style={{ textAlign: 'center', padding: 36 }}>
                  <Activity size={28} color="#32d74b" style={{ marginBottom: 10 }} />
                  <div style={{ fontWeight: 700, fontSize: 16 }}>No snapshot generated yet</div>
                  <p style={{ fontSize: 13, color: '#98b39e', marginTop: 6 }}>
                    Click <strong>Run YouTube Scan ({fetchLimit})</strong> above to fetch fresh &lt;144h videos, score with <strong>Jev</strong>, and validate with <strong>Gemini</strong>.
                  </p>
                </div>
              ) : (
                <div className="topic-grid">
                  {filteredItems.map((t) => (
                    <article key={t.id} className="topic-card" onClick={() => setSelectedTopic(t)}>
                      <div className="topic-thumb" style={t.evidence[0]?.thumbnail_url ? { backgroundImage: `linear-gradient(to bottom, rgba(5,10,7,0.35), rgba(5,10,7,0.85)), url(${t.evidence[0].thumbnail_url})` } : undefined}>
                        <span className="chip neutral">{t.pillar}</span>
                        <span className="chip">{t.score.toFixed(2)} / 10</span>
                      </div>
                      <div className="topic-body">
                        <div className="topic-title">{t.title}</div>
                        <div className="topic-meta">{t.age_hours}h ago · Jev {t.jev_score?.toFixed(2) ?? '—'} → Val {t.score.toFixed(2)}</div>
                        <div className="topic-hook">&ldquo;{t.hook}&rdquo;</div>
                      </div>
                    </article>
                  ))}
                </div>
              )}

              {/* Rejected Audit */}
              {snapshot.rejected_audit.length > 0 && (
                <div className="panel" style={{ marginTop: 22 }}>
                  <div className="section-h" style={{ marginBottom: 6 }}>
                    <span>Rejected by Blinded Validator ({snapshot.rejected_audit.length})</span>
                  </div>
                  <table className="data-table">
                    <thead>
                      <tr><th>Video</th><th>Jev</th><th>Validator</th><th>Rel</th><th>Reason</th></tr>
                    </thead>
                    <tbody>
                      {snapshot.rejected_audit.map((r, idx) => (
                        <tr key={`${r.url}-${idx}`}>
                          <td><a href={r.url} target="_blank" rel="noreferrer">{r.title}</a><div className="topic-meta">{r.channel}</div></td>
                          <td>{r.jev_score.toFixed(2)}</td>
                          <td style={{ color: '#f87171', fontWeight: 700 }}>{r.validator_score.toFixed(2)}</td>
                          <td>{r.reliability.toFixed(1)}</td>
                          <td style={{ fontSize: 12, color: '#98b39e' }}>{r.reasons.join(', ')}</td>
                        </tr>
                      ))}
                    </tbody>
                  </table>
                </div>
              )}
            </>
          )}

          {view === 'sources' && (
            <div className="panel">
              <div className="section-h"><span>Provider Capability Matrix</span></div>
              <table className="data-table">
                <thead><tr><th>Provider</th><th>State</th><th>Role</th><th>AI Model Use</th><th>Notes</th></tr></thead>
                <tbody>
                  {providers.map((p) => (
                    <tr key={p.provider}>
                      <td style={{ fontWeight: 600 }}>{p.display_name}</td>
                      <td><span className={`chip ${p.state === 'active' ? '' : p.state === 'disabled' ? 'danger' : 'neutral'}`}>{p.state}</span></td>
                      <td>{p.role}</td>
                      <td>{p.can_send_to_model ? 'Enabled' : 'Blocked'}</td>
                      <td style={{ color: '#98b39e', fontSize: 12 }}>{p.notes}</td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
          )}

          {view === 'production' && (
            <div className="panel">
              <div className="section-h"><span>Saved &amp; Production Items</span></div>
              {snapshot.items.filter((i) => i.status === 'saved' || i.status === 'production').length === 0 ? (
                <p style={{ color: '#98b39e', fontSize: 13 }}>Open any qualified topic and click Save or Move to Production.</p>
              ) : (
                <div className="topic-grid">
                  {snapshot.items.filter((i) => i.status === 'saved' || i.status === 'production').map((t) => (
                    <div key={t.id} className="box" style={{ marginTop: 0, cursor: 'pointer' }} onClick={() => setSelectedTopic(t)}>
                      <span className="chip">{t.status}</span>
                      <div style={{ fontWeight: 700, marginTop: 8 }}>{t.title}</div>
                      <div className="topic-meta" style={{ marginTop: 4 }}>Score {t.score.toFixed(2)} / 10</div>
                    </div>
                  ))}
                </div>
              )}
            </div>
          )}

          {view === 'persona' && (
            <div className="panel">
              <div className="section-h"><span>Approved Persona · v{persona.version}</span></div>
              <div className="box"><strong>Positioning:</strong> {persona.config.desired_positioning}</div>
              <div className="box"><strong>Pillars:</strong> {(persona.config.pillars || []).join(', ') || persona.config.category}</div>
              <div className="box"><strong>Audience:</strong> {persona.config.audience?.description} ({persona.config.audience?.region})</div>
              <div className="box"><strong>Output:</strong> {persona.config.output?.spoken_language} / {persona.config.output?.script} script</div>
              <div className="box"><strong>Exclusions:</strong> {(persona.config.exclusions || []).join(', ') || 'None'}</div>
              <button className="btn-ghost" style={{ marginTop: 16 }} onClick={() => setPersona(null)}>Edit &amp; Create New Version</button>
            </div>
          )}

          {view === 'revenue' && (
            <div style={{ display: 'flex', flexDirection: 'column', gap: 18 }}>
              <div className="metric-strip" style={{ marginBottom: 0 }}>
                <div className="metric-card"><div className="metric-icon"><FolderKanban size={18} /></div><div><div className="metric-lbl">Contracted</div><div className="metric-val">{formatINR(revenue.summary.contracted_value_minor)}</div></div></div>
                <div className="metric-card"><div className="metric-icon"><IndianRupee size={18} /></div><div><div className="metric-lbl">Taxable Invoiced</div><div className="metric-val">{formatINR(revenue.summary.invoiced_taxable_minor)}</div></div></div>
                <div className="metric-card"><div className="metric-icon"><CheckCircle2 size={18} /></div><div><div className="metric-lbl">Cash Received</div><div className="metric-val">{formatINR(revenue.summary.cash_received_minor)}</div></div></div>
                <div className="metric-card"><div className="metric-icon"><Wallet size={18} /></div><div><div className="metric-lbl">Open Receivable</div><div className="metric-val">{formatINR(revenue.summary.open_receivables_minor)}</div></div></div>
              </div>

              <div className="panel">
                <div className="section-h"><span>Add Brand &amp; Deal</span></div>
                <div style={{ display: 'grid', gridTemplateColumns: '1fr auto', gap: 10, marginBottom: 14 }}>
                  <input className="input" placeholder="Brand name (e.g. Nothing India)" value={newBrandName} onChange={(e) => setNewBrandName(e.target.value)} />
                  <button className="btn-emerald" onClick={async () => { if (!ws || !newBrandName) return; const b = await createBrand(ws.id, newBrandName); setNewBrandName(''); setNewDealBrandId(b.id); await refreshRevenue(); flash(`Added brand: ${b.name}`); }}>Add Brand</button>
                </div>
                <div style={{ display: 'grid', gridTemplateColumns: '1fr 1fr 140px auto', gap: 10 }}>
                  <select className="input" value={newDealBrandId} onChange={(e) => setNewDealBrandId(e.target.value)}>
                    <option value="">Select brand</option>
                    {brands.map((b) => <option key={b.id} value={b.id}>{b.name}</option>)}
                  </select>
                  <input className="input" placeholder="Deal title" value={newDealTitle} onChange={(e) => setNewDealTitle(e.target.value)} />
                  <input className="input" type="number" placeholder="Fee (INR)" value={newDealFee} onChange={(e) => setNewDealFee(e.target.value)} />
                  <button className="btn-ghost" onClick={async () => { if (!ws || !prof || !newDealBrandId || !newDealTitle) return; await createDeal(ws.id, { creator_profile_id: prof.id, brand_id: newDealBrandId, title: newDealTitle, base_fee_minor: Math.round(Number(newDealFee) * 100), terms_days: 30 }); setNewDealTitle(''); await refreshRevenue(); flash('Deal created'); }}>Create Deal</button>
                </div>
              </div>

              {revenue.deals.length > 0 && (
                <div className="panel">
                  <div className="section-h"><span>Deals &amp; Draft Invoices</span></div>
                  <div style={{ display: 'grid', gridTemplateColumns: '160px 100px 150px 1fr', gap: 10, marginBottom: 12 }}>
                    <input className="input" value={newInvNum} onChange={(e) => setNewInvNum(e.target.value)} placeholder="Invoice #" />
                    <input className="input" type="number" value={newInvTax} onChange={(e) => setNewInvTax(e.target.value)} placeholder="GST %" />
                    <input className="input" type="date" value={newInvAnchor} onChange={(e) => setNewInvAnchor(e.target.value)} />
                    <div style={{ display: 'flex', gap: 8, flexWrap: 'wrap' }}>
                      {revenue.deals.map((d) => (
                        <button key={d.id} className="btn-ghost" onClick={async () => { if (!ws) return; await createInvoice(ws.id, d.id, { invoice_number: `${newInvNum}-${Math.floor(Math.random() * 90 + 10)}`, tax_rate_percent: Number(newInvTax), anchor_date: newInvAnchor }); await refreshRevenue(); flash(`Invoice drafted for ${d.title}`); }}>
                          Invoice: {d.title}
                        </button>
                      ))}
                    </div>
                  </div>
                </div>
              )}

              <div className="panel">
                <div className="section-h"><span>Marketing Team &amp; Agency Contacts</span></div>
                <div style={{ display: 'grid', gridTemplateColumns: '1fr 1fr 1fr 1fr auto', gap: 8, marginBottom: 12 }}>
                  <select className="input" value={cBrandId} onChange={(e) => setCBrandId(e.target.value)}>
                    <option value="">Brand (optional)</option>
                    {brands.map((b) => <option key={b.id} value={b.id}>{b.name}</option>)}
                  </select>
                  <input className="input" placeholder="Contact name" value={cName} onChange={(e) => setCName(e.target.value)} />
                  <input className="input" placeholder="Role (e.g. AP / Marketing)" value={cRole} onChange={(e) => setCRole(e.target.value)} />
                  <input className="input" type="email" placeholder="email@brand.com" value={cEmail} onChange={(e) => setCEmail(e.target.value)} />
                  <button
                    className="btn-emerald"
                    onClick={async () => {
                      if (!ws || !cName || !cEmail) return;
                      await createContact(ws.id, { brand_id: cBrandId || undefined, name: cName, role: cRole, email: cEmail, phone: cPhone || undefined, verified: true });
                      setCName('');
                      setCEmail('');
                      setCPhone('');
                      await refreshRevenue();
                      flash('Contact saved');
                    }}
                  >
                    Add
                  </button>
                </div>
                {contacts.length === 0 ? (
                  <p className="topic-meta">No marketing/AP contacts saved yet. Add one above to pre-fill reminder drafts.</p>
                ) : (
                  <table className="data-table">
                    <thead><tr><th>Name</th><th>Role</th><th>Email</th><th>Status</th></tr></thead>
                    <tbody>
                      {contacts.map((ct) => (
                        <tr key={ct.id}>
                          <td style={{ fontWeight: 600 }}>{ct.name}</td>
                          <td>{ct.role}</td>
                          <td>{ct.email}</td>
                          <td><span className="chip">{ct.verified ? 'verified' : 'unverified'}</span></td>
                        </tr>
                      ))}
                    </tbody>
                  </table>
                )}
              </div>

              <div className="panel">
                <div className="section-h"><span>Invoices &amp; Reconciliation</span></div>
                <table className="data-table">
                  <thead><tr><th>#</th><th>Brand</th><th>Gross</th><th>Cash</th><th>TDS</th><th>Open</th><th>Due</th><th>Status</th><th>Actions</th></tr></thead>
                  <tbody>
                    {revenue.invoices.map((inv) => (
                      <tr key={inv.id}>
                        <td style={{ fontWeight: 600 }}>{inv.invoice_number}</td>
                        <td>{inv.brand}</td>
                        <td>{formatINR(inv.gross_minor)}</td>
                        <td>{formatINR(inv.cash_received_minor)}</td>
                        <td>{formatINR(inv.accepted_tds_minor)}</td>
                        <td style={{ fontWeight: 700 }}>{formatINR(inv.open_receivable_minor)}</td>
                        <td>{inv.due_date || 'Awaiting'}</td>
                        <td><span className={`chip ${inv.status === 'settled' ? '' : inv.status === 'overdue' ? 'danger' : 'neutral'}`}>{inv.status}</span></td>
                        <td style={{ display: 'flex', gap: 6, flexWrap: 'wrap' }}>
                          {inv.status === 'draft' && <button className="btn-ghost" style={{ padding: '4px 8px', fontSize: 11 }} onClick={async () => { if (!ws) return; await issueInvoice(ws.id, inv.id); await refreshRevenue(); }}>Issue</button>}
                          {inv.open_receivable_minor > 0 && inv.status !== 'draft' && (
                            <>
                              <button
                                className="btn-emerald"
                                style={{ padding: '4px 8px', fontSize: 11 }}
                                onClick={() => {
                                  setPayInv(inv);
                                  setPayType('receipt');
                                  setPayAmountRupees(String(inv.open_receivable_minor / 100));
                                  setPayVerified(true);
                                  setPayRef('');
                                }}
                              >
                                Record Payment
                              </button>
                              <button
                                className="btn-ghost"
                                style={{ padding: '4px 8px', fontSize: 11 }}
                                onClick={() => {
                                  setRemInv(inv);
                                  setRemRecipient(contacts[0]?.email || '');
                                  setRemSlot('due+7');
                                  setRemPreview(null);
                                }}
                              >
                                Remind
                              </button>
                            </>
                          )}
                        </td>
                      </tr>
                    ))}
                  </tbody>
                </table>
              </div>
            </div>
          )}
        </main>
      </div>

      {/* Partial Payment / TDS / Credit Note Modal */}
      {payInv && (
        <div className="backdrop" onClick={() => setPayInv(null)}>
          <div className="panel" style={{ width: 'min(440px, 94vw)' }} onClick={(e) => e.stopPropagation()}>
            <div style={{ display: 'flex', justifyContent: 'space-between', alignItems: 'center' }}>
              <h3 style={{ fontSize: 18 }}>Record Payment · {payInv.invoice_number}</h3>
              <button className="btn-ghost" onClick={() => setPayInv(null)} style={{ padding: 6 }}><X size={15} /></button>
            </div>
            <p className="topic-meta" style={{ marginTop: 4 }}>Open balance: {formatINR(payInv.open_receivable_minor)}</p>
            <div style={{ display: 'flex', flexDirection: 'column', gap: 12, marginTop: 14 }}>
              <select className="input" value={payType} onChange={(e) => setPayType(e.target.value as 'receipt' | 'withholding_credit' | 'credit_note')}>
                <option value="receipt">Cash Receipt (Bank Transfer)</option>
                <option value="withholding_credit">TDS / Withholding Credit</option>
                <option value="credit_note">Credit Note</option>
              </select>
              <input className="input" type="number" min={1} placeholder="Amount in INR" value={payAmountRupees} onChange={(e) => setPayAmountRupees(e.target.value)} />
              <input className="input" placeholder="Bank reference / UTR (optional)" value={payRef} onChange={(e) => setPayRef(e.target.value)} />
              {payType === 'withholding_credit' && (
                <label style={{ fontSize: 12.5, color: '#98b39e', display: 'flex', gap: 8, alignItems: 'center' }}>
                  <input type="checkbox" checked={payVerified} onChange={(e) => setPayVerified(e.target.checked)} />
                  Verified TDS certificate received (unverified TDS will NOT reduce open balance)
                </label>
              )}
              <button
                className="btn-emerald"
                style={{ justifyContent: 'center' }}
                onClick={async () => {
                  if (!ws || !payAmountRupees) return;
                  await recordPayment(ws.id, payInv.id, {
                    event_type: payType,
                    amount_minor: Math.round(Number(payAmountRupees) * 100),
                    verified: payVerified,
                    bank_ref: payRef || undefined,
                  });
                  setPayInv(null);
                  await refreshRevenue();
                  flash(`Recorded ${payType.replace('_', ' ')} on ${payInv.invoice_number}`);
                }}
              >
                Post Append-Only Event
              </button>
            </div>
          </div>
        </div>
      )}

      {/* Reminder Preview & Approve-Send Modal */}
      {remInv && (
        <div className="backdrop" onClick={() => setRemInv(null)}>
          <div className="panel" style={{ width: 'min(520px, 94vw)' }} onClick={(e) => e.stopPropagation()}>
            <div style={{ display: 'flex', justifyContent: 'space-between', alignItems: 'center' }}>
              <h3 style={{ fontSize: 18 }}>Reminder Draft · {remInv.invoice_number}</h3>
              <button className="btn-ghost" onClick={() => setRemInv(null)} style={{ padding: 6 }}><X size={15} /></button>
            </div>
            <p className="topic-meta" style={{ marginTop: 4 }}>Open balance: {formatINR(remInv.open_receivable_minor)} · Safe draft-only mode unless Resend key is configured.</p>
            <div style={{ display: 'grid', gridTemplateColumns: '1fr 140px auto', gap: 8, marginTop: 14 }}>
              <input className="input" type="email" placeholder="recipient@brand.com" value={remRecipient} onChange={(e) => setRemRecipient(e.target.value)} />
              <select className="input" value={remSlot} onChange={(e) => setRemSlot(e.target.value)}>
                <option value="due-3">Due − 3d</option>
                <option value="due_day">Due Day</option>
                <option value="due+7">Due + 7d</option>
              </select>
              <button
                className="btn-ghost"
                onClick={async () => {
                  if (!ws || !remRecipient) return;
                  const prev = await previewReminder(ws.id, remInv.id, remRecipient, remSlot);
                  setRemPreview(prev);
                }}
              >
                Preview
              </button>
            </div>

            {remPreview && (
              <div className="box">
                <div><strong>To:</strong> {remPreview.recipient}</div>
                <div style={{ marginTop: 4 }}><strong>Subject:</strong> {remPreview.subject}</div>
                <pre style={{ marginTop: 8, whiteSpace: 'pre-wrap', fontFamily: 'inherit', fontSize: 12.5, color: '#98b39e' }}>{remPreview.body}</pre>
                <div className="topic-meta" style={{ marginTop: 8 }}>
                  Email provider: <strong>{remPreview.email_provider}</strong> ({remPreview.will_send_live ? 'will send live' : 'safe draft only — no email sent'})
                </div>
                <div style={{ display: 'flex', gap: 8, marginTop: 12 }}>
                  <button
                    className="btn-ghost"
                    onClick={async () => {
                      if (!ws) return;
                      const saved = await saveReminderDraft(ws.id, remInv.id, remRecipient, remSlot);
                      setRemInv(null);
                      flash(saved.deduplicated ? 'Reminder already drafted (deduplicated).' : 'Reminder draft saved.');
                    }}
                  >
                    Save Draft
                  </button>
                  <button
                    className="btn-emerald"
                    onClick={async () => {
                      if (!ws) return;
                      const saved = await saveReminderDraft(ws.id, remInv.id, remRecipient, remSlot);
                      const res = await sendReminder(ws.id, saved.id);
                      setRemInv(null);
                      flash(`Reminder state: ${res.state} — ${res.note}`);
                    }}
                  >
                    Approve &amp; Send
                  </button>
                </div>
              </div>
            )}
          </div>
        </div>
      )}

      {/* Topic Detail Drawer */}
      {selectedTopic && (
        <div className="drawer-backdrop" onClick={() => setSelectedTopic(null)}>
          <aside className="drawer" onClick={(e) => e.stopPropagation()}>
            <div style={{ display: 'flex', justifyContent: 'space-between', alignItems: 'center' }}>
              <span className="chip">Validator {selectedTopic.score.toFixed(3)} / 10</span>
              <button className="btn-ghost" onClick={() => setSelectedTopic(null)} style={{ padding: 6 }}><X size={16} /></button>
            </div>
            <h2 style={{ fontSize: 21, marginTop: 14, lineHeight: 1.3 }}>{selectedTopic.title}</h2>
            <p className="topic-meta" style={{ marginTop: 6 }}>{selectedTopic.why_now}</p>

            <div style={{ display: 'flex', gap: 8, marginTop: 14 }}>
              <button className="btn-ghost" onClick={() => handleStatusChange(selectedTopic.id, 'saved')}><Bookmark size={14} /> Save</button>
              <button className="btn-emerald" onClick={() => handleStatusChange(selectedTopic.id, 'production')}><Clapperboard size={14} /> Move to Production</button>
            </div>

            <div className="box">
              <strong>Original Hooks (Gemini Brief Writer)</strong>
              {(selectedTopic.brief.hook_options?.length ? selectedTopic.brief.hook_options : [selectedTopic.hook]).map((h, i) => (
                <p key={i} style={{ marginTop: 6, color: '#eef7f0' }}>{i + 1}. &ldquo;{h}&rdquo;</p>
              ))}
            </div>

            <div className="box">
              <strong>Recommended Angle</strong>
              <p style={{ marginTop: 4, color: '#98b39e' }}>{selectedTopic.angle}</p>
            </div>

            {selectedTopic.brief.outline_beats && selectedTopic.brief.outline_beats.length > 0 && (
              <div className="box">
                <strong>45–65s Story Outline</strong>
                <ul style={{ marginTop: 6, paddingLeft: 18, color: '#98b39e' }}>
                  {selectedTopic.brief.outline_beats.map((b, i) => <li key={i}>{b}</li>)}
                </ul>
              </div>
            )}

            {selectedTopic.brief.broll_ideas && selectedTopic.brief.broll_ideas.length > 0 && (
              <div className="box">
                <strong>B-Roll / Visuals &amp; CTA</strong>
                <ul style={{ marginTop: 6, paddingLeft: 18, color: '#98b39e' }}>
                  {selectedTopic.brief.broll_ideas.map((b, i) => <li key={i}>{b}</li>)}
                </ul>
                {selectedTopic.brief.cta && <p style={{ marginTop: 8 }}><strong>CTA:</strong> {selectedTopic.brief.cta}</p>}
              </div>
            )}

            <div className="box">
              <strong>Jev → Blinded Validator Breakdown</strong>
              <div className="topic-meta" style={{ marginTop: 4 }}>
                Jev Shortlist: {selectedTopic.jev_score?.toFixed(2) ?? '—'} → Validator: {selectedTopic.score.toFixed(3)} · Reliability: {selectedTopic.reliability.toFixed(1)} · Conf: {(selectedTopic.confidence * 100).toFixed(0)}%
              </div>
              <div style={{ display: 'grid', gridTemplateColumns: '1fr 1fr', gap: 6, marginTop: 8, fontSize: 12, color: '#98b39e' }}>
                {Object.entries(selectedTopic.validator_dimensions).map(([k, v]) => (
                  <div key={k}>{k.replace(/_/g, ' ')}: <strong style={{ color: '#eef7f0' }}>{Number(v).toFixed(1)}</strong></div>
                ))}
              </div>
            </div>

            {selectedTopic.evidence[0]?.url && (
              <div className="box">
                <strong>YouTube Reference</strong>
                <div style={{ marginTop: 6 }}>
                  <a href={selectedTopic.evidence[0].url} target="_blank" rel="noreferrer">{selectedTopic.evidence[0].url}</a>
                  <div className="topic-meta" style={{ marginTop: 4 }}>
                    Raw views: {selectedTopic.evidence[0].raw_metrics?.view_count?.toLocaleString() ?? 'N/A'} · Likes: {selectedTopic.evidence[0].raw_metrics?.like_count?.toLocaleString() ?? 'N/A'}
                  </div>
                </div>
              </div>
            )}
          </aside>
        </div>
      )}
    </div>
  );
}
