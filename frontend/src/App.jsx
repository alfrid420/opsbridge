import { useEffect, useState } from 'react'
import { api, login, logout, currentUser, API_URL } from './api.js'

const STATUSES = ['open', 'in_progress', 'waiting_customer', 'resolved', 'closed']
const PRIORITIES = ['low', 'medium', 'high', 'urgent']

function LoginForm({ onLogin, onBack }) {
  const [email, setEmail] = useState('manager@acme.demo')
  const [password, setPassword] = useState('demo1234')
  const [error, setError] = useState('')
  const [busy, setBusy] = useState(false)
  const submit = async (e) => {
    e.preventDefault()
    if (busy) return
    setError('')
    setBusy(true)
    try {
      const user = await login(email, password)
      onLogin(user)
    } catch (err) {
      setError(err.message)
    } finally {
      setBusy(false)
    }
  }
  return (
    <div className="login-wrap">
      <form className="card login-card" onSubmit={submit}>
        <h1>OpsBridge</h1>
        <p className="muted">Business operations — sign in to your workspace.</p>
        <label>Email<input value={email} onChange={(e) => setEmail(e.target.value)} /></label>
        <label>Password<input type="password" value={password} onChange={(e) => setPassword(e.target.value)} /></label>
        {error && <p className="error">{error}</p>}
        <button type="submit" disabled={busy}>{busy ? 'Signing in…' : 'Sign in'}</button>
        <p className="muted small">Demo: manager@acme.demo / demo1234 (also admin@, agent@, viewer@acme.demo)</p>
        {onBack && <p className="muted small"><a href="#" onClick={(e) => { e.preventDefault(); onBack() }}>← Back to site</a></p>}
      </form>
    </div>
  )
}

const FEATURES = [
  {
    title: 'Multi-tenancy',
    body: 'Every organisation’s data is isolated server-side. Sign in as a Globex user and Acme’s tickets return 404 — the other org is never even confirmed to exist.',
  },
  {
    title: 'Tickets & SLA',
    body: 'Tickets move through a strict state machine (open → in progress → waiting → resolved → closed). SLAs use business hours, warn at 80%, and escalate on breach.',
  },
  {
    title: 'Roles & audit',
    body: 'Admin, manager, agent and viewer roles, enforced on the server. Every change lands in an audit trail with before/after values.',
  },
  {
    title: 'Dashboard & search',
    body: 'Open, overdue and escalated counts, average response/resolution times and workload per agent. Filter, sort, paginate and export to CSV.',
  },
]

const DEMO_LOGINS = [
  ['manager@acme.demo', 'manager', 'Acme Corp'],
  ['admin@acme.demo', 'admin', 'Acme Corp'],
  ['agent@acme.demo', 'agent (billing, technical)', 'Acme Corp'],
  ['viewer@acme.demo', 'viewer (read-only)', 'Acme Corp'],
  ['admin@globex.demo', 'admin', 'Globex Ltd'],
]

