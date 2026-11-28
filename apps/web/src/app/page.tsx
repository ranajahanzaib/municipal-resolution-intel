"use client";
import {
  Activity,
  AudioLines,
  Bell,
  ChevronDown,
  CircleHelp,
  Download,
  ExternalLink,
  FileSearch,
  Filter,
  Layers3,
  Map,
  Menu,
  Search,
  Settings2,
  SlidersHorizontal,
  Sparkles,
  X,
} from "lucide-react";
import { useEffect, useState } from "react";

type Overview = {
  records: number;
  descriptions: number;
  agencies: number;
  templates: number;
  mean_information_score?: number | null;
  message?: string;
};
type Resolution = {
  unique_key?: string;
  created_date?: string;
  agency?: string;
  complaint_type?: string;
  redacted_text?: string;
  information_score?: number;
  boilerplate_score?: number;
  exact_template_count?: number;
};
type AtlasPoint = {
  text_id: string;
  x: number;
  y: number;
  cluster_id: number;
  requests: number;
  complaint_type?: string;
  redacted_text?: string;
};
type AtlasResult = {
  available: boolean;
  points?: AtlasPoint[];
  population?: number;
  shown?: number;
  sampled?: boolean;
  projection_run_id?: string;
  caveat?: string;
  reason?: string;
};
type SpectrumPoint = {
  text_id: string;
  template_text: string;
  requests: number;
  information_score: number;
  boilerplate_score: number;
};
type TemplateItem = { text: string; count: number };
type SpectrumResult = {
  available: boolean;
  items: SpectrumPoint[];
  unique_templates: number;
  request_volume: number;
  shown_templates: number;
  sampled: boolean;
};
const API = process.env.NEXT_PUBLIC_API_URL ?? "http://localhost:8000";
const nav = [
  { icon: Map, label: "Observatory" },
  { icon: Layers3, label: "Semantic atlas" },
  { icon: AudioLines, label: "Resolution spectrum" },
  { icon: FileSearch, label: "Template explorer" },
  { icon: Activity, label: "Agency intelligence" },
];
function compact(n?: number) {
  return n == null
    ? "—"
    : Intl.NumberFormat("en", {
        notation: n > 9999 ? "compact" : "standard",
        maximumFractionDigits: 1,
      }).format(n);
}
export default function Home() {
  const [overview, setOverview] = useState<Overview>();
  const [items, setItems] = useState<Resolution[]>([]);
  const [templates, setTemplates] = useState<TemplateItem[]>([]);
  const [atlas, setAtlas] = useState<AtlasResult>();
  const [spectrum, setSpectrum] = useState<SpectrumResult>();
  const [selectedPoint, setSelectedPoint] = useState<AtlasPoint>();
  const [query, setQuery] = useState("");
  const [searchMode, setSearchMode] = useState<string>();
  const [loading, setLoading] = useState(true);
  const [dark, setDark] = useState(true);
  const [showIntegrity, setShowIntegrity] = useState(true);
  useEffect(() => {
    Promise.all([
      fetch(`${API}/api/v1/overview`).then((r) => r.json()),
      fetch(`${API}/api/v1/resolutions?limit=8`).then((r) => r.json()),
      fetch(`${API}/api/v1/atlas?limit=2000`).then((r) => r.json()),
      fetch(`${API}/api/v1/spectrum?limit=3000`).then((r) => r.json()),
      fetch(`${API}/api/v1/templates?limit=3`).then((r) => r.json()),
    ])
      .then(([o, r, a, s, t]) => {
        setOverview(o);
        setItems(r.items ?? []);
        setAtlas(a);
        setSpectrum(s);
        setTemplates(t.items ?? []);
      })
      .catch(() => {})
      .finally(() => setLoading(false));
  }, []);
  async function search(e: React.FormEvent) {
    e.preventDefault();
    if (!query.trim()) return;
    try {
      const r = await fetch(
        `${API}/api/v1/search?q=${encodeURIComponent(query)}&limit=8`,
      );
      const result = await r.json();
      setItems(result.items ?? []);
      setSearchMode(result.mode);
    } catch {
      setSearchMode("unavailable");
    }
  }
  const metrics = [
    [
      "Requests indexed",
      overview?.records,
      "All source rows ingested",
      FileSearch,
    ],
    [
      "With descriptions",
      overview?.descriptions,
      "Text available for analysis",
      AudioLines,
    ],
    [
      "Agencies represented",
      overview?.agencies,
      "Across selected snapshot",
      Layers3,
    ],
    [
      "Distinct templates",
      overview?.templates,
      "Repeated exact normalized text",
      Sparkles,
    ],
  ] as const;
  const points = atlas?.points ?? [];
  const xs = points.map((point) => point.x);
  const ys = points.map((point) => point.y);
  const xMin = xs.length ? Math.min(...xs) : 0;
  const xMax = xs.length ? Math.max(...xs) : 1;
  const yMin = ys.length ? Math.min(...ys) : 0;
  const yMax = ys.length ? Math.max(...ys) : 1;
  const chartX = (value: number) =>
    55 + ((value - xMin) / Math.max(xMax - xMin, 0.001)) * 515;
  const chartY = (value: number) =>
    265 - ((value - yMin) / Math.max(yMax - yMin, 0.001)) * 225;
  const clusterColors = [
    "#6474db",
    "#49a18c",
    "#cf8c56",
    "#a276bd",
    "#d1697a",
    "#4d9ab1",
    "#9b9f48",
    "#c166a4",
  ];
  const spectrumPoints = spectrum?.items ?? [];
  const specX = (point: SpectrumPoint) => 28 + point.boilerplate_score * 270;
  const specY = (point: SpectrumPoint) => 91 - point.information_score * 75;
  return (
    <main className={dark ? "app dark" : "app"}>
      <aside className="sidebar">
        <div className="brand">
          <div className="brand-mark">
            <Activity size={18} />
          </div>
          <div>
            <b>Resolution</b>
            <span>INTELLIGENCE</span>
          </div>
          <button
            className="icon-button mobile-menu"
            disabled
            aria-label="Navigation is unavailable at this width"
            title="Use the desktop sidebar to navigate"
          >
            <Menu size={18} />
          </button>
        </div>
        <div className="workspace">
          <span className="workspace-dot" />
          <span>NYC 311 · 2020–present</span>
          <ChevronDown size={14} />
        </div>
        <div className="side-label">RESEARCH WORKSPACE</div>
        <nav>
          {nav.map(({ icon: Icon, label }) => (
            <button
              key={label}
              className={`nav-item ${label === "Observatory" ? "active" : ""}`}
              disabled={label !== "Observatory"}
              title={
                label === "Observatory"
                  ? undefined
                  : "This workspace is not implemented yet"
              }
            >
              <Icon size={17} />
              {label}
            </button>
          ))}
        </nav>
        <div className="side-label second">INVESTIGATE</div>
        <nav>
          {[
            "Topic explorer",
            "Anomaly workspace",
            "Language timeline",
            "Research laboratory",
          ].map((label, i) => {
            const Icon = [Sparkles, Activity, AudioLines, Settings2][i];
            return (
              <button
                key={label}
                className="nav-item"
                disabled
                title="This workspace is not implemented yet"
              >
                <Icon size={17} />
                {label}
              </button>
            );
          })}
        </nav>
        <div className="sidebar-spacer" />
        <div className="source-card">
          <div className="source-top">
            <span className="source-live" /> DATA SOURCE
          </div>
          <b>NYC Open Data</b>
          <p>
            311 Service Requests
            <br />
            2020 to Present
          </p>
          <a
            href="https://data.cityofnewyork.us/resource/erm2-nwe9.json"
            target="_blank"
          >
            View source <ExternalLink size={12} />
          </a>
        </div>
        <div className="profile">
          <div className="avatar">RI</div>
          <div>
            <b>Research workspace</b>
            <span>Local instance</span>
          </div>
          <button
            className="icon-button"
            disabled
            aria-label="Settings are not implemented yet"
          >
            <Settings2 size={16} />
          </button>
        </div>
      </aside>
      <section className="content">
        <header className="topbar">
          <div className="breadcrumbs">
            <span>Workspace</span>
            <span className="slash">/</span>
            <b>Observatory</b>
          </div>
          <div className="top-actions">
            <button
              className="period"
              disabled
              title="Dataset range controls are not implemented yet"
            >
              <span className="tiny-dot" /> Snapshot status{" "}
              <span className="status-text">
                {overview?.records ? "Data loaded" : "No data loaded"}
              </span>
              <ChevronDown size={14} />
            </button>
            <button
              className="icon-button"
              aria-label="Help"
              disabled
              title="Help panel is not implemented yet"
            >
              <CircleHelp size={17} />
            </button>
            <button
              className="icon-button"
              aria-label="Notifications"
              disabled
              title="Notifications are not implemented yet"
            >
              <Bell size={17} />
            </button>
            <button
              className="theme-toggle"
              onClick={() => setDark(!dark)}
              aria-label="Toggle theme"
            >
              <span />
            </button>
          </div>
        </header>
        <div className="page-wrap">
          <div className="page-heading">
            <div>
              <div className="eyebrow">
                <span className="eyebrow-line" /> MUNICIPAL LANGUAGE OBSERVATORY
              </div>
              <h1>
                How do cities describe
                <br />
                <em>getting things done?</em>
              </h1>
              <p className="intro">
                Explore the language agencies use to report on service requests.
                <br className="desktop-only" /> Find patterns, surface
                boilerplate, and inspect the detail behind the data.
              </p>
            </div>
            <a
              href={`${API}/api/v1/export.csv`}
              download
              className="export"
              style={{ textDecoration: "none" }}
            >
              <Download size={15} /> Export view
            </a>
          </div>
          {showIntegrity && (
            <div className="integrity-note">
              <span className="note-icon">i</span>
              <p>
                <b>Read reports as reports.</b> Resolution descriptions document
                what an agency recorded. They do not independently verify what
                happened or whether a request was successfully resolved.
              </p>
              <button
                aria-label="Dismiss scientific-integrity note"
                onClick={() => setShowIntegrity(false)}
              >
                <X size={15} />
              </button>
            </div>
          )}
          <div className="metrics">
            {metrics.map(([label, value, sub, Icon], i) => (
              <article className="metric" key={String(label)}>
                <div className="metric-head">
                  <span>{label}</span>
                  <span className={`metric-icon metric-${i}`}>
                    <Icon size={14} />
                  </span>
                </div>
                <div className="metric-value">
                  {loading ? "· · ·" : compact(value as number | undefined)}
                </div>
                <div className="metric-sub">
                  <span className="metric-dash">—</span>
                  {sub}
                </div>
              </article>
            ))}
          </div>
          <div className="section-title">
            <div>
              <span className="eyebrow-small">START WITH THE LANGUAGE</span>
              <h2>Resolution patterns</h2>
            </div>
            <button
              className="text-link"
              disabled
              title="Semantic atlas is not implemented yet"
            >
              Open semantic atlas <span>↗</span>
            </button>
          </div>
          <div className="feature-grid">
            <article className="atlas-card">
              <div className="card-top">
                <div>
                  <div className="card-kicker">
                    <span className="purple-dot" /> SEMANTIC LANDSCAPE
                  </div>
                  <h3>Explore the resolution space</h3>
                  <p>
                    Actual model projection; original vectors remain the source
                    for similarity.
                  </p>
                </div>
                <button
                  className="icon-button subtle"
                  disabled
                  title="Atlas controls are not implemented yet"
                >
                  <SlidersHorizontal size={16} />
                </button>
              </div>
              <div className="plot">
                {atlas?.available ? (
                  <>
                    <div className="plot-axis x-axis" />
                    <div className="plot-axis y-axis" />
                    <div className="plot-label y-label">UMAP DIMENSION 02</div>
                    <div className="plot-label x-label">UMAP DIMENSION 01</div>
                    <svg
                      viewBox="0 0 600 300"
                      preserveAspectRatio="none"
                      role="img"
                      aria-label="Sample of real resolution embeddings projected with UMAP. Use keyboard or pointer to inspect a point."
                    >
                      {points.map((point) => {
                        const radius =
                          1.8 +
                          Math.min(3.5, Math.sqrt(Math.log1p(point.requests)));
                        const color =
                          point.cluster_id < 0
                            ? "#9aa2af"
                            : clusterColors[
                                point.cluster_id % clusterColors.length
                              ];
                        return (
                          <circle
                            key={point.text_id}
                            cx={chartX(point.x)}
                            cy={chartY(point.y)}
                            r={radius}
                            fill={color}
                            opacity=".78"
                            tabIndex={0}
                            role="button"
                            aria-label={`${point.complaint_type ?? "Resolution"}; ${point.requests} requests; cluster ${point.cluster_id}`}
                            onClick={() => setSelectedPoint(point)}
                            onKeyDown={(event) => {
                              if (event.key === "Enter" || event.key === " ") {
                                event.preventDefault();
                                setSelectedPoint(point);
                              }
                            }}
                          >
                            <title>
                              {point.complaint_type ?? "Resolution"} ·{" "}
                              {point.requests} requests · cluster{" "}
                              {point.cluster_id}
                            </title>
                          </circle>
                        );
                      })}
                    </svg>
                    <span className="plot-caption">
                      {`${compact(atlas.shown)} of ${compact(atlas.population)} projected unique descriptions${atlas.sampled ? " · deterministic sample" : ""}`}
                    </span>
                  </>
                ) : (
                  <div className="plot-empty">
                    <div className="empty-ring">
                      <Layers3 size={20} />
                    </div>
                    <b>{atlas?.reason ?? "Projection not generated"}</b>
                    <span>
                      Run the embedding and projection stages
                      <br />
                      to map actual descriptions here.
                    </span>
                  </div>
                )}
                {selectedPoint && (
                  <div className="plot-selection">
                    <button
                      aria-label="Close point details"
                      onClick={() => setSelectedPoint(undefined)}
                    >
                      <X size={12} />
                    </button>
                    <b>
                      {selectedPoint.complaint_type ?? "Resolution description"}
                    </b>
                    <span>
                      {selectedPoint.redacted_text ||
                        "No redacted text available"}
                    </span>
                    <small>
                      {compact(selectedPoint.requests)} requests ·{" "}
                      {selectedPoint.cluster_id < 0
                        ? "unassigned noise"
                        : `cluster ${selectedPoint.cluster_id}`}
                    </small>
                  </div>
                )}
              </div>
              <div className="atlas-foot">
                <div>
                  <span className="foot-icon">
                    <Sparkles size={15} />
                  </span>
                  <p>
                    <b>Spatial proximity is an approximation.</b>
                    <br />A 2D projection can distort semantic distances.
                  </p>
                </div>
                <button disabled title="Semantic atlas is not implemented yet">
                  Explore atlas <span>→</span>
                </button>
              </div>
            </article>
            <div className="right-stack">
              <article className="spectrum-card">
                <div className="card-kicker">
                  <span className="orange-dot" /> LANGUAGE SIGNAL
                </div>
                <div className="spectrum-header">
                  <div>
                    <h3>Resolution spectrum</h3>
                    <p>Independent text signals · not outcome ratings</p>
                  </div>
                  <button
                    className="icon-button subtle"
                    disabled
                    title="Spectrum controls are not implemented yet"
                  >
                    <ChevronDown size={15} />
                  </button>
                </div>
                <div className="spectrum">
                  <svg
                    viewBox="0 0 320 110"
                    role="img"
                    aria-label="Resolution template scores: boilerplate propensity on x-axis and information content on y-axis"
                  >
                    <line x1="27" y1="94" x2="305" y2="94" />
                    <line x1="27" y1="10" x2="27" y2="94" />
                    <text x="27" y="106">
                      More boilerplate →
                    </text>
                    <text x="3" y="12">
                      ↑ Info
                    </text>
                    {spectrumPoints.map((point) => (
                      <circle
                        key={point.text_id}
                        cx={specX(point)}
                        cy={specY(point)}
                        r={
                          2 + Math.min(3, Math.sqrt(Math.log1p(point.requests)))
                        }
                      >
                        <title>
                          {point.requests} requests · information{" "}
                          {point.information_score} · boilerplate{" "}
                          {point.boilerplate_score}
                        </title>
                      </circle>
                    ))}
                  </svg>
                  {!spectrum?.available && (
                    <div className="spectrum-empty">
                      Score points appear after the data pipeline.
                    </div>
                  )}
                </div>
                <div className="spectrum-bottom">
                  <span className="score-chip">
                    <i />{" "}
                    {spectrum?.available
                      ? `${compact(spectrum.unique_templates)} templates · ${compact(spectrum.request_volume)} requests`
                      : "No scored descriptions"}
                  </span>
                  <button
                    className="arrow-button"
                    disabled
                    title="Resolution spectrum is not implemented yet"
                  >
                    ↗
                  </button>
                </div>
              </article>
              <article className="templates-card">
                <div className="templates-heading">
                  <div>
                    <div className="card-kicker">
                      <span className="green-dot" /> REPEATED LANGUAGE
                    </div>
                    <h3>Template signals</h3>
                  </div>
                  <button
                    className="arrow-button"
                    disabled
                    title="Template explorer is not implemented yet"
                  >
                    ↗
                  </button>
                </div>
                <p className="templates-desc">
                  Exact normalized matches. Repetition alone does not mean a
                  response lacks value.
                </p>
                <div className="template-list">
                  {templates.map((template, i) => (
                    <div className="template-row" key={template.text}>
                      <div className="template-num">0{i + 1}</div>
                      <div className="template-copy">
                        <b>Exact normalized description</b>
                        <span>{template.text}</span>
                      </div>
                      <span className="repeat-count">
                        ×{compact(template.count)}
                      </span>
                    </div>
                  ))}
                  {templates.length === 0 && (
                    <div className="no-templates">
                      No exact repeated descriptions
                      <br />
                      are present in this snapshot.
                    </div>
                  )}
                </div>
                <button
                  className="all-templates"
                  disabled
                  title="Template explorer is not implemented yet"
                >
                  View template explorer <span>→</span>
                </button>
              </article>
            </div>
          </div>
          <div className="section-title recent-title">
            <div>
              <span className="eyebrow-small">OBSERVED RECORDS</span>
              <h2>Resolution descriptions</h2>
            </div>
            <form className="searchbox" onSubmit={search}>
              <Search size={15} />
              <input
                aria-label="Search resolution descriptions"
                value={query}
                onChange={(e) => setQuery(e.target.value)}
                placeholder="Search reported language…"
              />
              <button type="submit" disabled={!query.trim()}>
                Search
              </button>
            </form>
          </div>
          <section className="table-card">
            <div className="table-toolbar">
              <span>
                {items.length
                  ? `${items.length} records shown`
                  : "No records loaded"}{" "}
                <i>·</i> Redacted text only
                {searchMode && (
                  <>
                    {" "}
                    <i>·</i>{" "}
                    {searchMode === "hybrid"
                      ? "Semantic + lexical search"
                      : "Lexical search (vector index unavailable)"}
                  </>
                )}
              </span>
              <button
                disabled
                title="Filtering controls are not implemented yet"
              >
                <Filter size={14} /> Filters <ChevronDown size={13} />
              </button>
            </div>
            <div className="table-wrap">
              <table>
                <thead>
                  <tr>
                    <th>REQUEST</th>
                    <th>AGENCY</th>
                    <th>COMPLAINT TYPE</th>
                    <th>REPORTED RESOLUTION</th>
                    <th>INFORMATION</th>
                  </tr>
                </thead>
                <tbody>
                  {items.map((row, i) => (
                    <tr key={row.unique_key ?? i}>
                      <td>
                        <span className="request-key">
                          {row.unique_key ?? "—"}
                        </span>
                        <span>
                          {row.created_date
                            ? new Date(row.created_date).toLocaleDateString(
                                "en-US",
                                {
                                  month: "short",
                                  day: "numeric",
                                  year: "numeric",
                                },
                              )
                            : "Date unavailable"}
                        </span>
                      </td>
                      <td>
                        <b className="agency-code">{row.agency ?? "—"}</b>
                      </td>
                      <td>{row.complaint_type ?? "—"}</td>
                      <td className="resolution-cell">
                        {row.redacted_text ?? (
                          <span className="muted">No description recorded</span>
                        )}
                      </td>
                      <td>
                        {row.information_score == null ? (
                          "—"
                        ) : (
                          <div className="score-meter">
                            <span>
                              <i
                                style={{
                                  width: `${Math.round(row.information_score * 100)}%`,
                                }}
                              />
                            </span>
                            {Math.round(row.information_score * 100)}%
                          </div>
                        )}
                      </td>
                    </tr>
                  ))}
                </tbody>
              </table>
              {!items.length && (
                <div className="table-empty">
                  <FileSearch size={20} />
                  <span>
                    Load a dataset with <code>make ingest</code> and{" "}
                    <code>make pipeline</code> to inspect redacted records.
                  </span>
                </div>
              )}
            </div>
            <div className="table-footer">
              Scores are reproducible heuristics. They describe textual detail,
              not agency performance or verified outcomes.
              <button
                disabled
                title="Research laboratory is not implemented yet"
              >
                Methodology <ExternalLink size={12} />
              </button>
            </div>
          </section>
          <footer>
            <span>
              RESOLUTION INTELLIGENCE <i>·</i> NYC 311
            </span>
            <span>
              Understanding how cities respond <i>·</i>{" "}
              <button onClick={() => setDark(!dark)}>Switch theme</button>
            </span>
          </footer>
        </div>
      </section>
    </main>
  );
}
