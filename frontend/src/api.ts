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

const API_BASE = import.meta.env.VITE_API_BASE ?? "";

async function request<T>(path: string, options: RequestInit = {}, token?: string | null): Promise<T> {
  const headers = new Headers(options.headers);
  if (token) headers.set("Authorization", `Bearer ${token}`);
  if (!headers.has("Content-Type")) headers.set("Content-Type", "application/json");
  const resp = await fetch(`${API_BASE}${path}`, { ...options, headers });
  if (resp.status === 204) return undefined as T;
  const data = await resp.json().catch(() => ({}));
  if (!resp.ok) throw new Error(data.detail || `Request failed (${resp.status})`);
  return data as T;
}

export const api = {
  register: (email: string, full_name: string, password: string) =>
    request<{ access_token: string; user: User }>("/api/auth/register", {
      method: "POST",
      body: JSON.stringify({ email, full_name, password }),
    }),

  login: (email: string, password: string) =>
    request<{ access_token: string; user: User }>("/api/auth/login", {
      method: "POST",
      body: JSON.stringify({ email, password }),
    }),

  me: (token: string) => request<User>("/api/auth/me", {}, token),
  listOrgs: (token: string) => request<Org[]>("/api/orgs", {}, token),
  seedSprint: (token: string, orgId: number) =>
    request<{ created: number }>(`/api/orgs/${orgId}/seed`, { method: "POST" }, token),

  listMembers: (token: string, orgId: number) => request<Member[]>(`/api/orgs/${orgId}/members`, {}, token),
  inviteMember: (token: string, orgId: number, email: string, role: string) =>
    request<Member>(`/api/orgs/${orgId}/members`, { method: "POST", body: JSON.stringify({ email, role }) }, token),

  listTasks: (token: string, orgId: number, q = "", priority = "") => {
    const params = new URLSearchParams();
    if (q) params.set("q", q);
    if (priority) params.set("priority", priority);
    const qs = params.toString();
    return request<TaskItem[]>(`/api/orgs/${orgId}/tasks${qs ? `?${qs}` : ""}`, {}, token);
  },

  createTask: (
    token: string,
    orgId: number,
    payload: {
      title: string;
      description: string;
      status: TaskStatus;
      priority: TaskPriority;
      due_date?: string | null;
      assignee_id?: number | null;
    }
  ) => request<TaskItem>(`/api/orgs/${orgId}/tasks`, { method: "POST", body: JSON.stringify(payload) }, token),

  updateTask: (token: string, orgId: number, taskId: number, patch: Partial<TaskItem>) =>
    request<TaskItem>(`/api/orgs/${orgId}/tasks/${taskId}`, { method: "PATCH", body: JSON.stringify(patch) }, token),

  deleteTask: (token: string, orgId: number, taskId: number) =>
    request<void>(`/api/orgs/${orgId}/tasks/${taskId}`, { method: "DELETE" }, token),

  listComments: (token: string, orgId: number, taskId: number) =>
    request<CommentItem[]>(`/api/orgs/${orgId}/tasks/${taskId}/comments`, {}, token),

  addComment: (token: string, orgId: number, taskId: number, body: string) =>
    request<CommentItem>(`/api/orgs/${orgId}/tasks/${taskId}/comments`, { method: "POST", body: JSON.stringify({ body }) }, token),

  listNotifications: (token: string, orgId: number) =>
    request<NotificationItem[]>(`/api/orgs/${orgId}/notifications`, {}, token),

  markRead: (token: string, orgId: number, notifId: number) =>
    request<NotificationItem>(`/api/orgs/${orgId}/notifications/${notifId}/read`, { method: "POST" }, token),

  listActivity: (token: string, orgId: number) => request<ActivityItem[]>(`/api/orgs/${orgId}/activity`, {}, token),
  getAnalytics: (token: string, orgId: number) => request<OrgAnalytics>(`/api/orgs/${orgId}/analytics`, {}, token),
  getCalendar: (token: string, orgId: number) => request<{ days: CalendarDay[] }>(`/api/orgs/${orgId}/calendar`, {}, token),
};
