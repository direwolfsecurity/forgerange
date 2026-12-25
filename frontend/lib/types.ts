// =====================================================
// Shared Frontend Types (aligned EXACTLY with backend)
// =====================================================

// -------------------------
// ORGANIZATIONS
// -------------------------
export interface Organization {
  id: string;
  name: string;
  description?: string | null;
  created_at: string;
  is_active: boolean;
}

// -------------------------
// TEAMS
// -------------------------
export interface Team {
  id: string;
  name: string;
  org_id: string;
  color?: string | null;
  logo_url?: string | null;
  created_at?: string;
}

// -------------------------
// USERS
// -------------------------
export interface User {
  id: string;
  username: string;
  email: string | null;
  role: string;
  org_id: string;
  teams?: { id: string; name: string }[];

  // Optional visual fields
  avatar_variant?: "hexcell" | "packetstorm" | null;
  avatar_color?: string | null;
  avatar_url?: string | null;
}

// -------------------------
// TEAM ROLES
// Backend uses INTEGER IDs
// -------------------------
export interface TeamRole {
  id: number;                     // FIXED
  name: string;
  description?: string | null;
  created_at: string;
}

// -------------------------
// TEAM MEMBERS
// Backend uses integer team_role_id
// -------------------------
export interface TeamMember {
  id: string;
  team_id: string;
  user_id: string;

  team_role_id?: number | null;   // FIXED
  user: User;
  team_role?: TeamRole | null;
  other_teams?: string[];
}

// -------------------------
// PROXMOX NODES
// -------------------------
export interface ProxmoxNode {
  id: string;
  name: string | null;
  ip_address: string;
  api_url: string;
  username: string;
  created_at: string;
  status?: string | null;
  last_checked?: string | null;
  // Pinned TLS certificate (SHA-256). Null: connections are not verified.
  tls_fingerprint?: string | null;
  max_concurrent_sessions: number;
  // What the server is for (migration 027)
  role: "practice" | "infrastructure" | "red" | "blue";
  // Practice labs (migration 025)
  practice_labs: boolean;
  practice_pool: string;
  practice_bridge_first: number;
  practice_bridge_count: number;
  practice_max_labs: number;
  practice_max_starting: number;
}

// -------------------------
// API ERROR SHAPE
// -------------------------
export interface ApiError {
  detail: string;
}
