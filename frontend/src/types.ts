export type TaskStatus = "backlog" | "todo" | "in_progress" | "in_review" | "done";
export type TaskPriority = "low" | "medium" | "high" | "critical";

export interface User {
  id: number;
  email: string;
  full_name: string;
  is_active: boolean;
  created_at: string;
}

export interface Org {
  id: number;
  name: string;
  slug: string;
  role: string;
  owner_id: number;
  created_at: string;
}

export interface Member {
  user_id: number;
  email: string;
  full_name: string;
  role: string;
  created_at: string;
}

export interface SubtaskItem {
  id: string;
  title: string;
  done: boolean;
}

export interface TaskItem {
  id: number;
  org_id: number;
  creator_id: number | null;
  assignee_id: number | null;
  title: string;
  description: string;
  status: TaskStatus;
  priority: TaskPriority;
  position: number;
  due_date: string | null;
  labels: string[];
  subtasks: SubtaskItem[];
  comment_count: number;
  created_at: string;
  updated_at: string;
}

export interface CommentItem {
  id: number;
  task_id: number;
  author_id: number;
  author_name: string;
  body: string;
  created_at: string;
}

export interface NotificationItem {
  id: number;
  org_id: number;
  user_id: number;
  message: string;
  is_read: boolean;
  created_at: string;
}

export interface ActivityItem {
  id: number;
  org_id: number;
  actor_name: string;
  action: string;
  detail: string;
  created_at: string;
}

export interface OrgAnalytics {
  total_tasks: number;
  done_tasks: number;
  completion_rate_pct: number;
  members: number;
  by_status: Record<string, number>;
  by_priority: Record<string, number>;
}

export interface CalendarDay {
  date: string;
  tasks: Array<{ id: number; title: string; status: string; priority: string }>;
}
