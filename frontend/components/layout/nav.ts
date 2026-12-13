export interface NavItem {
  href: string;
  label: string;
  icon: "home" | "search" | "doc" | "graph" | "users" | "alert" | "decision" | "bot" | "list" | "cog";
  roles?: Array<"admin" | "analyst" | "viewer">;
}

export const NAV_ITEMS: NavItem[] = [
  { href: "/dashboard", label: "Dashboard", icon: "home" },
  { href: "/search", label: "Research", icon: "search" },
  { href: "/documents", label: "Documents", icon: "doc" },
  { href: "/knowledge-graph", label: "Knowledge graph", icon: "graph" },
  { href: "/customers", label: "Customers", icon: "users" },
  { href: "/incidents", label: "Incidents", icon: "alert" },
  { href: "/decisions", label: "Decisions", icon: "decision" },
  { href: "/agents", label: "Agents", icon: "bot" },
  { href: "/audit", label: "Audit log", icon: "list" },
  { href: "/settings", label: "Settings", icon: "cog" },
];