function Landing({ onLogin, onSignIn }) {
  const [busy, setBusy] = useState(false)
  const [error, setError] = useState('')
  const launch = async () => {
    if (busy) return
    setError('')
    setBusy(true)
    try {
      const user = await login('manager@acme.demo', 'demo1234')
      onLogin(user)
    } catch (err) {
      setError(
        String(err.message || '').includes('Failed to fetch')
          ? 'The demo server is waking up (free hosting sleeps when idle). Please wait a few seconds and try again.'
          : err.message,
      )
    } finally {
      setBusy(false)
    }
  }
  return (
    <div className="landing">
      <header className="landing-nav">
        <strong>OpsBridge</strong>
        <span>
          <a href="https://github.com/alfrid420/opsbridge">GitHub</a>
          {' · '}
          <a href="https://opsbridge-api-ad4b.onrender.com/docs">API docs</a>
        </span>
      </header>
      <section className="landing-hero">
        <h1>OpsBridge</h1>
        <p>One workspace for support, customers and operations. Multi-tenant CRM, support tickets with SLA tracking, role-based access and a full audit trail — built with FastAPI and React.</p>
        <div className="landing-actions">
          <button onClick={launch} disabled={busy}>{busy ? 'Opening demo…' : 'Launch live demo'}</button>
          <button className="button-secondary" onClick={onSignIn}>Sign in</button>
        </div>
        {error && <p className="error">{error}</p>}
        <p className="muted small">The demo opens as Mohan Manager at Acme Corp. The free demo server can take up to a minute to wake on the first click.</p>
      </section>
      <section className="features">
        {FEATURES.map((f) => (
          <div className="feature" key={f.title}>
            <h3>{f.title}</h3>
            <p>{f.body}</p>
          </div>
        ))}
      </section>
      <section className="card">
        <h3>Try it as any role</h3>
        <p className="muted">Two demo organisations (Acme Corp and Globex Ltd), 9 users, 7 tickets. Password for every demo account is <strong>demo1234</strong>.</p>
        <table>
          <thead><tr><th>Login</th><th>Role</th><th>Organisation</th></tr></thead>
          <tbody>
            {DEMO_LOGINS.map(([email, role, org]) => (
              <tr key={email}><td>{email}</td><td>{role}</td><td>{org}</td></tr>
            ))}
          </tbody>
        </table>
      </section>
      <section className="card">
        <h3>Built with</h3>
        <p className="muted">FastAPI + React (Vite) · SQLite, Postgres via DATABASE_URL · 43 pytest tests, CI on GitHub Actions · Deployed on Render (API) and Vercel (frontend).</p>
        <p className="muted small">Demo data is public seed data — never real customer data.</p>
      </section>
    </div>
  )
}

function Dashboard({ refreshKey }) {
  const [data, setData] = useState(null)
  const [error, setError] = useState('')
  useEffect(() => {
    api('/api/dashboard').then(setData).catch((e) => setError(e.message))
  }, [refreshKey])
  if (error) return <p className="error">{error}</p>
  if (!data) return <p>Loading…</p>
  return (
    <div>
      <div className="kpis">
        <div className="kpi"><span>{data.open_tickets}</span>Open tickets</div>
        <div className="kpi"><span>{data.overdue_tickets}</span>Overdue (SLA breached)</div>
        <div className="kpi"><span>{data.escalated_tickets}</span>Escalated</div>
        <div className="kpi"><span>{data.avg_first_response_minutes ?? '—'}</span>Avg first response (min)</div>
        <div className="kpi"><span>{data.avg_resolution_minutes ?? '—'}</span>Avg resolution (min)</div>
      </div>
      <h3>Workload by team member</h3>
      {data.workload.length === 0 ? (
        <p className="muted">No open tickets assigned.</p>
      ) : (
        <ul className="list">
          {data.workload.map((w) => (
            <li key={w.name}>{w.name} — {w.open_tickets} open</li>
          ))}
        </ul>
      )}
    </div>
  )
}

function TicketList({ onOpen, refreshKey }) {
  const [tickets, setTickets] = useState([])
  const [status, setStatus] = useState('')
  const [q, setQ] = useState('')
  const [error, setError] = useState('')
  const load = () => {
    const params = new URLSearchParams()
    if (status) params.set('status', status)
    if (q) params.set('q', q)
    api(`/api/tickets?${params}`).then(setTickets).catch((e) => setError(e.message))
  }
  useEffect(load, [status, refreshKey])
  return (
    <div>
      <div className="toolbar">
        <select value={status} onChange={(e) => setStatus(e.target.value)}>
          <option value="">All statuses</option>
          {STATUSES.map((s) => <option key={s} value={s}>{s}</option>)}
        </select>
        <input placeholder="Search tickets…" value={q} onChange={(e) => setQ(e.target.value)} />
        <button onClick={load}>Search</button>
        <button onClick={async () => {
          const token = localStorage.getItem('opsbridge_token')
          const res = await fetch(`${API_URL}/api/tickets/export/csv`, {
            headers: { Authorization: `Bearer ${token}` },
          })
          const blob = await res.blob()
          const url = URL.createObjectURL(blob)
          const a = document.createElement('a')
          a.href = url; a.download = 'tickets.csv'; a.click()
          URL.revokeObjectURL(url)
        }}>Export CSV</button>
      </div>
      {error && <p className="error">{error}</p>}
      <table>
        <thead><tr><th>ID</th><th>Title</th><th>Status</th><th>Priority</th><th>SLA</th><th>Assignee</th></tr></thead>
        <tbody>
          {tickets.map((t) => (
            <tr key={t.id} onClick={() => onOpen(t.id)} className="clickable">
              <td>#{t.id}</td><td>{t.title}</td><td>{t.status}</td>
              <td>{t.priority}</td><td>{t.sla_status}{t.escalated ? ' (escalated)' : ''}</td>
              <td>{t.assignee_id ?? '—'}</td>
            </tr>
          ))}
        </tbody>
      </table>
      {tickets.length === 0 && <p className="muted">No tickets match.</p>}
    </div>
  )
}

