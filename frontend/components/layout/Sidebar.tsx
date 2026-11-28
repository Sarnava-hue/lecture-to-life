"use client";

import Link from "next/link";
import { usePathname } from "next/navigation";
import {
  BookOpen,
  CalendarDays,
  ClipboardList,
  FolderKanban,
  GraduationCap,
  Layers,
  LayoutDashboard,
  MessageCircle,
  Network,
  NotebookPen,
  Settings,
  TrendingUp,
  X,
  type LucideIcon,
} from "lucide-react";
import { Button } from "@/components/ui/button";

interface NavItem {
  name: string;
  href: string;
  icon: LucideIcon;
}

interface NavGroup {
  label: string;
  items: NavItem[];
}

const navGroups: NavGroup[] = [
  {
    label: "Workspace",
    items: [
      {
        name: "Dashboard",
        href: "/dashboard",
        icon: LayoutDashboard,
      },
      {
        name: "My Lectures",
        href: "/lectures",
        icon: BookOpen,
      },
      {
        name: "Study Materials",
        href: "/materials",
        icon: FolderKanban,
      },
    ],
  },
  {
    label: "Learning Studio",
    items: [
      {
        name: "AI Notes",
        href: "/notes",
        icon: NotebookPen,
      },
      {
        name: "Flashcards",
        href: "/flashcards",
        icon: Layers,
      },
      {
        name: "Quizzes",
        href: "/quizzes",
        icon: ClipboardList,
      },
      {
        name: "AI Tutor",
        href: "/tutor",
        icon: MessageCircle,
      },
      {
        name: "Mind Maps",
        href: "/mind-maps",
        icon: Network,
      },
    ],
  },
  {
    label: "Planning & Insights",
    items: [
      {
        name: "Study Planner",
        href: "/planner",
        icon: CalendarDays,
      },
      {
        name: "Progress & Analytics",
        href: "/progress",
        icon: TrendingUp,
      },
    ],
  },
];

export interface SidebarProps {
  onClose?: () => void;
}

export default function Sidebar({ onClose }: SidebarProps) {
  const pathname = usePathname();

  function isRouteActive(href: string): boolean {
    if (href === "/lectures") {
      return pathname === "/lectures" || pathname.startsWith("/lectures/");
    }
    return pathname === href || pathname.startsWith(`${href}/`);
  }

  return (
    <aside
      aria-label="Primary navigation"
      className="flex h-full w-full flex-col border-r border-sidebar-border bg-sidebar text-sidebar-foreground"
    >
      <div className="flex items-center justify-between border-b border-sidebar-border px-5 py-4">
        <Link
          href="/dashboard"
          onClick={onClose}
          className="flex items-center gap-3 rounded-lg outline-none focus-visible:ring-2 focus-visible:ring-sidebar-ring"
        >
          <div className="flex h-9 w-9 shrink-0 items-center justify-center rounded-xl bg-primary text-primary-foreground shadow-xs">
            <GraduationCap size={20} />
          </div>

          <div>
            <span className="block text-sm font-bold tracking-tight text-sidebar-foreground">
              Lecture to Life
            </span>
            <span className="block text-[11px] text-muted-foreground">
              AI learning companion
            </span>
          </div>
        </Link>

        {onClose && (
          <Button
            type="button"
            variant="ghost"
            size="icon-sm"
            onClick={onClose}
            aria-label="Close navigation menu"
            className="md:hidden"
          >
            <X size={18} />
          </Button>
        )}
      </div>

      <nav aria-label="Workspace routes" className="flex-1 space-y-5 overflow-y-auto px-3.5 py-4">
        {navGroups.map((group) => (
          <div key={group.label} className="space-y-1">
            <p className="px-3 pb-1 text-[11px] font-semibold uppercase tracking-wider text-muted-foreground/80">
              {group.label}
            </p>
            {group.items.map((item) => {
              const Icon = item.icon;
              const isActive = isRouteActive(item.href);

              return (
                <Link
                  key={item.href}
                  href={item.href}
                  onClick={onClose}
                  aria-current={isActive ? "page" : undefined}
                  className={`flex items-center gap-3 rounded-xl px-3 py-2 text-sm font-medium transition ${
                    isActive
                      ? "bg-sidebar-accent text-sidebar-accent-foreground shadow-2xs"
                      : "text-muted-foreground hover:bg-muted/80 hover:text-foreground"
                  }`}
                >
                  <Icon size={17} className={isActive ? "text-primary" : ""} />
                  <span className="truncate">{item.name}</span>
                </Link>
              );
            })}
          </div>
        ))}
      </nav>

      <div className="border-t border-sidebar-border p-3.5">
        <Link
          href="/settings"
          onClick={onClose}
          aria-current={isRouteActive("/settings") ? "page" : undefined}
          className={`flex items-center gap-3 rounded-xl px-3 py-2 text-sm font-medium transition ${
            isRouteActive("/settings")
              ? "bg-sidebar-accent text-sidebar-accent-foreground shadow-2xs"
              : "text-muted-foreground hover:bg-muted/80 hover:text-foreground"
          }`}
        >
          <Settings size={17} className={isRouteActive("/settings") ? "text-primary" : ""} />
          Settings
        </Link>
      </div>
    </aside>
  );
}
