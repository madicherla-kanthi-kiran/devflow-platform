import React, { useEffect, useState } from "react";
import { api } from "./api";
import type {
  ActivityItem,
  CalendarDay,
  CommentItem,
  Member,
  NotificationItem,
  Org,
  OrgAnalytics,
  TaskItem,
  TaskPriority,
  TaskStatus,
  User,
} from "./types";

type TabId = "board" | "calendar" | "activity" | "analytics";

const COLUMNS: Array<{ id: TaskStatus; label: string }> = [
  { id: "backlog", label: "Backlog" },
  { id: "todo", label: "To Do" },
  { id: "in_progress", label: "In Progress" },
  { id: "in_review", label: "In Review" },
  { id: "done", label: "Done" },
];

export function App() {
  const [theme, setTheme] = useState<"dark" | "light">(() => {
    try {
      return localStorage.getItem("devflow_theme") === "light" ? "light" : "dark";
    } catch {
      return "dark";
    }
  });
  const [token, setToken] = useState<string | null>(() => localStorage.getItem("devflow_token"));
  const [user, setUser] = useState<User | null>(null);
  const [authMode, setAuthMode] = useState<"login" | "register">("login");
  const [email, setEmail] = useState("");
  const [fullName, setFullName] = useState("");
  const [password, setPassword] = useState("");

  const [orgs, setOrgs] = useState<Org[]>([]);
  const [activeOrgId, setActiveOrgId] = useState<number | null>(null);
  const [tab, setTab] = useState<TabId>("board");
  const [tasks, setTasks] = useState<TaskItem[]>([]);
  const [members, setMembers] = useState<Member[]>([]);
  const [notifications, setNotifications] = useState<NotificationItem[]>([]);
  const [activity, setActivity] = useState<ActivityItem[]>([]);
  const [analytics, setAnalytics] = useState<OrgAnalytics | null>(null);
  const [calendarDays, setCalendarDays] = useState<CalendarDay[]>([]);

  const [wsState, setWsState] = useState<"disconnected" | "connected" | "reconnecting">("disconnected");
  const [onlineUsers, setOnlineUsers] = useState<Array<{ user_id: number; user_name: string }>>([]);

  // Filters & creation
  const [searchQ, setSearchQ] = useState("");
  const [priorityFilter, setPriorityFilter] = useState("");
  const [newTitle, setNewTitle] = useState("");
  const [newPriority, setNewPriority] = useState<TaskPriority>("medium");
  const [newDue, setNewDue] = useState("2026-12-22");
  const [dragTaskId, setDragTaskId] = useState<number | null>(null);

  // Modal state
  const [selectedTask, setSelectedTask] = useState<TaskItem | null>(null);
  const [comments, setComments] = useState<CommentItem[]>([]);
  const [commentBody, setCommentBody] = useState("");
  const [newSubtaskTitle, setNewSubtaskTitle] = useState("");
  const [cmdOpen, setCmdOpen] = useState(false);
  const [cmdFilter, setCmdFilter] = useState("");
  const [error, setError] = useState<string | null>(null);

  useEffect(() => {
    const onKey = (e: KeyboardEvent) => {
      if ((e.ctrlKey || e.metaKey) && e.key.toLowerCase() === "k") {
        e.preventDefault();
        setCmdOpen((v) => !v);
      }
    };
    window.addEventListener("keydown", onKey);
    return () => window.removeEventListener("keydown", onKey);
  }, []);

  useEffect(() => {
    document.documentElement.dataset.theme = theme;
    try {
      localStorage.setItem("devflow_theme", theme);
    } catch {
      // Ignore storage failures
    }
  }, [theme]);

  useEffect(() => {
    if (!token) return;
    let cancelled = false;
    (async () => {
      try {
        const [me, orgList] = await Promise.all([api.me(token), api.listOrgs(token)]);
        if (cancelled) return;
        setUser(me);
        setOrgs(orgList);
        if (orgList.length > 0) {
          setActiveOrgId((prev) => (prev && orgList.some((o) => o.id === prev) ? prev : orgList[0].id));
        }
      } catch {
        if (!cancelled) {
          localStorage.removeItem("devflow_token");
          setToken(null);
          setUser(null);
        }
      }
    })();
    return () => {
      cancelled = true;
    };
  }, [token]);

  async function refreshOrgData() {
    if (!token || !activeOrgId) return;
    const [tList, mList, nList, aList, anData, calData] = await Promise.all([
      api.listTasks(token, activeOrgId, searchQ, priorityFilter),
      api.listMembers(token, activeOrgId),
      api.listNotifications(token, activeOrgId),
      api.listActivity(token, activeOrgId),
      api.getAnalytics(token, activeOrgId),
      api.getCalendar(token, activeOrgId),
    ]);
    setTasks(tList);
    setMembers(mList);
    setNotifications(nList);
    setActivity(aList);
    setAnalytics(anData);
    setCalendarDays(calData.days);
  }

  useEffect(() => {
    if (!token || !activeOrgId) return;
    void refreshOrgData();
  }, [token, activeOrgId, searchQ, priorityFilter]);

  useEffect(() => {
    if (!token || !activeOrgId) return;
    const proto = window.location.protocol === "https:" ? "wss:" : "ws:";
    const wsUrl = `${proto}//${window.location.host}/ws/orgs/${activeOrgId}?token=${encodeURIComponent(token)}`;
    let ws: WebSocket | null = null;
    let timer: number | undefined;
    let disposed = false;

    const connect = () => {
      if (disposed) return;
      ws = new WebSocket(wsUrl);
      ws.onopen = () => setWsState("connected");
      ws.onclose = () => {
        if (disposed) return;
        setWsState("reconnecting");
        timer = window.setTimeout(connect, 2000);
      };
      ws.onmessage = (evt) => {
        try {
          const msg = JSON.parse(evt.data);
          if (msg.type === "presence_update" && Array.isArray(msg.online_users)) {
            setOnlineUsers(msg.online_users);
          } else if (
            msg.type === "task_created" ||
            msg.type === "task_updated" ||
            msg.type === "task_moved" ||
            msg.type === "task_deleted" ||
            msg.type === "comment_added"
          ) {
            void refreshOrgData();
          }
        } catch {
          // Ignore malformed WS frame
        }
      };
    };
    connect();
    return () => {
      disposed = true;
      if (timer) window.clearTimeout(timer);
      ws?.close();
    };
  }, [token, activeOrgId]);

  async function handleAuth(e: React.FormEvent) {
    e.preventDefault();
    setError(null);
    try {
      const res =
        authMode === "register"
          ? await api.register(email, fullName, password)
          : await api.login(email, password);
      localStorage.setItem("devflow_token", res.access_token);
      setToken(res.access_token);
      setUser(res.user);
    } catch (err) {
      setError(err instanceof Error ? err.message : "Authentication failed");
    }
  }

  async function handleCreateTask(e: React.FormEvent) {
    e.preventDefault();
    if (!token || !activeOrgId || !newTitle.trim()) return;
    setError(null);
    try {
      await api.createTask(token, activeOrgId, {
        title: newTitle.trim(),
        description: "",
        status: "todo",
        priority: newPriority,
        due_date: newDue || null,
        assignee_id: user?.id ?? null,
      });
      setNewTitle("");
      await refreshOrgData();
    } catch (err) {
      setError(err instanceof Error ? err.message : "Failed creating task");
    }
  }

  async function moveTask(taskId: number, status: TaskStatus) {
    if (!token || !activeOrgId) return;
    try {
      await api.updateTask(token, activeOrgId, taskId, { status });
      await refreshOrgData();
    } catch (err) {
      setError(err instanceof Error ? err.message : "Failed moving task");
    }
  }

  async function openTaskModal(task: TaskItem) {
    setSelectedTask(task);
    if (token && activeOrgId) {
      const list = await api.listComments(token, activeOrgId, task.id);
      setComments(list);
    }
  }

  async function submitComment(e: React.FormEvent) {
    e.preventDefault();
    if (!token || !activeOrgId || !selectedTask || !commentBody.trim()) return;
    const added = await api.addComment(token, activeOrgId, selectedTask.id, commentBody.trim());
    setComments((prev) => [...prev, added]);
    setCommentBody("");
    await refreshOrgData();
  }

  if (!token || !user) {
    return (
      <div className="auth-shell">
        <div className="auth-card">
          <span className="badge">DEVFLOW PLATFORM</span>
          <h2>{authMode === "login" ? "Sign in to DevFlow" : "Create Engineering Org"}</h2>
          <p className="muted">Real-time WebSocket Kanban, RBAC, Comments, Calendar & Sprint Analytics.</p>
          {error && <div className="error-banner">{error}</div>}
          <form onSubmit={handleAuth}>
            {authMode === "register" && (
              <div className="field">
                <label htmlFor="name">Full Name</label>
                <input id="name" className="input" value={fullName} onChange={(e) => setFullName(e.target.value)} required />
              </div>
            )}
            <div className="field">
              <label htmlFor="email">Email</label>
              <input id="email" type="email" className="input" value={email} onChange={(e) => setEmail(e.target.value)} required />
            </div>
            <div className="field">
              <label htmlFor="pw">Password</label>
              <input id="pw" type="password" className="input" value={password} onChange={(e) => setPassword(e.target.value)} required />
            </div>
            <div className="row-gap">
              <button type="submit" className="btn primary">
                {authMode === "login" ? "Sign In" : "Register"}
              </button>
              <button type="button" className="btn" onClick={() => setAuthMode((m) => (m === "login" ? "register" : "login"))}>
                {authMode === "login" ? "Create Org Account" : "Sign In"}
              </button>
            </div>
          </form>
        </div>
      </div>
    );
  }

  const unreadCount = notifications.filter((n) => !n.is_read).length;

  return (
    <div>
      <header className="topbar">
        <div className="row-gap">
          <span className="badge">DEVFLOW</span>
          <select
            className="select"
            value={activeOrgId ?? ""}
            onChange={(e) => setActiveOrgId(Number(e.target.value))}
          >
            {orgs.map((o) => (
              <option key={o.id} value={o.id}>
                {o.name} ({o.role})
              </option>
            ))}
          </select>
          {(["board", "calendar", "activity", "analytics"] as TabId[]).map((id) => (
            <button key={id} type="button" className={`tab-btn ${tab === id ? "active" : ""}`} onClick={() => setTab(id)}>
              {id === "board"
                ? `Kanban (${tasks.length})`
                : id === "calendar"
                ? "Calendar"
                : id === "activity"
                ? `Feed (${unreadCount} new)`
                : "Analytics"}
            </button>
          ))}
        </div>
        <div className="row-gap">
          <span className={`badge ${wsState === "connected" ? "ok" : "warn"}`}>
            WS: {wsState} ({onlineUsers.length} online)
          </span>
          <button
            type="button"
            className="btn"
            onClick={async () => {
              if (!token || !activeOrgId) return;
              await api.seedSprint(token, activeOrgId);
              await refreshOrgData();
            }}
          >
            Seed Sprint
          </button>
          <button type="button" className="btn" onClick={() => setCmdOpen(true)}>
            Search (Ctrl+K)
          </button>
          <button type="button" className="btn" onClick={() => setTheme((t) => (t === "dark" ? "light" : "dark"))}>
            {theme === "dark" ? "Light" : "Dark"}
          </button>
          <button
            type="button"
            className="btn"
            onClick={() => {
              localStorage.removeItem("devflow_token");
              setToken(null);
              setUser(null);
            }}
          >
            Sign Out
          </button>
        </div>
      </header>

      <main className="main-content">
        {error && <div className="error-banner">{error}</div>}

        {tab === "board" && (
          <>
            <section className="panel" style={{ marginBottom: 16 }}>
              <div className="row-gap" style={{ justifyContent: "space-between" }}>
                <form onSubmit={handleCreateTask} className="row-gap">
                  <input
                    className="input"
                    placeholder="New task title..."
                    value={newTitle}
                    onChange={(e) => setNewTitle(e.target.value)}
                    required
                  />
                  <select className="select" value={newPriority} onChange={(e) => setNewPriority(e.target.value as TaskPriority)}>
                    <option value="low">low</option>
                    <option value="medium">medium</option>
                    <option value="high">high</option>
                    <option value="critical">critical</option>
                  </select>
                  <input type="date" className="input" value={newDue} onChange={(e) => setNewDue(e.target.value)} />
                  <button type="submit" className="btn primary">
                    + Add Task
                  </button>
                </form>

                <div className="row-gap">
                  <input
                    className="input"
                    placeholder="Search tasks..."
                    value={searchQ}
                    onChange={(e) => setSearchQ(e.target.value)}
                  />
                  <select className="select" value={priorityFilter} onChange={(e) => setPriorityFilter(e.target.value)}>
                    <option value="">All Priorities</option>
                    <option value="critical">critical</option>
                    <option value="high">high</option>
                    <option value="medium">medium</option>
                    <option value="low">low</option>
                  </select>
                </div>
              </div>
            </section>

            <div className="kanban-board">
              {COLUMNS.map((col) => {
                const colTasks = tasks.filter((t) => t.status === col.id);
                return (
                  <div
                    key={col.id}
                    className="kanban-col"
                    onDragOver={(e) => e.preventDefault()}
                    onDrop={() => {
                      if (dragTaskId !== null) {
                        void moveTask(dragTaskId, col.id);
                        setDragTaskId(null);
                      }
                    }}
                  >
                    <div className="row-gap" style={{ justifyContent: "space-between" }}>
                      <strong>{col.label}</strong>
                      <span className="badge">{colTasks.length}</span>
                    </div>
                    {colTasks.map((task) => (
                      <div
                        key={task.id}
                        className="task-card"
                        draggable
                        onDragStart={() => setDragTaskId(task.id)}
                      >
                        <div className="row-gap" style={{ justifyContent: "space-between" }}>
                          <span className={`badge ${task.priority === "critical" || task.priority === "high" ? "danger" : ""}`}>
                            {task.priority}
                          </span>
                          <span className="muted">{task.due_date ?? "No due"}</span>
                        </div>
                        <div style={{ fontWeight: 600, margin: "8px 0" }}>{task.title}</div>
                        <div className="row-gap" style={{ justifyContent: "space-between" }}>
                          <button type="button" className="btn" onClick={() => openTaskModal(task)}>
                            Details ({task.comment_count})
                          </button>
                          <select
                            aria-label={`Move ${task.title}`}
                            className="select"
                            value={task.status}
                            onChange={(e) => moveTask(task.id, e.target.value as TaskStatus)}
                          >
                            {COLUMNS.map((c) => (
                              <option key={c.id} value={c.id}>
                                {c.label}
                              </option>
                            ))}
                          </select>
                        </div>
                      </div>
                    ))}
                  </div>
                );
              })}
            </div>
          </>
        )}

        {tab === "calendar" && (
          <section className="panel">
            <h3>Scheduled Engineering Deadlines</h3>
            {calendarDays.length === 0 && <p className="muted">No tasks with due dates scheduled.</p>}
            {calendarDays.map((d) => (
              <div key={d.date} className="task-card">
                <strong>{d.date}</strong>
                <div className="row-gap" style={{ marginTop: 8 }}>
                  {d.tasks.map((t) => (
                    <span key={t.id} className="badge">
                      {t.title} [{t.status}]
                    </span>
                  ))}
                </div>
              </div>
            ))}
          </section>
        )}

        {tab === "activity" && (
          <div className="grid-2">
            <section className="panel">
              <h3>Your Notifications</h3>
              {notifications.length === 0 && <p className="muted">No notifications yet.</p>}
              {notifications.map((n) => (
                <div key={n.id} className="task-card">
                  <div>{n.message}</div>
                  {!n.is_read && token && activeOrgId && (
                    <button
                      type="button"
                      className="btn"
                      style={{ marginTop: 6 }}
                      onClick={async () => {
                        await api.markRead(token, activeOrgId, n.id);
                        await refreshOrgData();
                      }}
                    >
                      Mark Read
                    </button>
                  )}
                </div>
              ))}
            </section>
            <section className="panel">
              <h3>Organization Audit Feed & Members ({members.length})</h3>
              {activity.map((ev) => (
                <div key={ev.id} className="task-card">
                  <strong>{ev.actor_name}</strong> · <span className="badge">{ev.action}</span>
                  <div className="muted">{ev.detail}</div>
                </div>
              ))}
            </section>
          </div>
        )}

        {tab === "analytics" && analytics && (
          <div>
            <div className="kpi-grid">
              <div className="kpi-card">
                <div className="kpi-label">Total Tasks</div>
                <div className="kpi-value">{analytics.total_tasks}</div>
              </div>
              <div className="kpi-card">
                <div className="kpi-label">Completed</div>
                <div className="kpi-value">{analytics.done_tasks}</div>
              </div>
              <div className="kpi-card">
                <div className="kpi-label">Completion Rate</div>
                <div className="kpi-value">{analytics.completion_rate_pct}%</div>
              </div>
              <div className="kpi-card">
                <div className="kpi-label">Team Members</div>
                <div className="kpi-value">{analytics.members}</div>
              </div>
            </div>
            <section className="panel">
              <h3>Status Distribution</h3>
              <svg viewBox="0 0 460 170" style={{ width: "100%", maxWidth: 640 }} role="img" aria-label="Kanban status chart">
                {COLUMNS.map((c, idx) => {
                  const val = analytics.by_status[c.id] || 0;
                  const h = Math.min(115, Math.max(8, val * 22));
                  const x = 28 + idx * 84;
                  return (
                    <g key={c.id}>
                      <rect x={x} y={130 - h} width="46" height={h} rx="6" fill="var(--accent)" />
                      <text x={x + 23} y={122 - h} textAnchor="middle" fill="currentColor" fontSize="12">
                        {val}
                      </text>
                      <text x={x + 23} y="152" textAnchor="middle" fill="var(--muted)" fontSize="10">
                        {c.label}
                      </text>
                    </g>
                  );
                })}
              </svg>
            </section>
          </div>
        )}
      </main>

      {selectedTask && (
        <div className="modal-backdrop" onClick={() => setSelectedTask(null)}>
          <div className="modal-card" onClick={(e) => e.stopPropagation()}>
            <div className="row-gap" style={{ justifyContent: "space-between" }}>
              <h3>{selectedTask.title}</h3>
              <button type="button" className="btn" onClick={() => setSelectedTask(null)}>
                Close
              </button>
            </div>
            <p className="muted">
              Status: {selectedTask.status} · Priority: {selectedTask.priority} · Due:{" "}
              {selectedTask.due_date ?? "Unscheduled"}
            </p>
            <h4>Subtasks ({selectedTask.subtasks.filter((s) => s.done).length}/{selectedTask.subtasks.length})</h4>
            {selectedTask.subtasks.map((sub) => (
              <label key={sub.id} className="task-card row-gap" style={{ cursor: "pointer" }}>
                <input
                  type="checkbox"
                  checked={sub.done}
                  onChange={async () => {
                    if (!token || !activeOrgId) return;
                    const updatedSubs = selectedTask.subtasks.map((s) =>
                      s.id === sub.id ? { ...s, done: !s.done } : s
                    );
                    const updated = await api.updateTask(token, activeOrgId, selectedTask.id, {
                      subtasks: updatedSubs,
                    });
                    setSelectedTask(updated);
                    await refreshOrgData();
                  }}
                />
                <span style={{ textDecoration: sub.done ? "line-through" : "none" }}>{sub.title}</span>
              </label>
            ))}
            <form
              onSubmit={async (e) => {
                e.preventDefault();
                if (!token || !activeOrgId || !newSubtaskTitle.trim()) return;
                const updatedSubs = [
                  ...selectedTask.subtasks,
                  { id: `sub-${Date.now()}`, title: newSubtaskTitle.trim(), done: false },
                ];
                const updated = await api.updateTask(token, activeOrgId, selectedTask.id, {
                  subtasks: updatedSubs,
                });
                setSelectedTask(updated);
                setNewSubtaskTitle("");
                await refreshOrgData();
              }}
              className="row-gap"
              style={{ marginTop: 8, marginBottom: 14 }}
            >
              <input
                className="input"
                style={{ flex: 1 }}
                placeholder="Add engineering checklist step..."
                value={newSubtaskTitle}
                onChange={(e) => setNewSubtaskTitle(e.target.value)}
              />
              <button type="submit" className="btn">
                + Step
              </button>
            </form>
            <h4>Comments ({comments.length})</h4>
            {comments.map((c) => (
              <div key={c.id} className="task-card">
                <strong>{c.author_name}</strong>
                <div>{c.body}</div>
              </div>
            ))}
            <form onSubmit={submitComment} className="row-gap" style={{ marginTop: 12 }}>
              <input
                className="input"
                style={{ flex: 1 }}
                placeholder="Write an engineering update..."
                value={commentBody}
                onChange={(e) => setCommentBody(e.target.value)}
                required
              />
              <button type="submit" className="btn primary">
                Post Comment
              </button>
            </form>
          </div>
        </div>
      )}

      {cmdOpen && (
        <div className="modal-backdrop" onClick={() => setCmdOpen(false)}>
          <div className="modal-card" onClick={(e) => e.stopPropagation()}>
            <div className="row-gap" style={{ justifyContent: "space-between", marginBottom: 10 }}>
              <strong>Quick Switcher (Ctrl+K)</strong>
              <button type="button" className="btn" onClick={() => setCmdOpen(false)}>
                Esc
              </button>
            </div>
            <input
              className="input"
              style={{ width: "100%", marginBottom: 10 }}
              autoFocus
              placeholder="Jump to Kanban card..."
              value={cmdFilter}
              onChange={(e) => setCmdFilter(e.target.value)}
            />
            {tasks
              .filter((t) => t.title.toLowerCase().includes(cmdFilter.toLowerCase()))
              .slice(0, 8)
              .map((t) => (
                <button
                  key={t.id}
                  type="button"
                  className="task-card"
                  style={{ width: "100%", textAlign: "left" }}
                  onClick={() => {
                    setCmdOpen(false);
                    setTab("board");
                    void openTaskModal(t);
                  }}
                >
                  <strong>{t.title}</strong> · <span className="badge">{t.status}</span>
                </button>
              ))}
          </div>
        </div>
      )}
    </div>
  );
}
export default App;