function NewTicket({ customers, onCreated }) {
  const [title, setTitle] = useState('')
  const [description, setDescription] = useState('')
  const [customerId, setCustomerId] = useState('')
  const [category, setCategory] = useState('general')
  const [priority, setPriority] = useState('medium')
  const [error, setError] = useState('')
  const submit = async (e) => {
    e.preventDefault()
    setError('')
    try {
      await api('/api/tickets', { method: 'POST', body: {
        customer_id: Number(customerId), title, description, category, priority,
      } })
      onCreated()
    } catch (err) {
      setError(err.message)
    }
  }
  return (
    <form className="card" onSubmit={submit}>
      <h3>New ticket</h3>
      <label>Customer
        <select value={customerId} onChange={(e) => setCustomerId(e.target.value)}>
          <option value="">Select a customer…</option>
          {customers.map((c) => <option key={c.id} value={c.id}>{c.name} ({c.company})</option>)}
        </select>
      </label>
      <label>Title<input value={title} onChange={(e) => setTitle(e.target.value)} /></label>
      <label>Description<textarea value={description} onChange={(e) => setDescription(e.target.value)} /></label>
      <label>Category<input value={category} onChange={(e) => setCategory(e.target.value)} /></label>
      <label>Priority
        <select value={priority} onChange={(e) => setPriority(e.target.value)}>
          {PRIORITIES.map((p) => <option key={p} value={p}>{p}</option>)}
        </select>
      </label>
      {error && <p className="error">{error}</p>}
      <button type="submit">Create ticket</button>
    </form>
  )
}

