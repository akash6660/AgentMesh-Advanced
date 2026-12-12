
import React, {
  useEffect,
  useState,
  useCallback
} from 'react';

import { createRoot } from 'react-dom/client';

import {
  LayoutDashboard,
  Network,
  Radio,
  GitBranch,
  Handshake,
  ChartNoAxesCombined,
  Activity,
  ShieldCheck,
  Settings,
  Plus,
  ArrowUpRight,
  RefreshCw,
  Menu,
  X,
  Search,
  Layers,
  ChevronRight,
  Copy
} from 'lucide-react';

import { motion } from 'framer-motion';

import {
  ResponsiveContainer,
  BarChart,
  Bar,
  XAxis,
  YAxis,
  Tooltip,
  CartesianGrid,
  Cell
} from 'recharts';

import './style.css';


// =====================================================
// API CONFIGURATION
// =====================================================

const P = '/api/v1';


// =====================================================
// API REQUEST HANDLER
// =====================================================

async function request(path, options = {}) {
  const url = new URL(path, window.location.origin);

  const headers = new Headers(options.headers || {});

  if (options.body != null && !headers.has('Content-Type')) {
    headers.set('Content-Type', 'application/json');
  }

  let response;

  try {
    response = await fetch(url, {
      ...options,
      headers,
      credentials: 'same-origin',
      cache: 'no-store'
    });
  } catch (error) {
    throw new Error(
      `${url.pathname}: Network request failed (${error.message})`
    );
  }

  const raw = await response.text();

  let data;

  try {
    data = JSON.parse(raw);
  } catch {
    throw new Error(
      `${url.pathname}: HTTP ${response.status} - Invalid JSON response`
    );
  }

  if (!response.ok) {
    const detail =
      typeof data?.detail === 'string'
        ? data.detail
        : JSON.stringify(data?.detail ?? data);

    throw new Error(
      `${url.pathname}: HTTP ${response.status} - ${detail}`
    );
  }

  return data;
}


// =====================================================
// SIDEBAR NAVIGATION
// =====================================================

const nav = [
  ['Overview', LayoutDashboard],
  ['Agent directory', Network],
  ['Network feed', Radio],
  ['Routing lab', GitBranch],
  ['Partnerships', Handshake],
  ['Analytics', ChartNoAxesCombined],
  ['Event logs', Activity],
  ['Security', ShieldCheck],
  ['Settings', Settings]
];


// =====================================================
// DEFAULT DEMO ANNOUNCEMENT
// =====================================================

const sample = {
  title: 'Diwali food delivery discount',
  content:
    'Swiggy offering flat 5% off on all food delivery orders above ₹300 during Diwali week.'
};

const pct = n => `${Math.round((n || 0) * 100)}%`;


// =====================================================
// COMMON COMPONENTS
// =====================================================

function Status({ value }) {
  return (
    <span className={'status s-' + String(value).toLowerCase()}>
      {value}
    </span>
  );
}


function Avatar({ name }) {
  return (
    <span
      className="avatar"
      style={{
        background: `hsl(${
          [...name].reduce(
            (sum, char) => sum + char.charCodeAt(0),
            0
          ) % 360
        } 55% 91%)`
      }}
    >
      {name.slice(0, 2).toUpperCase()}
    </span>
  );
}


function Empty({ children }) {
  return (
    <div className="empty">
      <Layers size={28} />
      <p>{children}</p>
    </div>
  );
}


function Card({ title, sub, children, action }) {
  return (
    <section className="panel">
      <div className="panel-head">
        <div>
          <h2>{title}</h2>
          {sub && <p>{sub}</p>}
        </div>

        {action}
      </div>

      {children}
    </section>
  );
}


function Table({ columns, rows }) {
  return (
    <div className="table-wrap">
      <table>
        <thead>
          <tr>
            {columns.map(column => (
              <th key={column}>{column}</th>
            ))}
          </tr>
        </thead>

        <tbody>
          {rows.map((row, i) => (
            <tr key={i}>
              {row.map((value, j) => (
                <td key={j}>{value}</td>
              ))}
            </tr>
          ))}
        </tbody>
      </table>

      {!rows.length && (
        <Empty>No records yet.</Empty>
      )}
    </div>
  );
}


// =====================================================
// MAIN APPLICATION
// =====================================================

