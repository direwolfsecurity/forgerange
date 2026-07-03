export type RoleType =
  | "admin"
  | "instructor"
  | "player"
  | "observer"
  | "super_admin";

export interface CurrentUser {
  id: string;
  username: string;
  email: string | null;
  role: RoleType;

  // org scoping
  org_id: string | null;

  // future-proofing (already in your backend model)
  platform_roles?: RoleType[];
}
