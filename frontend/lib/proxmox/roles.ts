// What a Proxmox server is for (migration 027). Asked when a server is added;
// the node list groups servers by it.

export type NodeRole = "practice" | "infrastructure" | "red" | "blue";

export const NODE_ROLES: { value: NodeRole; label: string; help: string }[] = [
  { value: "practice", label: "Practice", help: "Labs on demand: a student presses Play, a lab is built here." },
  { value: "infrastructure", label: "Infrastructure", help: "The grey and white core: internet, scoring, control." },
  { value: "red", label: "Player: red", help: "A server the red side builds and attacks from." },
  { value: "blue", label: "Player: blue", help: "A team's own server: the blue side builds and defends here." },
];

export const ROLE_LABEL: Record<NodeRole, string> = Object.fromEntries(
  NODE_ROLES.map((r) => [r.value, r.label]),
) as Record<NodeRole, string>;

/** Order of the groups on the page. */
export const ROLE_ORDER: NodeRole[] = ["practice", "infrastructure", "red", "blue"];
