// What a Proxmox server is for (migration 027). Asked when a server is added;
// the node list groups servers by it.

export type NodeRole = "practice" | "infrastructure" | "red" | "blue";

export const NODE_ROLES: { value: NodeRole; label: string; help: string }[] = [
  { value: "practice", label: "Practice", help: "Labs on demand: a student presses Play, a lab is built here." },
  { value: "infrastructure", label: "Grey", help: "The range itself: its own internet (the grey), scoring and control." },
  { value: "red", label: "Red", help: "A server the red side builds and attacks from." },
  { value: "blue", label: "Blue", help: "A team's own server: the blue side builds and defends here." },
];

export const ROLE_LABEL: Record<NodeRole, string> = Object.fromEntries(
  NODE_ROLES.map((r) => [r.value, r.label]),
) as Record<NodeRole, string>;

/** Older rows have no role yet. */
export function roleOf(n: { role?: NodeRole | null; practice_labs: boolean }): NodeRole {
  return n.role ?? (n.practice_labs ? "practice" : "infrastructure");
}

/** The tabs on Admin > Proxmox. White holds the backup server, which is no Proxmox node. */
export type ServerTab = "blue" | "practice" | "grey" | "red" | "white";

export const SERVER_TABS: { id: ServerTab; label: string; dot: string; about: string }[] = [
  { id: "blue", label: "Blue", dot: "bg-blue-500", about: "The teams' own servers, where they build and defend." },
  { id: "practice", label: "Practice", dot: "bg-violet-500", about: "Labs on demand. A student presses Play and the lab is built here." },
  { id: "grey", label: "Grey", dot: "bg-slate-500", about: "The range itself: its own internet (names, certificates, mirror), scoring and control. No team may attack it." },
  { id: "red", label: "Red", dot: "bg-red-500", about: "Where the attackers work from." },
  { id: "white", label: "White", dot: "bg-slate-100", about: "What the instructors run the range with: the backup server." },
];

export const TAB_OF: Record<NodeRole, ServerTab> = { blue: "blue", practice: "practice", infrastructure: "grey", red: "red" };
