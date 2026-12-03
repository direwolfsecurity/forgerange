// lib/api/classes.ts
//
// Classes (/api/classes): school -> class -> team -> player.
// Types mirror app/schemas/classes.py.

import { del, get, post, put } from "./client";

export type ClassWhen = "upcoming" | "current" | "past" | "undated";

export interface ClassPerson {
  id: string;
  username: string;
  role: string;
  avatar_url: string | null;
}

export interface SchoolClass {
  id: string;
  org_id: string;
  name: string;
  start_date: string | null;
  end_date: string | null;
  notes: string;
  created_at: string;
  when: ClassWhen;
  instructors: string[];
  student_count: number;
  team_count: number;
  can_manage: boolean;
}

export interface SchoolClassDetail extends SchoolClass {
  instructor_people: ClassPerson[];
  students: ClassPerson[];
  teams: { id: string; name: string }[];
}

export interface ClassCandidates {
  people: ClassPerson[];
  teams: { id: string; name: string; class_id: string | null; class_name: string | null }[];
}

export interface ClassInput {
  name: string;
  start_date: string | null;
  end_date: string | null;
  notes: string;
  org_id?: string | null;
}

export interface MyClass {
  id: string;
  name: string;
  start_date: string | null;
  end_date: string | null;
  when: ClassWhen;
  my_role: "student" | "instructor";
  instructors: string[];
}

export const classesApi = {
  listClasses: () => get<SchoolClass[]>("/api/classes"),
  getClass: (id: string) => get<SchoolClassDetail>(`/api/classes/${id}`),
  createClass: (body: ClassInput) => post<ClassInput, SchoolClassDetail>("/api/classes", body),
  updateClass: (id: string, body: Partial<ClassInput>) =>
    put<Partial<ClassInput>, SchoolClassDetail>(`/api/classes/${id}`, body),
  deleteClass: (id: string) => del<null>(`/api/classes/${id}`),
  getClassCandidates: (id: string) => get<ClassCandidates>(`/api/classes/${id}/candidates`),
  setClassMembers: (id: string, students: string[], instructors: string[]) =>
    put<{ students: string[]; instructors: string[] }, SchoolClassDetail>(
      `/api/classes/${id}/members`,
      { students, instructors }
    ),
  setClassTeams: (id: string, team_ids: string[]) =>
    put<{ team_ids: string[] }, SchoolClassDetail>(`/api/classes/${id}/teams`, { team_ids }),
  listMyClasses: () => get<MyClass[]>("/api/me/classes"),
};

export const WHEN_LABEL: Record<ClassWhen, string> = {
  current: "Now",
  upcoming: "Upcoming",
  past: "Ended",
  undated: "No dates",
};

export function classDates(c: { start_date: string | null; end_date: string | null }): string {
  const fmt = (d: string) =>
    new Date(`${d}T00:00:00`).toLocaleDateString([], { month: "short", day: "numeric", year: "numeric" });
  if (c.start_date && c.end_date) return `${fmt(c.start_date)} – ${fmt(c.end_date)}`;
  if (c.start_date) return `From ${fmt(c.start_date)}`;
  if (c.end_date) return `Until ${fmt(c.end_date)}`;
  return "—";
}