function TicketDetail({ id, onBack, onChanged }) {
  const [ticket, setTicket] = useState(null)
  const [comments, setComments] = useState([])
  const [history, setHistory] = useState([])
  const [newComment, setNewComment] = useState('')
  const [newStatus, setNewStatus] = useState('')
  const [error, setError] = useState('')
  const load = () => {
    api(`/api/tickets/${id}`).then(setTicket).catch((e) => setError(e.message))
    api(`/api/tickets/${id}/comments`).then(setComments).catch(() => {})
    api(`/api/tickets/${id}/history`).then(setHistory).catch(() => {})
  }
  useEffect(load, [id])
  if (error) return <p className="error">{error}</p>
  if (!ticket) return <p>Loading…</p>
  const changeStatus = async () => {
    setError('')
    try {
      await api(`/api/tickets/${id}/status`, { method: 'POST', body: { status: newStatus } })
      onChanged()
      load()
    } catch (err) {
      setError(err.message)
    }
  }
  const addComment = async (e) => {
    e.preventDefault()
    setError('')
    try {
      await api(`/api/tickets/${id}/comments`, { method: 'POST', body: { body: newComment } })
      setNewComment('')
      onChanged()
      load()
    } catch (err) {
      setError(err.message)
    }
  }
  return (
    <div>
      <button onClick={onBack}>← Back to tickets</button>
      <h2>#{ticket.id} — {ticket.title}</h2>
      <p><strong>Status:</strong> {ticket.status} · <strong>Priority:</strong> {ticket.priority} · <strong>Category:</strong> {ticket.category}</p>
      <p><strong>SLA:</strong> {ticket.sla_status}{ticket.escalated ? ' — escalated' : ''}</p>
      <p><strong>Response due:</strong> {ticket.response_due_at || '—'} · <strong>Resolution due:</strong> {ticket.resolution_due_at || '—'}</p>
      <p>{ticket.description}</p>
      <div className="row">
        <select value={newStatus} onChange={(e) => setNewStatus(e.target.value)}>
          <option value="">Change status…</option>
          {STATUSES.filter((s) => s !== ticket.status).map((s) => <option key={s} value={s}>{s}</option>)}
        </select>
        <button onClick={changeStatus} disabled={!newStatus}>Apply</button>
      </div>
      {error && <p className="error">{error}</p>}
      <h3>Comments</h3>
      <ul className="list">
        {comments.map((c) => <li key={c.id}><strong>#{c.author_id}:</strong> {c.body}</li>)}
      </ul>
      <form onSubmit={addComment} className="row">
        <input value={newComment} onChange={(e) => setNewComment(e.target.value)} placeholder="Add a comment…" />
        <button type="submit">Comment</button>
      </form>
      <h3>History</h3>
      <ul className="list">
        {history.map((h) => (
          <li key={h.id}>{h.created_at} — {h.action}: {h.old_value} → {h.new_value} {h.note && `(${h.note})`}</li>
        ))}
      </ul>
    </div>
  )
}

function Customers() {
  const [customers, setCustomers] = useState([])
  const [name, setName] = useState('')
  const [company, setCompany] = useState('')
  const [email, setEmail] = useState('')
  const [error, setError] = useState('')
  const load = () => api('/api/customers').then(setCustomers).catch((e) => setError(e.message))
  useEffect(load, [])
  const submit = async (e) => {
    e.preventDefault()
    setError('')
    try {
      await api('/api/customers', { method: 'POST', body: { name, company, email } })
      setName(''); setCompany(''); setEmail('')
      load()
    } catch (err) {
      setError(err.message)
    }
  }
  return (
    <div>
      <h3>Customers</h3>
      <ul className="list">
        {customers.map((c) => <li key={c.id}>{c.name} — {c.company} ({c.email})</li>)}
      </ul>
      <form className="card" onSubmit={submit}>
        <h3>Add customer</h3>
        <label>Name<input value={name} onChange={(e) => setName(e.target.value)} /></label>
        <label>Company<input value={company} onChange={(e) => setCompany(e.target.value)} /></label>
        <label>Email<input value={email} onChange={(e) => setEmail(e.target.value)} /></label>
        {error && <p className="error">{error}</p>}
        <button type="submit">Add customer</button>
      </form>
    </div>
  )
}

export default function App() {
  const [user, setUser] = useState(currentUser())
  const [view, setView] = useState('dashboard')
  const [openTicketId, setOpenTicketId] = useState(null)
  const [refreshKey, setRefreshKey] = useState(0)
  const [customers, setCustomers] = useState([])
  const [notifs, setNotifs] = useState([])
  const [showLogin, setShowLogin] = useState(false)

  useEffect(() => {
    if (user) {
      api('/api/customers?limit=100').then(setCustomers).catch(() => {})
      api('/api/notifications?unread_only=true').then(setNotifs).catch(() => {})
    }
  }, [user, refreshKey])

  if (!user) {
    if (showLogin) return <LoginForm onLogin={setUser} onBack={() => setShowLogin(false)} />
    return <Landing onLogin={setUser} onSignIn={() => setShowLogin(true)} />
  }
  const bump = () => setRefreshKey((k) => k + 1)

  return (
    <div className="app">
      <header>
        <strong>OpsBridge</strong>
        <nav>
          <button onClick={() => { setView('dashboard'); setOpenTicketId(null) }}>Dashboard</button>
          <button onClick={() => { setView('tickets'); setOpenTicketId(null) }}>Tickets</button>
          <button onClick={() => { setView('customers'); setOpenTicketId(null) }}>Customers</button>
        </nav>
        <span className="muted">{user.full_name} ({user.role}) {notifs.length > 0 && `· ${notifs.length} unread`}</span>
        <button onClick={() => { logout(); setUser(null); setShowLogin(false) }}>Sign out</button>
      </header>
      <main>
        {view === 'dashboard' && <Dashboard refreshKey={refreshKey} />}
        {view === 'tickets' && !openTicketId && (
          <>
            <TicketList onOpen={setOpenTicketId} refreshKey={refreshKey} />
            <NewTicket customers={customers} onCreated={bump} />
          </>
        )}
        {view === 'tickets' && openTicketId && (
          <TicketDetail id={openTicketId} onBack={() => setOpenTicketId(null)} onChanged={bump} />
        )}
        {view === 'customers' && <Customers />}
      </main>
    </div>
  )
}
