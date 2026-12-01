import { type ReactNode, useEffect, useMemo, useState } from "react";
import {
  Check,
  Command,
  FolderTree,
  Gauge,
  GitBranch,
  Home,
  Layers,
  LayoutDashboard,
  Menu,
  MessageSquareCode,
  Network,
  Search,
  Share2,
  Sparkles,
  Workflow,
  X,
} from "lucide-react";

import { Badge } from "@/components/ui/badge";
import type { RepositorySummary } from "@/lib/api";
import { cn } from "@/lib/utils";

export type WorkspaceTab =
  | "dashboard"
  | "repositories"
  | "explorer"
  | "architecture"
  | "dependencies"
  | "execution-flow"
  | "chat"
  | "contribution"
  | "quality"
  | "foundation";

interface AppShellProps {
  activeTab: WorkspaceTab;
  onTabChange: (tab: WorkspaceTab) => void;
  repositories: RepositorySummary[];
  selectedRepoId: string | null;
  onSelectRepo: (repoId: string) => void;
  onBackHome?: () => void;
  children: ReactNode;
}

interface NavItemConfig {
  id: WorkspaceTab;
  label: string;
  shortHint: string;
  icon: typeof GitBranch;
  shortcut: string;
}

const NAV_GROUPS: Array<{ title: string; items: NavItemConfig[] }> = [
  {
    title: "Workspace",
    items: [
      {
        id: "dashboard",
        label: "Dashboard",
        shortHint: "Metrics & overview",
        icon: LayoutDashboard,
        shortcut: "1",
      },
      {
        id: "repositories",
        label: "Repositories",
        shortHint: "Ingest & AST index",
        icon: GitBranch,
        shortcut: "2",
      },
      {
        id: "explorer",
        label: "Code Explorer",
        shortHint: "Tree & source viewer",
        icon: FolderTree,
        shortcut: "3",
      },
    ],
  },
  {
    title: "Visual Intelligence",
    items: [
      {
        id: "architecture",
        label: "Architecture",
        shortHint: "Layered modules",
        icon: Network,
        shortcut: "4",
      },
      {
        id: "dependencies",
        label: "Dependency Graph",
        shortHint: "File imports",
        icon: Share2,
        shortcut: "5",
      },
      {
        id: "execution-flow",
        label: "Execution Flow",
        shortHint: "Call & return trace",
        icon: Workflow,
        shortcut: "6",
      },
    ],
  },
  {
    title: "AI & Onboarding",
    items: [
      {
        id: "chat",
        label: "Codebase Chat",
        shortHint: "Hybrid RAG QA",
        icon: MessageSquareCode,
        shortcut: "7",
      },
      {
        id: "contribution",
        label: "Contribution Insights",
        shortHint: "Task & test impact",
        icon: Sparkles,
        shortcut: "8",
      },
      {
        id: "quality",
        label: "Quality & Refactor",
        shortHint: "Hotspots & cycles",
        icon: Gauge,
        shortcut: "9",
      },
    ],
  },
  {
    title: "Platform",
    items: [
      {
        id: "foundation",
        label: "System Foundation",
        shortHint: "Health & schema",
        icon: Layers,
        shortcut: "0",
      },
    ],
  },
];

const HEADER_META: Record<WorkspaceTab, { title: string; subtitle: string }> = {
  dashboard: {
    title: "Dashboard",
    subtitle: "Portfolio summary, language mix, AST graph precision, RAG index, and entry points",
  },
  repositories: {
    title: "Repositories",
    subtitle: "Public GitHub ingestion, shallow clone, and Tree-sitter symbol extraction",
  },
  explorer: {
    title: "Code Explorer",
    subtitle: "Hierarchical source tree, line-anchored viewer, and symbol cross-references",
  },
  architecture: {
    title: "Architecture",
    subtitle: "Module boundaries, architectural layers, and cross-module coupling",
  },
  dependencies: {
    title: "Dependency Graph",
    subtitle: "Directed file-level imports distinguishing confirmed vs inferred links",
  },
  "execution-flow": {
    title: "Execution Flow",
    subtitle: "Interactive call-tree traversal with outgoing request & synchronous return flows",
  },
  chat: {
    title: "Codebase Chat",
    subtitle: "Evidence-grounded Hybrid RAG (pgvector + FTS + code graph) with line citations",
  },
  contribution: {
    title: "Contribution Insights",
    subtitle: "Read-only guideline intelligence and task-to-file, dependency, and test impact",
  },
  quality: {
    title: "Quality & Refactor",
    subtitle: "Complexity hotspots, circular imports, unreferenced symbols, and refactor plans",
  },
  foundation: {
    title: "System Foundation",
    subtitle: "API liveness, PostgreSQL + pgvector readiness, security limits, and schema",
  },
};

