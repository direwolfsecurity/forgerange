// lib/api/users.ts
import { get, post, put, del } from "./client";
import type { User } from "../types";

export interface CreateUser {
  username: string;
  password: string;
  role: string;
  org_id: string | null;   // ALWAYS required; may be null
}

export interface UpdateUser {
  username?: string;
  password?: string;
  role?: string;
  org_id?: string | null;  // ← FIXED: backend allows null
}

export const usersApi = {
  listUsers: () => get<User[]>("/api/users"),

  getUser: (id: string) =>
    get<User>(`/api/users/${id}`),

  createUser: (data: CreateUser) =>
    post<CreateUser, User>("/api/users", data),

  updateUser: (id: string, data: UpdateUser) =>
    put<UpdateUser, User>(`/api/users/${id}`, data),

  deleteUser: (id: string) =>
    del<void>(`/api/users/${id}`),

  resetUserPassword: (id: string, password: string) =>
    post(`/api/users/${id}/reset-password`, { password }),
};
