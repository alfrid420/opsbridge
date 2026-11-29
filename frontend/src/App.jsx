import { useEffect, useState } from 'react'
import { api, login, logout, currentUser, API_URL } from './api.js'

const STATUSES = ['open', 'in_progress', 'waiting_customer', 'resolved', 'closed']
const PRIORITIES = ['low', 'medium', 'high', 'urgent']

function LoginForm({ onLogin }) {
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
      </form>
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

  useEffect(() => {
    if (user) {
      api('/api/customers?limit=100').then(setCustomers).catch(() => {})
      api('/api/notifications?unread_only=true').then(setNotifs).catch(() => {})
    }
  }, [user, refreshKey])

  if (!user) return <LoginForm onLogin={setUser} />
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
        <button onClick={() => { logout(); setUser(null) }}>Sign out</button>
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
