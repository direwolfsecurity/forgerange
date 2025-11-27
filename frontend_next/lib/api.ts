// frontend_next/lib/api.ts

console.log(">>> API.TS LOADED <<<");

// -----------------------------------------------------------------------------
// Base URL for FastAPI backend
// -----------------------------------------------------------------------------
const API_BASE =
  process.env.NEXT_PUBLIC_API_BASE_URL ?? "http://192.168.100.202:8000";

// -----------------------------------------------------------------------------
// Path Normalizer
//  - Ensure a single leading '/'
//  - Collapse any '//' to '/'
//  - We DO NOT strip trailing slashes so that paths like '/api/team_roles/'
//    still work with current FastAPI routes.
// -----------------------------------------------------------------------------
function normalizePath(path: string): string {
  if (!path.startsWith("/")) {
    path = "/" + path;
  }
  // Collapse any accidental multiple slashes
  path = path.replace(/\/{2,}/g, "/");
  return path;
}

// -----------------------------------------------------------------------------
// Core Fetch Wrapper
//  - Handles cookies
//  - Auto-JSON encoding (unless FormData)
//  - Normalizes errors into clean Error messages
// -----------------------------------------------------------------------------
async function apiFetch(path: string, options: RequestInit = {}) {
  const normalizedPath = normalizePath(path);
  const url = `${API_BASE}${normalizedPath}`;

  console.log("API_BASE =", API_BASE);
  console.log("FETCH:", url, options);

  const isFormData = options.body instanceof FormData;

  let res: Response;
  try {
    res = await fetch(url, {
      ...options,
      credentials: "include", // CRITICAL for cookie-based auth
      headers: {
        ...(isFormData ? {} : { "Content-Type": "application/json" }),
        ...(options.headers || {}),
      },
    });
  } catch (err: any) {
    console.error("Network error calling", url, err);
    throw new Error(`Network error contacting backend: ${err?.message || err}`);
  }

  if (!res.ok) {
    // Try to parse JSON error payload
    let errorText: string | undefined;
    let errorDetail: any = null;

    try {
      errorDetail = await res.json();
    } catch {
      try {
        errorText = await res.text();
      } catch {
        errorText = undefined;
      }
    }

    const detail =
      errorDetail?.detail ||
      errorDetail?.message ||
      errorText ||
      `HTTP ${res.status}`;

    console.error("API error response:", {
      status: res.status,
      url,
      detail,
      raw: errorDetail || errorText,
    });

    if (res.status === 401) {
      throw new Error("unauthorized");
    }

    throw new Error(`API error ${res.status}: ${detail}`);
  }

  // No content
  if (res.status === 204) return null;

  // Try to parse JSON; fall back to text if needed
  const text = await res.text();
  if (!text) return null;

  try {
    return JSON.parse(text);
  } catch {
    return text as any;
  }
}

// -----------------------------------------------------------------------------
// Convenience HTTP helpers
// -----------------------------------------------------------------------------
function get(path: string) {
  return apiFetch(path, { method: "GET" });
}

function post(path: string, data?: any) {
  return apiFetch(path, {
    method: "POST",
    body: data !== undefined ? JSON.stringify(data) : undefined,
  });
}

function put(path: string, data?: any) {
  return apiFetch(path, {
    method: "PUT",
    body: data !== undefined ? JSON.stringify(data) : undefined,
  });
}

function del(path: string) {
  return apiFetch(path, { method: "DELETE" });
}