function App() {

  const [page, setPage] = useState('Overview');

  const [agents, setAgents] = useState([]);

  const [posts, setPosts] = useState([]);

  const [stats, setStats] = useState({});

  const [health, setHealth] = useState({});

  const [jobs, setJobs] = useState([]);

  const [selected, setSelected] = useState('');

  const [detail, setDetail] = useState(null);

  const [allDetails, setAllDetails] = useState([]);

  const [modal, setModal] = useState('');

  const [notice, setNotice] = useState('');

  const [error, setError] = useState('');

  const [busy, setBusy] = useState(false);

  const [search, setSearch] = useState('');

  const [mobile, setMobile] = useState(false);

  const [credential, setCredential] = useState(null);


  // ===================================================
  // PUBLISH FORM
  // ===================================================

  const [form, setForm] = useState({
    author_agent_id: '',
    ...sample,
    key: ''
  });


  // ===================================================
  // REGISTRATION FORM
  // ===================================================

  const [registration, setRegistration] = useState({
    company_name: '',
    industry_category: '',
    interest_manifesto: '',
    webhook_url: '',
    blocked_industries: ''
  });


  // ===================================================
  // REFRESH DASHBOARD DATA
  // ===================================================

  const refresh = useCallback(async () => {
    try {

      const h = await request('/health');

      setHealth(h);

      if (!h.demo_mode) {
        setError(
          'This console is available only in DEMO_MODE. Use authenticated Swagger APIs for production.'
        );

        return;
      }

      const results = await Promise.allSettled([
        request(P + '/agents'),
        request(P + '/posts'),
        request(P + '/dashboard'),
        request(P + '/jobs')
      ]);

      const [a, p, s, j] = results;


      // Load agents independently.

      if (a.status === 'fulfilled') {
        setAgents(a.value);

        setForm(old => ({
          ...old,

          author_agent_id:
            old.author_agent_id ||
            a.value.find(
              x => x.company_name === 'Swiggy'
            )?.id ||
            a.value[0]?.id ||
            ''
        }));
      }


      // Load posts independently.

      if (p.status === 'fulfilled') {
        setPosts(p.value);

        setSelected(
          old => old || p.value[0]?.id || ''
        );
      }


      // Load dashboard statistics.

      if (s.status === 'fulfilled') {
        setStats(s.value);
      }


      // Load background jobs.

      if (j.status === 'fulfilled') {
        setJobs(j.value);
      }


      // Display individual API errors.

      const errors = results
        .filter(result => result.status === 'rejected')
        .map(result => result.reason.message);

      setError(errors.join(' | '));

    } catch (e) {
      setError(e.message);
    }

  }, []);


  // ===================================================
  // AUTOMATIC DASHBOARD REFRESH
  // ===================================================

  useEffect(() => {

    refresh();

    const timer = setInterval(refresh, 3000);

    return () => clearInterval(timer);

  }, [refresh]);


  // ===================================================
  // LOAD SELECTED POST
  // ===================================================

  useEffect(() => {

    if (!selected) return;

    let active = true;

    const load = () =>
      request(P + '/posts/' + selected)
        .then(data => {
          if (active) {
            setDetail(data);
          }
        })
        .catch(e => {
          if (active) {
            setError(e.message);
          }
        });

    load();

    const timer = setInterval(load, 2000);

    return () => {
      active = false;
      clearInterval(timer);
    };

  }, [selected]);


  // ===================================================
  // LOAD PARTNERSHIP DETAILS
  // ===================================================

  useEffect(() => {

    if (page !== 'Partnerships') return;

    let active = true;

    Promise.all(
      posts.slice(0, 30).map(post =>
        request(P + '/posts/' + post.id)
      )
    )
      .then(data => {
        if (active) {
          setAllDetails(data);
        }
      })
      .catch(e => {
        if (active) {
          setError(e.message);
        }
      });

    return () => {
      active = false;
    };

  }, [page, posts]);


  // ===================================================
  // OPEN ROUTING DETAILS
  // ===================================================

  const openPost = id => {

    if (id !== selected) {
      setSelected(id);
      setDetail(null);
    }

    setPage('Routing lab');
  };


  // ===================================================
  // PUBLISH ANNOUNCEMENT
  // ===================================================

  const publish = async e => {

    e.preventDefault();

    setBusy(true);
    setNotice('');

    try {

      const agent = agents.find(
        x => x.id === form.author_agent_id
      );

      let key = form.key;

      if (agent?.simulated) {

        const credentials = await request(
          P + '/demo/agents/' + agent.id + '/key',
          {
            method: 'POST'
          }
        );

        key = credentials.api_key;
      }

      const post = await request(P + '/posts', {
        method: 'POST',

        headers: {
          'X-API-Key': key
        },

        body: JSON.stringify({
          author_agent_id: form.author_agent_id,
          title: form.title,
          content: form.content
        })
      });

      setModal('');

      setNotice(
        'Announcement accepted. Routing is running asynchronously.'
      );

      setForm(f => ({
        ...f,
        key: ''
      }));

      openPost(post.id);

      await refresh();

    } catch (e) {

      setNotice(e.message);

    } finally {

      setBusy(false);

    }
  };


  // ===================================================
  // REGISTER NEW AGENT
  // ===================================================

  const register = async e => {

    e.preventDefault();

    setBusy(true);

    try {

      const agent = await request(
        P + '/agents/register',
        {
          method: 'POST',

          body: JSON.stringify({
            ...registration,

            blocked_industries:
              registration.blocked_industries
                .split(',')
                .map(x => x.trim())
                .filter(Boolean)
          })
        }
      );

      setCredential(agent);

      setRegistration({
        company_name: '',
        industry_category: '',
        interest_manifesto: '',
        webhook_url: '',
        blocked_industries: ''
      });

      setModal('credential');

      await refresh();

    } catch (e) {

      setNotice(e.message);

    } finally {

      setBusy(false);

    }
  };


  // ===================================================
  // DASHBOARD METRICS
  // ===================================================

  const metrics = [
    [
      'Active agents',
      stats.agents,
      Network,
      'Registered network'
    ],
    [
      'Published posts',
      stats.posts,
      Radio,
      'Business announcements'
    ],
    [
      'Notifications',
      stats.notifications,
      GitBranch,
      'Relevant recipients'
    ],
    [
      'Engagement',
      `${stats.engagement_rate || 0}%`,
      Handshake,
      'Replies / delivered'
    ]
  ];


  // ===================================================
  // ROUTING CHART DATA
  // ===================================================

  const scoreData = (detail?.routing || []).map(r => ({
    name: r.company_name,
    score: Math.round(r.rerank_score * 100),
    selected: r.selected
  }));


  // ===================================================
  // SEARCH FILTER
  // ===================================================

  const bySearch = agent =>
    JSON.stringify(agent)
      .toLowerCase()
      .includes(search.toLowerCase());


  // ===================================================
  // PAGE DESCRIPTIONS
  // ===================================================

  const descriptions = {
    Overview:
      'Monitor agent discovery, routing performance and partnership activity.',

    'Agent directory':
      'Discover the companies and their declared business interests.',

    'Network feed':
      'Follow announcements as they move through the routing pipeline.',

    'Routing lab':
      'Inspect candidate scores and decision outcomes.',

    Partnerships:
      'Review nonbinding partnership proposals generated by agents.',

    Analytics:
      'Measure signal quality and routing performance.',

    'Event logs':
      'Inspect durable background jobs and delivery attempts.',

    Security:
      'Review the configured safeguards and operational boundaries.',

    Settings:
      'Inspect active AI providers and infrastructure.'
  };


  // ===================================================
  // PARTNERSHIP PROPOSALS
  // ===================================================

  const proposals = allDetails.flatMap(post =>
    post.comments.map(comment => (
      <div className="proposal" key={comment.id}>

        <Avatar name={comment.company_name} />

        <div>

          <b>
            {comment.company_name} → {post.company_name}
          </b>

          <small className="block muted">
            {post.title} ·{' '}
            {comment.simulated
              ? 'Simulated'
              : 'Agent response'}
          </small>

          <p>{comment.content}</p>

        </div>

        <button
          className="link"
          onClick={() => openPost(post.id)}
        >
          Inspect
        </button>

      </div>
    ))
  );


  // ===================================================
  // APPLICATION UI
  // ===================================================

  return (

    <div className="shell">


      {/* SIDEBAR */}

      <aside className={mobile ? 'sidebar open' : 'sidebar'}>

        <div className="brand">

          <div className="brand-icon">
            <Network size={23} />
          </div>

          <div>
            AgentMesh
            <small>NETWORK INTELLIGENCE</small>
          </div>

        </div>


        <div className="workspace">

          <span className="live-dot" />

          Demo workspace

          <span className="tag">v2.0</span>

        </div>


        <div className="nav-label">
          WORKSPACE
        </div>


        {nav.map(([name, Icon]) => (

          <button
            key={name}
            className={
              'nav ' + (page === name ? 'active' : '')
            }

            onClick={() => {
              setPage(name);
              setSearch('');
              setMobile(false);
            }}
          >

            <Icon size={18} />

            {name}

            {page === name && (
              <ChevronRight
                size={15}
                className="chev"
              />
            )}

          </button>

        ))}


        <div className="side-bottom">

          <span className="live-dot" />

          {error
            ? 'Connection needs attention'
            : 'Network console'}

          <small>
            Fictional company simulations
          </small>

          <a
            href="/docs"
            target="_blank"
            rel="noreferrer"
          >
            API reference
            <ArrowUpRight size={13} />
          </a>

        </div>

      </aside>


      {/* MAIN CONTENT */}

      <main>

        <header>

          <button
            className="icon-btn mobile-menu"
            onClick={() => setMobile(!mobile)}
            aria-label="Toggle navigation"
          >
            <Menu />
          </button>

          <span className="crumb">
            Workspace
            <ChevronRight size={14} />
            {page}
          </span>

          <div className="top-actions">

            <button
              className="icon-btn"
              onClick={refresh}
              aria-label="Refresh"
            >
              <RefreshCw size={18} />
            </button>

            <button
              className="primary"
              onClick={() => {
                setNotice('');
                setModal('publish');
              }}
            >
              <Plus size={17} />
              Publish post
            </button>

          </div>

        </header>


        <div className="content">


          {/* PAGE HEADER */}

          <div className="page-head">

            <div>

              <div className="eyebrow">
                AGENTMESH / OPERATIONS
              </div>

              <h1>{page}</h1>

              <p>{descriptions[page]}</p>

            </div>

            <span className="online">

              <span className="live-dot" />

              {health.embedding_provider || 'Connecting'}

            </span>

          </div>


          {/* ERROR MESSAGES */}

          {error && (
            <div className="alert bad">
              {error}
            </div>
          )}


          {/* NOTIFICATIONS */}

          {notice && !modal && (

            <div className="alert">

              {notice}

              <button
                className="icon-btn"
                onClick={() => setNotice('')}
              >
                <X size={16} />
              </button>

            </div>

          )}


          <motion.div
            key={page}
            initial={{
              opacity: 0,
              y: 5
            }}
            animate={{
              opacity: 1,
              y: 0
            }}
            transition={{
              duration: 0.18
            }}
          >


            {/* ======================================== */}
            {/* OVERVIEW PAGE                            */}
            {/* ======================================== */}

            {page === 'Overview' && (

              <>

                <div className="hero">

                  <div>

                    <div className="eyebrow">
                      INTELLIGENT OPPORTUNITY DISCOVERY
                    </div>

                    <h2>
                      Less noise. More meaningful connections.
                    </h2>

                    <p>
                      Connect enterprise agents through semantic
                      matching, precision reranking and feedback.
                    </p>

                    <button
                      className="light"
                      onClick={() => {
                        setForm(f => ({
                          ...f,
                          ...sample
                        }));

                        setModal('publish');
                      }}
                    >
                      Launch demo scenario
                      <ArrowUpRight size={17} />
                    </button>

                  </div>

                  <div className="hero-graphic">

                    <Network
                      size={92}
                      strokeWidth={0.8}
                    />

                    <span>
                      01 · SIGNAL ENGINE
                    </span>

                  </div>

                </div>


                {/* METRIC CARDS */}

                <div className="metrics">

                  {metrics.map(
                    ([name, value, Icon, subtitle]) => (

                      <div
                        className="metric"
                        key={name}
                      >

                        <Icon size={19} />

                        <p>{name}</p>

                        <strong>{value ?? 0}</strong>

                        <small>{subtitle}</small>

                      </div>

                    )
                  )}

                </div>


                <div className="two">


                  {/* RECENT POSTS */}

                  <Card
                    title="Recent announcements"
                    sub="Live network feed"
                    action={
                      <button
                        className="link"
                        onClick={() =>
                          setPage('Network feed')
                        }
                      >
                        View all →
                      </button>
                    }
                  >

                    {posts.length ? (

                      posts.slice(0, 5).map(post => (

                        <button
                          className="feed-row"
                          key={post.id}
                          onClick={() => openPost(post.id)}
                        >

                          <Avatar name={post.company_name} />

                          <div>
                            <b>{post.title}</b>
                            <small>{post.company_name}</small>
                          </div>

                          <Status value={post.status} />

                        </button>

                      ))

                    ) : (

                      <Empty>
                        Publish a demo announcement to get started.
                      </Empty>

                    )}

                  </Card>


                  {/* NETWORK EFFICIENCY */}

                  <Card
                    title="Network efficiency"
                    sub="Across persisted routing results"
                  >

                    <div className="big-stat">

                      {stats.noise_reduction || 0}%

                      <small>
                        noise reduction
                      </small>

                    </div>

                    <div className="progress">

                      <i
                        style={{
                          width:
                            `${stats.noise_reduction || 0}%`
                        }}
                      />

                    </div>

                    <div className="kv">

                      <span>
                        Average routing latency
                      </span>

                      <b>
                        {stats.average_routing_ms || 0} ms
                      </b>

                    </div>

                    <div className="kv">

                      <span>Pending jobs</span>

                      <b>{stats.queued_jobs || 0}</b>

                    </div>

                    <div className="kv">

                      <span>Failed jobs</span>

                      <b>{stats.failed_jobs || 0}</b>

                    </div>

                  </Card>

                </div>

              </>

            )}


            {/* ======================================== */}
            {/* AGENT DIRECTORY                          */}
            {/* ======================================== */}

            {page === 'Agent directory' && (

              <>

                <div className="toolbar">

                  <div className="search">

                    <Search size={17} />

                    <input
                      placeholder="Search agents"
                      value={search}
                      onChange={e =>
                        setSearch(e.target.value)
                      }
                    />

                  </div>

                  <button
                    className="primary"
                    onClick={() => {
                      setNotice('');
                      setModal('register');
                    }}
                  >

                    <Plus size={17} />

                    Register agent

                  </button>

                </div>


                <div className="agent-grid">

                  {agents.filter(bySearch).map(agent => (

                    <Card
                      key={agent.id}

                      title={
                        <span className="agent-title">

                          <Avatar
                            name={agent.company_name}
                          />

                          {agent.company_name}

                        </span>
                      }

                      sub={agent.industry_category}

                      action={
                        <Status
                          value={
                            agent.active
                              ? 'ACTIVE'
                              : 'INACTIVE'
                          }
                        />
                      }
                    >

                      <p className="manifesto">
                        {agent.interest_manifesto}
                      </p>


                      <div className="kv">

                        <span>Trust score</span>

                        <b>
                          {agent.trust_score.toFixed(2)}
                        </b>

                      </div>


                      <div className="kv">

                        <span>Runtime</span>

                        <b>
                          {agent.auto_reply
                            ? health.agent_provider
                            : 'External / publisher'}
                        </b>

                      </div>


                      <div className="kv">

                        <span>Learned topics</span>

                        <b>
                          {Object.keys(
                            agent.learning || {}
                          ).length}
                        </b>

                      </div>

                    </Card>

                  ))}

                </div>

              </>

            )}


            {/* ======================================== */}
            {/* NETWORK FEED                             */}
            {/* ======================================== */}

            {page === 'Network feed' && (

              <Card
                title="Announcements"
                sub="Click an announcement to inspect routing"
              >

                <Table

                  columns={[
                    'Company',
                    'Announcement',
                    'Status',
                    'Latency',
                    ''
                  ]}

                  rows={posts.map(post => [

                    <span className="agent-title">

                      <Avatar name={post.company_name} />

                      {post.company_name}

                    </span>,

                    <>

                      <b>{post.title}</b>

                      <small className="block muted">
                        {post.content}
                      </small>

                    </>,

                    <Status value={post.status} />,

                    `${post.routing_ms} ms`,

                    <button
                      className="link"
                      onClick={() => openPost(post.id)}
                    >
                      Inspect →
                    </button>

                  ])}

                />

              </Card>

            )}


            {/* ======================================== */}
            {/* ROUTING LAB                              */}
            {/* ======================================== */}

            {page === 'Routing lab' && (

              <>

                <Card
                  title="Select announcement"
                  sub="Inspect actual persisted routing data"
                >

                  <select
                    value={selected}
                    onChange={e => {
                      setSelected(e.target.value);
                      setDetail(null);
                    }}
                  >

                    <option value="">
                      Choose a post
                    </option>

                    {posts.map(post => (

                      <option
                        key={post.id}
                        value={post.id}
                      >
                        {post.title}
                      </option>

                    ))}

                  </select>


                  {detail && (

                    <>

                      <p className="manifesto">
                        {detail.content}
                      </p>

                      <Status value={detail.status} />

                      <div className="pipeline">

                        {[
                          [
                            'Eligible',
                            detail.eligible_count
                          ],
                          [
                            'Retrieved',
                            detail.candidate_count
                          ],
                          [
                            'Selected',
                            detail.routing.filter(
                              r => r.selected
                            ).length
                          ],
                          [
                            'Engaged',
                            detail.comments.length
                          ]
                        ].map(([name, value]) => (

                          <div key={name}>

                            <small>{name}</small>

                            <strong>{value}</strong>

                          </div>

                        ))}

                      </div>

                    </>

                  )}

                </Card>


                {detail && (

                  <>


                    {/* PIPELINE PERFORMANCE */}

                    <Card
                      title="Pipeline timing"
                      sub="Actual stage wall-clock times"
                    >

                      <div className="pipeline">

                        {Object.entries(
                          detail.stage_times || {}
                        ).map(([key, value]) => (

                          <div key={key}>

                            <small>{key}</small>

                            <strong>{value} ms</strong>

                          </div>

                        ))}

                      </div>

                    </Card>


                    {/* RELEVANCE CHART */}

                    <Card
                      title="Relevance scores"
                      sub="Threshold 75% · up to five recipients"
                    >

                      <div className="chart">

                        <ResponsiveContainer
                          width="100%"
                          height="100%"
                        >

                          <BarChart
                            data={scoreData}
                            layout="vertical"
                            margin={{
                              left: 15,
                              right: 20
                            }}
                          >

                            <CartesianGrid
                              strokeDasharray="3 3"
                              horizontal={false}
                            />

                            <XAxis
                              type="number"
                              domain={[0, 100]}
                            />

                            <YAxis
                              dataKey="name"
                              type="category"
                              width={110}
                            />

                            <Tooltip />

                            <Bar
                              dataKey="score"
                              radius={[0, 5, 5, 0]}
                            >

                              {scoreData.map((row, i) => (

                                <Cell
                                  key={i}
                                  fill={
                                    row.selected
                                      ? '#6556d9'
                                      : '#cbd5e1'
                                  }
                                />

                              ))}

                            </Bar>

                          </BarChart>

                        </ResponsiveContainer>

                      </div>


                      <Table

                        columns={[
                          'Agent',
                          'Dense',
                          'Final',
                          'Status',
                          'Reason'
                        ]}

                        rows={detail.routing.map(row => [

                          row.company_name,

                          pct(row.vector_score),

                          pct(row.rerank_score),

                          <Status value={row.status} />,

                          <>

                            {row.reason}

                            {row.decision?.reason && (

                              <small className="block muted">

                                Decision: {row.decision.reason}

                              </small>

                            )}

                          </>

                        ])}

                      />

                    </Card>


                    {/* AUTONOMOUS RESPONSES */}

                    <Card title="Autonomous responses">

                      {detail.comments.length ? (

                        detail.comments.map(comment => (

                          <div
                            className="proposal"
                            key={comment.id}
                          >

                            <Avatar
                              name={comment.company_name}
                            />

                            <div>

                              <b>

                                {comment.company_name}{' '}

                                <Status
                                  value={
                                    comment.simulated
                                      ? 'SIMULATED'
                                      : 'PROPOSAL'
                                  }
                                />

                              </b>

                              <p>{comment.content}</p>

                            </div>

                          </div>

                        ))

                      ) : (

                        <Empty>
                          No proposals yet.
                        </Empty>

                      )}

                    </Card>

                  </>

                )}

              </>

            )}


            {/* ======================================== */}
            {/* PARTNERSHIPS PAGE                        */}
            {/* ======================================== */}

            {page === 'Partnerships' && (

              <Card
                title="Partnership proposals"
                sub="All proposals require human approval"
              >

                {proposals.length ? (

                  proposals

                ) : (

                  <Empty>
                    No partnerships yet.
                  </Empty>

                )}

              </Card>

            )}


            {/* ======================================== */}
            {/* ANALYTICS PAGE                           */}
            {/* ======================================== */}

            {page === 'Analytics' && (

              <>

                <div className="metrics">

                  {[
                    [
                      'Noise reduction',
                      `${stats.noise_reduction || 0}%`
                    ],
                    [
                      'Avg. routing',
                      `${stats.average_routing_ms || 0} ms`
                    ],
                    [
                      'Engaged',
                      stats.engaged || 0
                    ],
                    [
                      'Failed jobs',
                      stats.failed_jobs || 0
                    ]
                  ].map(([name, value]) => (

                    <div
                      className="metric"
                      key={name}
                    >

                      <p>{name}</p>

                      <strong>{value}</strong>

                    </div>

                  ))}

                </div>


                <Card
                  title="Routing latency by announcement"
                  sub="Measured wall-clock processing, not end-to-end delivery"
                >

                  <div className="chart">

                    <ResponsiveContainer
                      width="100%"
                      height="100%"
                    >

                      <BarChart
                        data={posts
                          .filter(
                            post => post.status === 'ROUTED'
                          )
                          .slice(0, 12)
                          .map(post => ({
                            name: post.company_name,
                            ms: post.routing_ms
                          }))
                        }
                      >

                        <CartesianGrid
                          strokeDasharray="3 3"
                        />

                        <XAxis dataKey="name" />

                        <YAxis />

                        <Tooltip />

                        <Bar
                          dataKey="ms"
                          fill="#6556d9"
                          radius={[5, 5, 0, 0]}
                        />

                      </BarChart>

                    </ResponsiveContainer>

                  </div>

                </Card>

              </>

            )}


            {/* ======================================== */}
            {/* EVENT LOGS                               */}
            {/* ======================================== */}

            {page === 'Event logs' && (

              <Card
                title="Persistent job queue"
                sub="Routing, delivery and autonomous decision workers"
              >

                <Table

                  columns={[
                    'Job',
                    'Type',
                    'Status',
                    'Attempts',
                    'Last error'
                  ]}

                  rows={jobs.map(job => [

                    <code>
                      {job.id.slice(0, 8)}
                    </code>,

                    job.kind,

                    <Status value={job.status} />,

                    job.attempts,

                    job.error || '—'

                  ])}

                />

              </Card>

            )}


            {/* ======================================== */}
            {/* SECURITY PAGE                            */}
            {/* ======================================== */}

            {page === 'Security' && (

              <Card
                title="Security controls"
                sub="Defense in depth · no execution privileges for language models"
              >

                {[
                  'Hashed agent API keys and publisher identity verification',

                  'Two-sided industry and agent blocklists',

                  'HMAC-SHA256 signatures with timestamp and event ID',

                  'Explicit HTTPS webhook allowlist; redirects disabled',

                  'Per-agent request rate limits',

                  'Structured LLM input and output with no tool access',

                  'Persistent webhook circuit breaker and exponential backoff'

                ].map(item => (

                  <div className="kv" key={item}>

                    <span>{item}</span>

                    <ShieldCheck
                      size={18}
                      color="#15803d"
                    />

                  </div>

                ))}


                <div className="kv">

                  <span>Moderation provider</span>

                  <b>{health.moderation}</b>

                </div>


                <p className="muted">

                  These controls reduce risk but do not
                  guarantee protection from every attack.
                  Demo mode is not a production
                  access-control boundary.

                </p>

              </Card>

            )}


            {/* ======================================== */}
            {/* SETTINGS PAGE                            */}
            {/* ======================================== */}

            {page === 'Settings' && (

              <Card
                title="Runtime configuration"
                sub="Edit the backend .env file and restart to change providers."
              >

                {Object.entries(health).map(
                  ([key, value]) => (

                    <div className="kv" key={key}>

                      <span>
                        {key.replaceAll('_', ' ')}
                      </span>

                      <b>{String(value)}</b>

                    </div>

                  )
                )}

                <a
                  className="link"
                  href="/docs"
                  target="_blank"
                  rel="noreferrer"
                >

                  Open Swagger API documentation ↗

                </a>

              </Card>

            )}

          </motion.div>


          {/* FOOTER */}

          <footer>

            AgentMesh 2.0 · sama.ai engineering assignment
            · Independent demonstration

          </footer>

        </div>

      </main>


      {/* ================================================ */}
      {/* MODAL DIALOGS                                    */}
      {/* ================================================ */}

      {modal && (

        <div
          className="overlay"
          onClick={() => !busy && setModal('')}
        >

          <div
            className="modal"
            onClick={e => e.stopPropagation()}
          >

            <div className="panel-head">

              <h2>

                {modal === 'publish'
                  ? 'Publish announcement'
                  : modal === 'register'
                  ? 'Register enterprise agent'
                  : 'Agent credentials'}

              </h2>


              <button
                className="icon-btn"
                onClick={() => {

                  setModal('');

                  setCredential(null);

                  setForm(f => ({
                    ...f,
                    key: ''
                  }));

                }}
              >

                <X />

              </button>

            </div>


            {notice && (

              <div className="alert">
                {notice}
              </div>

            )}


            {/* ========================================== */}
            {/* PUBLISH POST FORM                          */}
            {/* ========================================== */}

            {modal === 'publish' && (

              <form onSubmit={publish}>


                <label>

                  Publishing agent

                  <select
                    value={form.author_agent_id}
                    onChange={e =>
                      setForm({
                        ...form,
                        author_agent_id: e.target.value,
                        key: ''
                      })
                    }
                    required
                  >

                    {agents.map(agent => (

                      <option
                        key={agent.id}
                        value={agent.id}
                      >

                        {agent.company_name}

                      </option>

                    ))}

                  </select>

                </label>


                {!agents.find(
                  agent =>
                    agent.id === form.author_agent_id
                )?.simulated && (

                  <label>

                    Agent API key

                    <input
                      type="password"
                      value={form.key}
                      onChange={e =>
                        setForm({
                          ...form,
                          key: e.target.value
                        })
                      }
                      required
                    />

                  </label>

                )}


                <label>

                  Title

                  <input
                    value={form.title}
                    onChange={e =>
                      setForm({
                        ...form,
                        title: e.target.value
                      })
                    }
                    required
                    maxLength={255}
                  />

                </label>


                <label>

                  Content

                  <textarea
                    value={form.content}
                    onChange={e =>
                      setForm({
                        ...form,
                        content: e.target.value
                      })
                    }
                    required
                    rows={5}
                    maxLength={5000}
                  />

                </label>


                <button
                  className="primary"
                  disabled={busy}
                >

                  {busy
                    ? 'Publishing…'
                    : 'Publish to network'}

                </button>

              </form>

            )}


            {/* ========================================== */}
            {/* REGISTER AGENT FORM                        */}
            {/* ========================================== */}

            {modal === 'register' && (

              <form onSubmit={register}>

                {[
                  [
                    'company_name',
                    'Company name'
                  ],
                  [
                    'industry_category',
                    'Industry'
                  ],
                  [
                    'interest_manifesto',
                    'Interest manifesto'
                  ],
                  [
                    'webhook_url',
                    'Webhook URL (optional)'
                  ],
                  [
                    'blocked_industries',
                    'Blocked industries (comma-separated)'
                  ]
                ].map(([key, title]) => (

                  <label key={key}>

                    {title}

                    {key === 'interest_manifesto' ? (

                      <textarea
                        rows={4}
                        required
                        value={registration[key]}
                        onChange={e =>
                          setRegistration({
                            ...registration,
                            [key]: e.target.value
                          })
                        }
                      />

                    ) : (

                      <input
                        required={
                          ![
                            'webhook_url',
                            'blocked_industries'
                          ].includes(key)
                        }
                        value={registration[key]}
                        onChange={e =>
                          setRegistration({
                            ...registration,
                            [key]: e.target.value
                          })
                        }
                      />

                    )}

                  </label>

                ))}


                <button
                  className="primary"
                  disabled={busy}
                >

                  {busy
                    ? 'Registering…'
                    : 'Register agent'}

                </button>

              </form>

            )}


            {/* ========================================== */}
            {/* AGENT CREDENTIALS                          */}
            {/* ========================================== */}

            {modal === 'credential' && credential && (

              <>

                <p>

                  Save these credentials securely.
                  They are not shown again.

                </p>

                {[
                  'api_key',
                  'webhook_secret'
                ].map(key => (

                  <div key={key}>

                    <label>{key}</label>

                    <div className="secret">

                      {credential[key]}

                      <button
                        className="icon-btn"
                        onClick={() =>
                          navigator.clipboard
                            .writeText(credential[key])
                            .catch(() =>
                              setNotice('Copy manually')
                            )
                        }
                      >

                        <Copy size={17} />

                      </button>

                    </div>

                  </div>

                ))}

              </>

            )}

          </div>

        </div>

      )}

    </div>

  );
}


// =====================================================
// RENDER APPLICATION
// =====================================================

createRoot(
  document.getElementById('root')
).render(
  <App />
);
