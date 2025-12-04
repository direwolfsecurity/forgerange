export const adminNavigation = [
  {
  label: "People",
  items: [
    { name: "Organizations", href: "/admin/organizations", icon: "building" },
    { name: "Teams", href: "/admin/teams", icon: "users-group" },
    { name: "Users", href: "/admin/users", icon: "users" },
    { name: "Team Roles", href: "/admin/team_roles", icon: "users-group" },

  ],
},
  {
    label: "Range",
    items: [
      { name: "Targets", href: "/admin/targets", icon: "target" },
      { name: "Proxmox", href: "/admin/proxmox", icon: "server" },
      { name: "Routers", href: "/admin/routers", icon: "network" },
    ],
  },
  {
    label: "Events",
    items: [
      { name: "Events", href: "/admin/events", icon: "calendar" },
      { name: "Anchors", href: "/admin/anchors", icon: "flag" },
    ],
  },
  {
    label: "Learning",
    items: [
      { name: "Modules", href: "/admin/modules", icon: "book" },
      { name: "Practice", href: "/admin/practice", icon: "cpu" },
    ],
  },
];