// -----------------------------------------------------------------------------
// API Endpoints
// -----------------------------------------------------------------------------
export const api = {
  // ---------------------------
  // AUTH  (FROZEN SPEC)
  // ---------------------------
  login: (username: string, password: string) =>
    post("/api/auth/login", { username, password }),

  logout: () => del("/api/auth/logout"),

  me: () => get("/api/auth/me"),

  // ---------------------------
  // ORGANIZATIONS CRUD
  // ---------------------------
  listOrgs: () => get("/api/orgs"),

  createOrg: (data: any) => post("/api/orgs", data),

  updateOrg: (id: string, data: any) => put(`/api/orgs/${id}`, data),

  deleteOrg: (id: string) => del(`/api/orgs/${id}`),

  // ---------------------------
  // TEAMS (FULL CRUD + LOGO)
  // ---------------------------
  listTeams: () => get("/api/teams"),

  createTeam: (data: {
    name: string;
    org_id: string | null;
    color?: string | null;
  }) => post("/api/teams", data),

  updateTeam: (
    id: string,
    data: { name?: string; org_id?: string | null; color?: string | null }
  ) => put(`/api/teams/${id}`, data),

  deleteTeam: (id: string) => del(`/api/teams/${id}`),

  uploadTeamLogo: (id: string, file: File) => {
    const formData = new FormData();
    formData.append("file", file);

    // IMPORTANT: keep this direct apiFetch call for FormData
    return apiFetch(`/api/teams/${id}/logo`, {
      method: "POST",
      body: formData,
    });
  },

  // ---------------------------
  // USERS
  // ---------------------------
  listUsers: () => get("/api/users"),

  getUser: (id: string) => get(`/api/users/${id}`),

  createUser: (data: {
    username: string;
    email?: string | null;
    password: string;
    role: string;
    org_id?: string | null;
    team_id?: string | null;

    // NEW
    avatar_variant?: string | null;
    avatar_color?: string | null;
  }) => post("/api/users", data),

  updateUser: (
    id: string,
    data: {
      username?: string;
      email?: string | null;
      role?: string;
      org_id?: string | null;
      team_id?: string | null;

      // NEW
      avatar_variant?: string | null;
      avatar_color?: string | null;
      platform_roles?: string[] | null;
    }
  ) => put(`/api/users/${id}`, data),

  resetUserPassword: (id: string, password: string) =>
    put(`/api/users/${id}/password`, { password }),

  deleteUser: (id: string) => del(`/api/users/${id}`),

  // ---------------------------------------------------------------------------
  // ⭐ TEAM ROLES (GLOBAL, NOT PER-TEAM)
  //   Backend routes (current):
  //   - GET    /api/team_roles/          -> list
  //   - POST   /api/team_roles/          -> create
  //   - GET    /api/team_roles/{id}      -> detail
  //   - PUT    /api/team_roles/{id}      -> update
  //   - DELETE /api/team_roles/{id}      -> delete
  // ---------------------------------------------------------------------------
  listTeamRoles: () => get("/api/team_roles/"),

  createTeamRole: (data: { name: string; description?: string | null }) =>
    post("/api/team_roles/", data),

  updateTeamRole: (
    roleId: string | number,
    data: { name?: string; description?: string | null }
  ) => put(`/api/team_roles/${roleId}`, data),

  deleteTeamRole: (roleId: string | number) =>
    del(`/api/team_roles/${roleId}`),

  // ---------------------------------------------------------------------------
  // ⭐ TEAM MEMBERSHIP (CRUD)
  //   Backend routes (via team_members router mounted at prefix="/api"):
  //   - GET    /api/teams/{team_id}/members
  //   - POST   /api/teams/{team_id}/members
  //   - PUT    /api/teams/{team_id}/members/{member_id}
  //   - DELETE /api/teams/{team_id}/members/{member_id}
  // ---------------------------------------------------------------------------

  listTeamMembers: (teamId: string) =>
    get(`/api/teams/${teamId}/members`),

  addTeamMember: (
    teamId: string,
    data: { user_id: string; team_role_id?: number | null }
  ) =>
    post(`/api/teams/${teamId}/members`, data),

  updateTeamMember: (
    teamId: string,
    memberId: number | string,
    data: { team_role_id?: number | null }
  ) =>
    put(`/api/teams/${teamId}/members/${String(memberId)}`, data),

  deleteTeamMember: (teamId: string, memberId: number | string) =>
    del(`/api/teams/${teamId}/members/${String(memberId)}`),
};