function statusDotClass(status: string): string {
  switch (status) {
    case "ready":
      return "bg-emerald-400 shadow-[0_0_8px_rgba(52,211,153,0.6)]";
    case "failed":
      return "bg-red-400";
    default:
      return "bg-blue-400 animate-pulse";
  }
}

export function AppShell({
  activeTab,
  onTabChange,
  repositories,
  selectedRepoId,
  onSelectRepo,
  onBackHome,
  children,
}: AppShellProps) {
  const [mobileMenuOpen, setMobileMenuOpen] = useState(false);
  const [paletteOpen, setPaletteOpen] = useState(false);
  const [paletteQuery, setPaletteQuery] = useState("");

  const activeRepo = useMemo(
    () => repositories.find((r) => r.id === selectedRepoId) ?? null,
    [repositories, selectedRepoId]
  );

  const allNavItems = useMemo(() => NAV_GROUPS.flatMap((group) => group.items), []);

  useEffect(() => {
    const onKeyDown = (event: KeyboardEvent) => {
      if ((event.metaKey || event.ctrlKey) && event.key.toLowerCase() === "k") {
        event.preventDefault();
        setPaletteOpen((prev) => !prev);
        setPaletteQuery("");
      } else if (event.key === "Escape") {
        setPaletteOpen(false);
        setMobileMenuOpen(false);
      }
    };
    window.addEventListener("keydown", onKeyDown);
    return () => window.removeEventListener("keydown", onKeyDown);
  }, []);

  const filteredNavItems = useMemo(() => {
    const q = paletteQuery.trim().toLowerCase();
    if (!q) return allNavItems;
    return allNavItems.filter(
      (item) =>
        item.label.toLowerCase().includes(q) || item.shortHint.toLowerCase().includes(q)
    );
  }, [allNavItems, paletteQuery]);

  const filteredRepos = useMemo(() => {
    const q = paletteQuery.trim().toLowerCase();
    if (!q) return repositories;
    return repositories.filter((repo) => repo.full_name.toLowerCase().includes(q));
  }, [repositories, paletteQuery]);

  const handleSelectTab = (tab: WorkspaceTab) => {
    onTabChange(tab);
    setMobileMenuOpen(false);
    setPaletteOpen(false);
  };

  const renderSidebarBody = () => (
    <>
      <div className="flex h-14 items-center justify-between border-b border-zinc-800/80 px-4">
        <button
          type="button"
          onClick={onBackHome}
          title={onBackHome ? "Back to RepoLens Website" : undefined}
          className="flex items-center gap-2.5 text-left transition-opacity hover:opacity-85 cursor-pointer"
        >
          <div className="flex h-7 w-7 items-center justify-center rounded-md border border-blue-500/40 bg-gradient-to-br from-blue-500/20 to-blue-600/5 font-mono text-xs font-semibold text-blue-400 shadow-[0_0_16px_rgba(59,130,246,0.18)]">
            RL
          </div>
          <div className="leading-none">
            <span className="block text-sm font-semibold tracking-tight text-zinc-100">
              RepoLens
            </span>
            <span className="font-mono text-[10px] text-zinc-500">code intelligence</span>
          </div>
        </button>
        <Badge variant="info" className="font-mono text-[10px]">
          v0.1.0
        </Badge>
      </div>

      <div className="px-3 pt-3">
        <button
          type="button"
          onClick={() => {
            setPaletteQuery("");
            setPaletteOpen(true);
          }}
          className="flex w-full items-center justify-between rounded-md border border-zinc-800/90 bg-zinc-900/60 px-2.5 py-1.5 text-xs text-zinc-400 transition-colors hover:border-zinc-700 hover:bg-zinc-900 hover:text-zinc-200 cursor-pointer"
        >
          <span className="flex items-center gap-2">
            <Search className="h-3.5 w-3.5 text-zinc-500" />
            <span>Quick jump...</span>
          </span>
          <kbd className="inline-flex items-center gap-0.5 rounded border border-zinc-700/80 bg-zinc-950 px-1.5 py-0.5 font-mono text-[10px] text-zinc-400">
            <Command className="h-2.5 w-2.5" />K
          </kbd>
        </button>
      </div>

      <nav className="flex-1 space-y-4 overflow-y-auto px-3 py-4">
        {NAV_GROUPS.map((group) => (
          <div key={group.title} className="space-y-1">
            <p className="px-2.5 pb-1 text-[10px] font-semibold uppercase tracking-widest text-zinc-500">
              {group.title}
            </p>
            {group.items.map((item) => {
              const Icon = item.icon;
              const isActive = activeTab === item.id;
              return (
                <button
                  key={item.id}
                  type="button"
                  onClick={() => handleSelectTab(item.id)}
                  className={cn(
                    "group relative flex w-full items-center justify-between rounded-md px-2.5 py-2 text-left text-xs transition-all cursor-pointer",
                    isActive
                      ? "border border-zinc-800 bg-zinc-900/95 font-medium text-zinc-100 shadow-[inset_0_1px_0_rgba(255,255,255,0.04)]"
                      : "border border-transparent text-zinc-400 hover:bg-zinc-900/50 hover:text-zinc-200"
                  )}
                >
                  {isActive && (
                    <span className="absolute left-0 top-1.5 bottom-1.5 w-0.5 rounded-full bg-blue-500" />
                  )}
                  <span className="flex min-w-0 items-center gap-2.5">
                    <Icon
                      className={cn(
                        "h-3.5 w-3.5 shrink-0 transition-colors",
                        isActive ? "text-blue-400" : "text-zinc-500 group-hover:text-zinc-300"
                      )}
                    />
                    <span className="truncate">{item.label}</span>
                  </span>
                  <span
                    className={cn(
                      "hidden font-mono text-[10px] sm:inline",
                      isActive ? "text-zinc-400" : "text-zinc-600 group-hover:text-zinc-500"
                    )}
                  >
                    {item.shortcut}
                  </span>
                </button>
              );
            })}
          </div>
        ))}
      </nav>

      <div className="space-y-2 border-t border-zinc-800/80 p-3">
        {activeRepo && (
          <div className="rounded-md border border-zinc-800/80 bg-zinc-900/50 px-2.5 py-2">
            <div className="flex items-center justify-between gap-2">
              <span className="truncate font-mono text-[11px] font-medium text-zinc-200">
                {activeRepo.full_name}
              </span>
              <span
                className={cn("h-2 w-2 shrink-0 rounded-full", statusDotClass(activeRepo.analysis_status))}
                title={activeRepo.analysis_status}
              />
            </div>
            <p className="mt-0.5 font-mono text-[10px] text-zinc-500">
              {activeRepo.total_files} files · {activeRepo.primary_language ?? "Mixed"}
            </p>
          </div>
        )}
        <p className="px-1 text-[11px] leading-snug text-zinc-500">
          Don&apos;t read the entire repository. Navigate it.
        </p>
      </div>
    </>
  );

  const meta = HEADER_META[activeTab];

  return (
    <div className="flex min-h-screen bg-[#09090b] text-zinc-100">
      {/* Desktop sticky sidebar */}
      <aside className="hidden w-64 shrink-0 flex-col border-r border-zinc-800/80 bg-[#0b0b0f] md:sticky md:top-0 md:flex md:h-screen">
        {renderSidebarBody()}
      </aside>

      {/* Mobile slide-over drawer */}
      {mobileMenuOpen && (
        <div className="fixed inset-0 z-50 flex md:hidden">
          <div
            className="fixed inset-0 bg-black/70 backdrop-blur-xs"
            onClick={() => setMobileMenuOpen(false)}
          />
          <aside className="relative z-10 flex w-72 max-w-[85vw] flex-col border-r border-zinc-800 bg-[#0b0b0e]">
            <button
              type="button"
              aria-label="Close navigation"
              onClick={() => setMobileMenuOpen(false)}
              className="absolute right-3 top-3.5 rounded p-1 text-zinc-400 hover:bg-zinc-900 hover:text-zinc-100"
            >
              <X className="h-4 w-4" />
            </button>
            {renderSidebarBody()}
          </aside>
        </div>
      )}

      {/* Command Palette Quick Switcher */}
      {paletteOpen && (
        <div
          className="fixed inset-0 z-50 flex items-start justify-center bg-black/70 px-4 pt-20 backdrop-blur-xs"
          onClick={() => setPaletteOpen(false)}
        >
          <div
            className="w-full max-w-lg overflow-hidden rounded-xl border border-zinc-800 bg-[#101014] shadow-2xl"
            onClick={(e) => e.stopPropagation()}
          >
            <div className="flex items-center gap-2.5 border-b border-zinc-800 px-3.5 py-2.5">
              <Search className="h-4 w-4 text-zinc-500" />
              <input
                autoFocus
                value={paletteQuery}
                onChange={(e) => setPaletteQuery(e.target.value)}
                placeholder="Jump to workspace view or switch repository..."
                className="w-full bg-transparent text-sm text-zinc-100 placeholder:text-zinc-500 focus:outline-none"
              />
              <kbd className="rounded border border-zinc-800 bg-zinc-950 px-1.5 py-0.5 font-mono text-[10px] text-zinc-500">
                ESC
              </kbd>
            </div>

            <div className="max-h-80 overflow-y-auto p-2 space-y-3">
              <div>
                <p className="px-2 pb-1 text-[10px] font-semibold uppercase tracking-wider text-zinc-500">
                  Views
                </p>
                {filteredNavItems.length === 0 ? (
                  <p className="px-2 py-2 text-xs text-zinc-500">No matching views.</p>
                ) : (
                  filteredNavItems.map((item) => {
                    const Icon = item.icon;
                    const isCurrent = item.id === activeTab;
                    return (
                      <button
                        key={item.id}
                        type="button"
                        onClick={() => handleSelectTab(item.id)}
                        className="flex w-full items-center justify-between rounded-md px-2.5 py-2 text-left text-xs text-zinc-200 hover:bg-zinc-900 cursor-pointer"
                      >
                        <span className="flex items-center gap-2.5">
                          <Icon className="h-3.5 w-3.5 text-blue-400" />
                          <span className="font-medium">{item.label}</span>
                          <span className="text-zinc-500">{item.shortHint}</span>
                        </span>
                        {isCurrent && <Check className="h-3.5 w-3.5 text-blue-400" />}
                      </button>
                    );
                  })
                )}
              </div>

              {filteredRepos.length > 0 && (
                <div className="border-t border-zinc-800/80 pt-2">
                  <p className="px-2 pb-1 text-[10px] font-semibold uppercase tracking-wider text-zinc-500">
                    Repositories
                  </p>
                  {filteredRepos.map((repo) => {
                    const isSelected = repo.id === selectedRepoId;
                    return (
                      <button
                        key={repo.id}
                        type="button"
                        onClick={() => {
                          onSelectRepo(repo.id);
                          setPaletteOpen(false);
                        }}
                        className="flex w-full items-center justify-between rounded-md px-2.5 py-2 text-left text-xs text-zinc-200 hover:bg-zinc-900 cursor-pointer"
                      >
                        <span className="flex items-center gap-2 font-mono">
                          <span
                            className={cn(
                              "h-2 w-2 rounded-full",
                              statusDotClass(repo.analysis_status)
                            )}
                          />
                          <span>{repo.full_name}</span>
                        </span>
                        <span className="flex items-center gap-2">
                          <span className="font-mono text-[10px] text-zinc-500">
                            {repo.analysis_status}
                          </span>
                          {isSelected && <Check className="h-3.5 w-3.5 text-emerald-400" />}
                        </span>
                      </button>
                    );
                  })}
                </div>
              )}
            </div>
          </div>
        </div>
      )}

      <div className="relative flex min-w-0 flex-1 flex-col">
        <div className="pointer-events-none absolute inset-x-0 top-0 h-64 bg-gradient-to-b from-blue-950/15 via-transparent to-transparent" />

        <header className="sticky top-0 z-30 flex min-h-16 flex-wrap items-center justify-between gap-4 border-b border-zinc-800/80 bg-[#09090b]/85 px-5 py-3 backdrop-blur-md md:px-8">
          <div className="flex min-w-0 items-center gap-3.5">
            <button
              type="button"
              aria-label="Open navigation"
              onClick={() => setMobileMenuOpen(true)}
              className="rounded-md border border-zinc-800 bg-zinc-900/70 p-2 text-zinc-300 hover:bg-zinc-800 md:hidden"
            >
              <Menu className="h-4 w-4" />
            </button>
            <div className="min-w-0 space-y-0.5">
              <div className="flex items-center gap-2">
                <span className="hidden font-mono text-[11px] text-zinc-500 sm:inline">
                  Studio /
                </span>
                <h1 className="truncate text-[15px] font-semibold tracking-[-0.01em] text-zinc-50">
                  {meta.title}
                </h1>
              </div>
              <p className="hidden truncate text-xs text-zinc-400 sm:block">{meta.subtitle}</p>
            </div>
          </div>

          <div className="flex items-center gap-3">
            {onBackHome && (
              <button
                type="button"
                onClick={onBackHome}
                className="inline-flex h-8 items-center gap-1.5 rounded-md border border-zinc-800/90 bg-zinc-900/75 px-3 text-xs font-medium text-zinc-300 transition-colors hover:border-zinc-700 hover:bg-zinc-900 hover:text-white cursor-pointer"
              >
                <Home className="h-3.5 w-3.5 text-zinc-400" />
                <span className="hidden sm:inline">Website</span>
              </button>
            )}
            {repositories.length > 0 && (
              <div className="flex h-8 items-center gap-2 rounded-md border border-zinc-800/90 bg-zinc-900/75 px-3">
                {activeRepo && (
                  <span
                    className={cn(
                      "h-2 w-2 shrink-0 rounded-full",
                      statusDotClass(activeRepo.analysis_status)
                    )}
                  />
                )}
                <select
                  aria-label="Active repository"
                  value={selectedRepoId ?? ""}
                  onChange={(e) => onSelectRepo(e.target.value)}
                  className="bg-transparent font-mono text-xs text-zinc-100 focus:outline-none"
                >
                  {repositories.map((repo) => (
                    <option key={repo.id} value={repo.id} className="bg-zinc-950 text-zinc-100">
                      {repo.full_name} ({repo.analysis_status})
                    </option>
                  ))}
                </select>
              </div>
            )}

            <div className="hidden h-8 items-center gap-2.5 rounded-md border border-zinc-800/80 bg-zinc-900/60 px-3 text-[11px] text-zinc-400 lg:flex">
              <span className="inline-flex items-center gap-1.5 font-mono">
                <span className="h-2 w-2 rounded-full bg-blue-500" />
                Request
              </span>
              <span className="text-zinc-700">/</span>
              <span className="inline-flex items-center gap-1.5 font-mono">
                <span className="h-2 w-2 rounded-full bg-emerald-500" />
                Response
              </span>
            </div>
          </div>
        </header>

        <main className="relative mx-auto w-full max-w-[1440px] flex-1 px-5 py-6 md:px-8 md:py-8">
          {children}
        </main>
      </div>
    </div>
  );
}
