"use client";

import Link from "next/link";
import { usePathname } from "next/navigation";
import type { WhoAmIOut } from "@odyssey/sdk";
import {
  HomeIcon,
  RouteIcon,
  DatabaseIcon,
  CpuIcon,
  PlayIcon,
  ExportIcon,
  ActivityIcon,
  PackageIcon,
  ChartIcon,
  LogOutIcon,
} from "@/components/icons";
import { LogoMark } from "@/components/Logo";
import { logout } from "@/app/login/actions";

type NavLink = { href: string; label: string; icon: typeof HomeIcon; adminOnly?: boolean };

const GROUPS: { title: string; links: NavLink[] }[] = [
  {
    title: "Curate",
    links: [
      { href: "/", label: "Overview", icon: HomeIcon },
      { href: "/journeys", label: "Journeys", icon: RouteIcon },
      { href: "/reports", label: "Reports", icon: ChartIcon },
    ],
  },
  {
    title: "Ship",
    links: [
      { href: "/datasets", label: "Datasets", icon: DatabaseIcon, adminOnly: true },
      { href: "/exports", label: "Exports", icon: ExportIcon, adminOnly: true },
      { href: "/models", label: "Models", icon: CpuIcon, adminOnly: true },
      { href: "/runs", label: "Eval runs", icon: PlayIcon, adminOnly: true },
    ],
  },
  {
    title: "Capture",
    links: [
      { href: "/products", label: "Products", icon: PackageIcon },
      { href: "/metrics", label: "Host metrics", icon: ActivityIcon },
    ],
  },
];

function whoLabel(who: WhoAmIOut | null): { title: string; sub: string } {
  if (!who) return { title: "Not connected", sub: "API unreachable" };
  if (who.mode === "admin") return { title: "Admin", sub: "All products" };
  if (who.mode === "open") return { title: "Open access", sub: "Auth disabled" };
  return { title: who.name ?? "Reviewer", sub: who.product_slug ?? "" };
}

export function Sidebar({ who }: { who: WhoAmIOut | null }) {
  const pathname = usePathname();
  const isAdmin = !who || who.mode !== "product";
  const me = whoLabel(who);

  return (
    <aside className="sidebar">
      <Link href="/" className="sidebar-brand">
        <LogoMark size={26} />
        odyssey
      </Link>
      <nav className="sidebar-nav">
        {GROUPS.map((group) => {
          const links = group.links.filter((l) => isAdmin || !l.adminOnly);
          if (links.length === 0) return null;
          return (
            <div key={group.title} className="sidebar-group">
              <div className="sidebar-group-title">{group.title}</div>
              {links.map((link) => {
                const active =
                  link.href === "/"
                    ? pathname === "/"
                    : pathname === link.href || pathname.startsWith(`${link.href}/`);
                const Icon = link.icon;
                return (
                  <Link
                    key={link.href}
                    href={link.href}
                    className={`sidebar-link${active ? " active" : ""}`}
                    aria-current={active ? "page" : undefined}
                  >
                    <Icon />
                    {link.label}
                  </Link>
                );
              })}
            </div>
          );
        })}
      </nav>
      <div className="sidebar-footer">
        <div className="sidebar-me">
          <span className="sidebar-avatar" aria-hidden>
            {me.title.slice(0, 1).toUpperCase()}
          </span>
          <span className="sidebar-me-text">
            <span className="sidebar-me-title">{me.title}</span>
            <span className="sidebar-me-sub">{me.sub}</span>
          </span>
        </div>
        {who && who.mode !== "open" ? (
          <form action={logout}>
            <button type="submit" className="sidebar-logout" title="Sign out" aria-label="Sign out">
              <LogOutIcon />
            </button>
          </form>
        ) : null}
      </div>
    </aside>
  );
}
