import { type FormEvent, useState } from "react";
import {
  ArrowRight,
  ArrowUpRight,
  CheckCircle2,
  Cpu,
  Database,
  FileCode2,
  FolderTree,
  GitBranch,
  Layers,
  LayoutDashboard,
  Loader2,
  Lock,
  Menu,
  MessageSquareCode,
  Network,
  Play,
  Share2,
  ShieldCheck,
  Sparkles,
  Terminal,
  Workflow,
  X,
} from "lucide-react";

import type { WorkspaceTab } from "@/components/layout/AppShell";
import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import { Input } from "@/components/ui/input";
import { type AppHealthResponse, type RepositorySummary, submitRepository } from "@/lib/api";
import { cn } from "@/lib/utils";

interface LandingPageProps {
  repositories: RepositorySummary[];
  apiHealth: AppHealthResponse | null;
  onEnterStudio: (tab?: WorkspaceTab, repoId?: string | null) => void;
  onRepositoryCreated: (repo: RepositorySummary) => Promise<void>;
}

type ShowcaseTab = "flow" | "rag" | "contribution";

const SAMPLE_REPOS = [
  "https://github.com/pallets/flask",
  "https://github.com/fastapi/fastapi",
  "https://github.com/tiangolo/sqlmodel",
];

const MARQUEE_ROW_TOP = [
  { label: "Tree-sitter AST", detail: "Python · JS · JSX · TS · TSX", icon: Cpu, tone: "text-blue-400" },
  { label: "PostgreSQL + pgvector", detail: "768-dim Hybrid Vector Search", icon: Database, tone: "text-emerald-400" },
  { label: "Execution Flow Animator", detail: "Blue Request · Green Return", icon: Workflow, tone: "text-blue-400" },
  { label: "Groq + Gemini Fallback", detail: "Dual-Provider LLM Synthesis", icon: Sparkles, tone: "text-emerald-400" },
  { label: "Jina v2 Code Embeddings", detail: "Local CPU Memory-Bounded", icon: Layers, tone: "text-blue-400" },
  { label: "React Flow Studio", detail: "Architecture & Import Graphs", icon: Network, tone: "text-emerald-400" },
];

const MARQUEE_ROW_BOTTOM = [
  { label: "Zero Arbitrary Execution", detail: "Strictly Read-Only Analysis", icon: ShieldCheck, tone: "text-emerald-400" },
  { label: "SSRF URL Allowlist", detail: "github.com HTTPS Canonical Guard", icon: Lock, tone: "text-blue-400" },
  { label: "statically_confirmed", detail: "Explicit Graph Evidence Tags", icon: Share2, tone: "text-emerald-400" },
  { label: "Line-Verified Citations", detail: "Exact File & [start, end] Bounds", icon: FileCode2, tone: "text-blue-400" },
  { label: "Contribution Impact", detail: "1-Hop Callers & Test Discovery", icon: GitBranch, tone: "text-emerald-400" },
  { label: "Docker Full-Stack", detail: "FastAPI · Alembic · Nginx SPA", icon: Terminal, tone: "text-blue-400" },
];

const PIPELINE_STEPS = [
  {
    step: "01",
    title: "Validate & Shallow Clone",
    detail:
      "Public HTTPS GitHub URLs pass SSRF validation and size pre-flight before a read-only shallow clone with hooks, symlinks, and submodules disabled.",
    bullets: [
      "SSRF & private IP literal rejection",
      "200 MB repo · 512 KB file · 10k file caps",
      "End-to-end 300s pipeline time budget",
    ],
  },
  {
    step: "02",
    title: "Build Multi-Caller Code Graph",
    detail:
      "Tree-sitter parses functions, classes, methods, HTTP routes, and imports into PostgreSQL graph tables tagged with commit SHA.",
    bullets: [
      "Commit-level version consistency",
      "statically_confirmed vs inferred edges",
      "Shared callee & async call awareness",
    ],
  },
  {
    step: "03",
    title: "Trace, Ask & Contribute",
    detail:
      "Animate call/return paths, index code locally with Jina v2 embeddings, and map issues directly to impacted files and test suites.",
    bullets: [
      "Interactive blue/green playback timeline",
      "Line-anchored citation verification",
      "Zero-execution contributor task brief",
    ],
  },
];

const SECURITY_POLICIES = [
  { key: "URL_ALLOWLIST", value: "https://github.com/<owner>/<repo>", tone: "text-blue-400" },
  { key: "REPO_CODE_EXECUTION", value: "DISABLED (0 arbitrary commands)", tone: "text-emerald-400" },
  { key: "GIT_CLONE_FLAGS", value: "symlinks=false hooksPath=NULL depth=1", tone: "text-zinc-200" },
  { key: "PATH_ISOLATION", value: "Strict workspace root + symlink reject", tone: "text-emerald-400" },
  { key: "CITATION_GROUNDING", value: "Strict retrieved file & [start,end] bounds", tone: "text-blue-400" },
];

export function LandingPage({
  repositories,
  apiHealth,
  onEnterStudio,
  onRepositoryCreated,
}: LandingPageProps) {
  const [heroUrl, setHeroUrl] = useState("");
  const [submitting, setSubmitting] = useState(false);
  const [heroError, setHeroError] = useState<string | null>(null);
  const [showcaseTab, setShowcaseTab] = useState<ShowcaseTab>("flow");
  const [activeFlowPhase, setActiveFlowPhase] = useState<0 | 1 | 2>(0);
  const [mobileMenuOpen, setMobileMenuOpen] = useState(false);

  const readyRepos = repositories.filter((r) => r.analysis_status === "ready");

  const handleHeroSubmit = async (event: FormEvent) => {
    event.preventDefault();
    const candidate = heroUrl.trim();
    if (!candidate) {
      onEnterStudio("dashboard");
      return;
    }

    const existing = repositories.find(
      (r) =>
        r.url.toLowerCase() === candidate.toLowerCase() ||
        r.full_name.toLowerCase() === candidate.replace("https://github.com/", "").toLowerCase()
    );
    if (existing) {
      onEnterStudio("dashboard", existing.id);
      return;
    }

    setSubmitting(true);
    setHeroError(null);
    try {
      const created = await submitRepository(candidate);
      setHeroUrl("");
      await onRepositoryCreated(created);
      onEnterStudio("dashboard", created.id);
    } catch (err) {
      setHeroError(err instanceof Error ? err.message : "Failed to submit repository");
    } finally {
      setSubmitting(false);
    }
  };

  return (
    <div className="min-h-screen bg-[#09090b] text-zinc-100">
      {/* Top Translucent Navbar */}
      <header className="sticky top-0 z-40 border-b border-zinc-800/75 bg-[#09090b]/80 backdrop-blur-xl">
        <div className="mx-auto grid h-16 max-w-7xl grid-cols-[auto_1fr_auto] items-center gap-4 px-4 sm:px-6 lg:px-8">
          <a href="#top" className="group flex shrink-0 items-center gap-2.5">
            <div className="flex h-8 w-8 items-center justify-center rounded-lg border border-blue-500/40 bg-gradient-to-br from-blue-500/25 via-blue-600/10 to-transparent font-mono text-xs font-bold text-blue-400 shadow-[0_0_24px_rgba(59,130,246,0.28)] transition-transform group-hover:scale-105">
              RL
            </div>
            <div className="leading-none">
              <span className="block text-sm font-semibold tracking-tight text-white">
                RepoLens
              </span>
              <span className="font-mono text-[10px] text-zinc-500">visual codebase studio</span>
            </div>
          </a>

          <nav className="hidden justify-self-center md:flex">
            <div className="flex items-center gap-1 rounded-full border border-zinc-800/80 bg-zinc-900/55 px-1.5 py-1 text-xs font-medium text-zinc-400">
              <a
                href="#capabilities"
                className="rounded-full px-3.5 py-1 transition-colors hover:bg-zinc-800/80 hover:text-white"
              >
                Capabilities
              </a>
              <a
                href="#workflow"
                className="rounded-full px-3.5 py-1 transition-colors hover:bg-zinc-800/80 hover:text-white"
              >
                Pipeline
              </a>
              <a
                href="#security"
                className="rounded-full px-3.5 py-1 transition-colors hover:bg-zinc-800/80 hover:text-white"
              >
                Security
              </a>
            </div>
          </nav>

          <div className="hidden shrink-0 items-center justify-self-end gap-2.5 md:flex">
            <div className="inline-flex h-8 items-center gap-2 rounded-full border border-zinc-800/90 bg-zinc-900/75 px-3 font-mono text-[11px] text-zinc-300">
              <span
                className={cn(
                  "h-1.5 w-1.5 rounded-full",
                  apiHealth
                    ? "bg-emerald-400 shadow-[0_0_8px_rgba(52,211,153,0.8)]"
                    : "bg-zinc-500"
                )}
              />
              <span>{apiHealth ? "API Live" : "Local Studio"}</span>
            </div>

            {repositories.length > 0 && (
              <Button
                variant="outline"
                size="sm"
                onClick={() => onEnterStudio("dashboard", repositories[0].id)}
                className="hidden max-w-[180px] xl:inline-flex"
              >
                <LayoutDashboard className="h-3.5 w-3.5 shrink-0 text-blue-400" />
                <span className="truncate">{repositories[0].full_name}</span>
              </Button>
            )}

            <Button variant="primary" size="sm" onClick={() => onEnterStudio("dashboard")}>
              Launch Studio
              <ArrowRight className="h-3.5 w-3.5" />
            </Button>
          </div>

          <button
            type="button"
            aria-label="Toggle navigation menu"
            onClick={() => setMobileMenuOpen((prev) => !prev)}
            className="justify-self-end rounded-md border border-zinc-800 bg-zinc-900 p-2 text-zinc-300 md:hidden"
          >
            {mobileMenuOpen ? <X className="h-4 w-4" /> : <Menu className="h-4 w-4" />}
          </button>
        </div>

        {mobileMenuOpen && (
          <div className="space-y-2 border-t border-zinc-800 bg-[#0b0b0f] px-4 py-4 md:hidden">
            <a
              href="#capabilities"
              onClick={() => setMobileMenuOpen(false)}
              className="block rounded-md px-3 py-2 text-xs text-zinc-300 hover:bg-zinc-900"
            >
              Capabilities
            </a>
            <a
              href="#workflow"
              onClick={() => setMobileMenuOpen(false)}
              className="block rounded-md px-3 py-2 text-xs text-zinc-300 hover:bg-zinc-900"
            >
              Pipeline
            </a>
            <a
              href="#security"
              onClick={() => setMobileMenuOpen(false)}
              className="block rounded-md px-3 py-2 text-xs text-zinc-300 hover:bg-zinc-900"
            >
              Security
            </a>
            <Button
              variant="primary"
              size="sm"
              className="w-full"
              onClick={() => onEnterStudio("dashboard")}
            >
              Launch Studio
              <ArrowRight className="h-3.5 w-3.5" />
            </Button>
          </div>
        )}
      </header>

      {/* Hero Section (Screen-Responsive Full Viewport Height) */}
      <section
        id="top"
        className="relative flex min-h-[calc(100dvh-4rem)] items-center overflow-hidden py-8 sm:py-10 lg:max-h-[820px] lg:py-6"
      >
        <div className="mask-radial-fade pointer-events-none absolute inset-0 bg-repolens-grid opacity-55" />
        <div className="pointer-events-none absolute -top-36 left-1/3 h-[420px] w-[760px] -translate-x-1/2 rounded-full bg-blue-600/20 blur-[130px]" />
        <div className="pointer-events-none absolute bottom-10 right-12 h-72 w-72 rounded-full bg-emerald-500/12 blur-[120px]" />

        <div className="relative mx-auto w-full max-w-7xl px-4 sm:px-6 lg:px-8">
          <div className="grid items-center gap-8 lg:grid-cols-12 lg:gap-10">
            {/* Left Column: Headline, Command Bar & Quick Examples */}
            <div className="lg:col-span-6">
              <div className="mb-4 inline-flex items-center gap-2 rounded-full border border-blue-500/25 bg-gradient-to-r from-blue-500/10 via-zinc-900/90 to-emerald-500/10 px-3.5 py-1 text-[11px] font-medium text-zinc-200 shadow-[0_0_28px_-8px_rgba(59,130,246,0.45)]">
                <span className="h-1.5 w-1.5 rounded-full bg-emerald-400 shadow-[0_0_8px_rgba(52,211,153,0.9)]" />
                <span>AST Knowledge Graph · Animated Flows · Hybrid RAG</span>
              </div>

              <h1 className="text-3xl font-bold leading-[1.08] tracking-[-0.03em] sm:text-4xl lg:text-[42px] xl:text-[52px]">
                <span className="block bg-gradient-to-b from-white via-zinc-100 to-zinc-300 bg-clip-text text-transparent">
                  Don&apos;t read the entire repo.
                </span>
                <span className="mt-1 block bg-gradient-to-r from-blue-400 via-cyan-300 to-emerald-400 bg-clip-text text-transparent">
                  Navigate every flow visually.
                </span>
              </h1>

              <p className="mt-4 max-w-xl text-sm leading-relaxed text-zinc-400 sm:text-[15px]">
                Drop in any public GitHub repository to explore layered architecture, animate live
                blue request and green return call trees, map issue impacts to tests, and chat with
                evidence verified down to exact source lines.
              </p>

              {/* Spotlight Command Bar */}
              <form
                onSubmit={(e) => void handleHeroSubmit(e)}
                className="mt-6 max-w-xl rounded-2xl border border-zinc-800/90 bg-[#0d0d13]/90 p-1.5 shadow-[0_20px_70px_-15px_rgba(0,0,0,0.85),0_0_0_1px_rgba(255,255,255,0.03)] backdrop-blur-xl transition-all focus-within:border-blue-500/60 focus-within:shadow-[0_20px_70px_-15px_rgba(37,99,235,0.35)]"
              >
                <div className="flex flex-col gap-2 sm:flex-row sm:items-center">
                  <div className="relative flex-1">
                    <GitBranch className="pointer-events-none absolute left-3 top-3 h-4 w-4 text-blue-400" />
                    <Input
                      value={heroUrl}
                      onChange={(e) => setHeroUrl(e.target.value)}
                      placeholder="https://github.com/owner/repository"
                      aria-label="GitHub repository URL"
                      className="h-10 border-0 bg-transparent pl-9 font-mono text-xs text-zinc-100 placeholder:text-zinc-500 focus-visible:ring-0"
                    />
                  </div>
                  <Button
                    type="submit"
                    variant="primary"
                    size="default"
                    disabled={submitting}
                    className="h-10 shrink-0 rounded-xl px-4"
                  >
                    {submitting ? (
                      <>
                        <Loader2 className="h-4 w-4 animate-spin" />
                        Analyzing...
                      </>
                    ) : heroUrl.trim() ? (
                      <>
                        Analyze Repo
                        <ArrowRight className="h-4 w-4" />
                      </>
                    ) : (
                      <>
                        Open Studio
                        <ArrowRight className="h-4 w-4" />
                      </>
                    )}
                  </Button>
                </div>
              </form>

              {heroError && (
                <p className="mt-3 max-w-xl rounded-lg border border-red-500/30 bg-red-500/10 px-3.5 py-2 font-mono text-xs text-red-400">
                  {heroError}
                </p>
              )}

              <div className="mt-4 flex flex-wrap items-center gap-2 text-xs text-zinc-500">
                <span>Try:</span>
                {SAMPLE_REPOS.map((sample) => (
                  <button
                    key={sample}
                    type="button"
                    onClick={() => setHeroUrl(sample)}
                    className="rounded-lg border border-zinc-800/90 bg-zinc-900/75 px-2.5 py-1 font-mono text-[11px] text-zinc-300 transition-all hover:border-blue-500/40 hover:bg-zinc-900 hover:text-blue-300 cursor-pointer"
                  >
                    {sample.replace("https://github.com/", "")}
                  </button>
                ))}
                {readyRepos.slice(0, 1).map((repo) => (
                  <button
                    key={repo.id}
                    type="button"
                    onClick={() => onEnterStudio("dashboard", repo.id)}
                    className="inline-flex items-center gap-1.5 rounded-lg border border-emerald-500/30 bg-emerald-500/10 px-2.5 py-1 font-mono text-[11px] text-emerald-300 transition-all hover:bg-emerald-500/20 cursor-pointer"
                  >
                    <span className="h-1.5 w-1.5 rounded-full bg-emerald-400" />
                    Dashboard: {repo.full_name}
                  </button>
                ))}
              </div>
            </div>

            {/* Right Column: Compact Interactive Browser Showcase */}
            <div className="lg:col-span-6">
              <div className="relative rounded-2xl border border-zinc-800/90 bg-gradient-to-b from-zinc-900/40 to-[#0b0b10] p-1.5 shadow-[0_32px_90px_-20px_rgba(0,0,0,0.9),0_0_50px_-20px_rgba(59,130,246,0.22)]">
                <div className="overflow-hidden rounded-xl border border-zinc-800/80 bg-[#0b0b10]">
                  {/* Window Chrome Header */}
                  <div className="flex flex-wrap items-center justify-between gap-2 border-b border-zinc-800/80 bg-zinc-950/90 px-3.5 py-2.5">
                    <div className="flex items-center gap-1.5">
                      <span className="h-2.5 w-2.5 rounded-full bg-red-500/60" />
                      <span className="h-2.5 w-2.5 rounded-full bg-amber-500/60" />
                      <span className="h-2.5 w-2.5 rounded-full bg-emerald-500/60" />
                      <span className="ml-1.5 font-mono text-[10px] text-zinc-500">
                        studio.repolens
                      </span>
                    </div>

                    <div className="flex items-center gap-1 rounded-lg border border-zinc-800 bg-zinc-900/80 p-0.5 text-[11px]">
                      <button
                        type="button"
                        onClick={() => setShowcaseTab("flow")}
                        className={cn(
                          "rounded-md px-2.5 py-1 font-medium transition-all cursor-pointer",
                          showcaseTab === "flow"
                            ? "bg-blue-600 text-white shadow-sm"
                            : "text-zinc-400 hover:text-zinc-100"
                        )}
                      >
                        Flow
                      </button>
                      <button
                        type="button"
                        onClick={() => setShowcaseTab("rag")}
                        className={cn(
                          "rounded-md px-2.5 py-1 font-medium transition-all cursor-pointer",
                          showcaseTab === "rag"
                            ? "bg-blue-600 text-white shadow-sm"
                            : "text-zinc-400 hover:text-zinc-100"
                        )}
                      >
                        RAG Citations
                      </button>
                      <button
                        type="button"
                        onClick={() => setShowcaseTab("contribution")}
                        className={cn(
                          "rounded-md px-2.5 py-1 font-medium transition-all cursor-pointer",
                          showcaseTab === "contribution"
                            ? "bg-blue-600 text-white shadow-sm"
                            : "text-zinc-400 hover:text-zinc-100"
                        )}
                      >
                        Impact
                      </button>
                    </div>
                  </div>

                  {/* Showcase Tab 1: Interactive SVG Request / Return Graph */}
                  {showcaseTab === "flow" && (
                    <div className="space-y-4 bg-repolens-grid/40 p-5">
                      <div className="flex flex-wrap items-center justify-between gap-2">
                        <Badge variant="info" className="font-mono text-[10px]">
                          <Play className="h-3 w-3" />
                          Execution Flow Preview
                        </Badge>
                        <div className="flex items-center gap-3 font-mono text-[10px]">
                          <span className="flex items-center gap-1.5 text-blue-400">
                            <span className="h-2 w-2 rounded-full bg-blue-500 shadow-[0_0_8px_#3b82f6]" />
                            Request
                          </span>
                          <span className="flex items-center gap-1.5 text-emerald-400">
                            <span className="h-2 w-2 rounded-full bg-emerald-500 shadow-[0_0_8px_#22c55e]" />
                            Return
                          </span>
                        </div>
                      </div>

                      <div className="rounded-xl border border-zinc-800/80 bg-[#08080c]/95 p-4">
                        <div className="grid items-center gap-2 sm:grid-cols-5">
                          <div
                            className={cn(
                              "rounded-lg border p-3 transition-all",
                              activeFlowPhase === 0
                                ? "border-blue-500 bg-blue-950/40 shadow-[0_0_20px_-6px_rgba(59,130,246,0.5)]"
                                : "border-zinc-800 bg-zinc-950"
                            )}
                          >
                            <span className="font-mono text-[9px] uppercase text-blue-400">
                              Endpoint
                            </span>
                            <p className="mt-1 truncate font-mono text-[11px] font-semibold text-white">
                              login_route()
                            </p>
                            <p className="mt-0.5 truncate font-mono text-[9px] text-zinc-500">
                              api/auth.py:18
                            </p>
                          </div>

                          <div className="hidden items-center justify-center sm:flex">
                            <svg viewBox="0 0 80 28" className="h-7 w-full overflow-visible">
                              <path
                                d="M 4 14 L 76 14"
                                fill="none"
                                stroke={activeFlowPhase === 2 ? "#22c55e" : "#3b82f6"}
                                strokeWidth="2.5"
                                className={
                                  activeFlowPhase === 2
                                    ? "repolens-svg-response"
                                    : "repolens-svg-request"
                                }
                              />
                              <circle
                                cx={activeFlowPhase === 2 ? 6 : 74}
                                cy="14"
                                r="3.5"
                                fill={activeFlowPhase === 2 ? "#22c55e" : "#3b82f6"}
                              />
                            </svg>
                          </div>

                          <div
                            className={cn(
                              "rounded-lg border p-3 transition-all",
                              activeFlowPhase === 1
                                ? "border-blue-500 bg-blue-950/40 shadow-[0_0_20px_-6px_rgba(59,130,246,0.5)]"
                                : "border-zinc-800 bg-zinc-950"
                            )}
                          >
                            <span className="font-mono text-[9px] uppercase text-emerald-400">
                              Confirmed
                            </span>
                            <p className="mt-1 truncate font-mono text-[11px] font-semibold text-white">
                              verify_jwt()
                            </p>
                            <p className="mt-0.5 truncate font-mono text-[9px] text-zinc-500">
                              services/jwt.py:42
                            </p>
                          </div>

                          <div className="hidden items-center justify-center sm:flex">
                            <svg viewBox="0 0 80 28" className="h-7 w-full overflow-visible">
                              <path
                                d="M 4 14 L 76 14"
                                fill="none"
                                stroke={activeFlowPhase === 2 ? "#22c55e" : "#3b82f6"}
                                strokeWidth="2.5"
                                className={
                                  activeFlowPhase === 2
                                    ? "repolens-svg-response"
                                    : "repolens-svg-request"
                                }
                              />
                              <circle
                                cx={activeFlowPhase === 2 ? 6 : 74}
                                cy="14"
                                r="3.5"
                                fill={activeFlowPhase === 2 ? "#22c55e" : "#3b82f6"}
                              />
                            </svg>
                          </div>

                          <div
                            className={cn(
                              "rounded-lg border p-3 transition-all",
                              activeFlowPhase === 2
                                ? "border-emerald-500 bg-emerald-950/35 shadow-[0_0_20px_-6px_rgba(34,197,94,0.5)]"
                                : "border-zinc-800 bg-zinc-950"
                            )}
                          >
                            <span className="font-mono text-[9px] uppercase text-emerald-400">
                              Return
                            </span>
                            <p className="mt-1 truncate font-mono text-[11px] font-semibold text-emerald-200">
                              AuthClaims
                            </p>
                            <p className="mt-0.5 truncate font-mono text-[9px] text-zinc-500">
                              jwt.py:67
                            </p>
                          </div>
                        </div>
                      </div>

                      <div className="grid grid-cols-3 gap-2 font-mono text-[10px]">
                        {[
                          { idx: 0 as const, label: "1. Call Route", tag: "REQ", tone: "blue" },
                          { idx: 1 as const, label: "2. Verify JWT", tag: "REQ", tone: "blue" },
                          { idx: 2 as const, label: "3. Return", tag: "RES", tone: "emerald" },
                        ].map((item) => {
                          const isCurrent = activeFlowPhase === item.idx;
                          return (
                            <button
                              key={item.idx}
                              type="button"
                              onClick={() => setActiveFlowPhase(item.idx)}
                              className={cn(
                                "flex items-center justify-between rounded-lg border px-2.5 py-2 text-left transition-all cursor-pointer",
                                isCurrent
                                  ? item.tone === "emerald"
                                    ? "border-emerald-500/50 bg-emerald-500/15 text-emerald-200"
                                    : "border-blue-500/50 bg-blue-500/15 text-blue-200"
                                  : "border-zinc-800/80 bg-zinc-950/70 text-zinc-400 hover:border-zinc-700 hover:text-zinc-200"
                              )}
                            >
                              <span className="truncate">{item.label}</span>
                              <span
                                className={
                                  item.tone === "emerald" ? "text-emerald-400" : "text-blue-400"
                                }
                              >
                                {item.tag}
                              </span>
                            </button>
                          );
                        })}
                      </div>

                      <div className="flex items-center justify-between rounded-lg border border-zinc-800/90 bg-zinc-950/90 px-3.5 py-2 font-mono text-[11px]">
                        <span className="truncate text-zinc-400">
                          {activeFlowPhase === 0
                            ? "Request enters login_route()"
                            : activeFlowPhase === 1
                              ? "Calls verify_jwt() [confirmed]"
                              : "AuthClaims returns to caller"}
                        </span>
                        <button
                          type="button"
                          onClick={() => onEnterStudio("execution-flow")}
                          className="inline-flex shrink-0 items-center gap-1 text-blue-400 hover:underline cursor-pointer"
                        >
                          Trace Live
                          <ArrowUpRight className="h-3.5 w-3.5" />
                        </button>
                      </div>
                    </div>
                  )}

                  {/* Showcase Tab 2: Hybrid RAG Citations + Code Snippet Gutter */}
                  {showcaseTab === "rag" && (
                    <div className="space-y-3.5 p-5">
                      <div className="rounded-xl border border-blue-500/30 bg-blue-500/10 px-3.5 py-2.5 text-xs text-zinc-100">
                        <span className="mb-0.5 block font-mono text-[10px] uppercase tracking-wider text-blue-300">
                          Developer Query
                        </span>
                        How does authentication validate JWT expiry and handle failures?
                      </div>

                      <div className="space-y-2.5 rounded-xl border border-zinc-800 bg-zinc-950/90 p-3.5 text-xs text-zinc-200">
                        <div className="flex items-center justify-between">
                          <span className="font-mono text-[10px] uppercase tracking-wider text-emerald-400">
                            Verified Answer
                          </span>
                          <Badge variant="success">pgvector + FTS + Graph</Badge>
                        </div>
                        <p className="leading-relaxed text-zinc-300">
                          Requests in <code className="text-blue-300">login_route()</code> call{" "}
                          <code className="text-blue-300">verify_jwt()</code>{" "}
                          <span className="text-emerald-400">(confirmed)</span> and raise 401 when
                          expired.
                        </p>
                        <div className="flex flex-wrap gap-2">
                          <button
                            type="button"
                            onClick={() => onEnterStudio("chat")}
                            className="inline-flex items-center gap-1 rounded-md border border-emerald-500/30 bg-emerald-500/10 px-2 py-1 font-mono text-[10px] text-emerald-300 hover:bg-emerald-500/20 cursor-pointer"
                          >
                            services/jwt.py:L42-L54
                            <ArrowUpRight className="h-3 w-3" />
                          </button>
                          <button
                            type="button"
                            onClick={() => onEnterStudio("chat")}
                            className="inline-flex items-center gap-1 rounded-md border border-emerald-500/30 bg-emerald-500/10 px-2 py-1 font-mono text-[10px] text-emerald-300 hover:bg-emerald-500/20 cursor-pointer"
                          >
                            api/auth.py:L18-L29
                            <ArrowUpRight className="h-3 w-3" />
                          </button>
                        </div>
                      </div>
                    </div>
                  )}

                  {/* Showcase Tab 3: Contribution Impact */}
                  {showcaseTab === "contribution" && (
                    <div className="space-y-2.5 p-5">
                      <div className="flex items-center justify-between rounded-xl border border-zinc-800 bg-zinc-950/90 px-3.5 py-2.5">
                        <div>
                          <p className="font-mono text-[10px] uppercase text-zinc-500">
                            Relevant File
                          </p>
                          <p className="font-mono text-xs font-semibold text-blue-400">
                            app/services/auth_service.py
                          </p>
                        </div>
                        <span className="font-mono text-[10px] text-zinc-400">
                          validate_jwt_expiry:L12
                        </span>
                      </div>
                      <div className="flex items-center justify-between rounded-xl border border-zinc-800 bg-zinc-950/90 px-3.5 py-2.5">
                        <div>
                          <p className="font-mono text-[10px] uppercase text-zinc-500">
                            1-Hop Caller
                          </p>
                          <p className="font-mono text-xs font-semibold text-zinc-100">
                            app/api/login_route.py
                          </p>
                        </div>
                        <Badge variant="success">statically_confirmed</Badge>
                      </div>
                      <div className="flex items-center justify-between rounded-xl border border-zinc-800 bg-zinc-950/90 px-3.5 py-2.5">
                        <div>
                          <p className="font-mono text-[10px] uppercase text-zinc-500">
                            Related Tests
                          </p>
                          <p className="font-mono text-xs font-semibold text-emerald-300">
                            tests/test_auth.py
                          </p>
                        </div>
                        <button
                          type="button"
                          onClick={() => onEnterStudio("contribution")}
                          className="font-mono text-[11px] text-blue-400 hover:underline cursor-pointer"
                        >
                          Open Planner →
                        </button>
                      </div>
                    </div>
                  )}
                </div>
              </div>
            </div>
          </div>
        </div>
      </section>

      {/* Dual-Track Continuous Marquee Showcase */}
      <section className="overflow-hidden border-y border-zinc-800/80 bg-[#0b0b10]/90 py-8">
        <div className="mask-marquee-edges space-y-3">
          {/* Track 1: Scrolls Left */}
          <div className="group overflow-hidden">
            <div className="repolens-marquee-track">
              {[0, 1].map((copyIdx) => (
                <div key={copyIdx} className="flex shrink-0 items-center gap-4 pr-4">
                  {MARQUEE_ROW_TOP.map((item, idx) => {
                    const Icon = item.icon;
                    return (
                      <div
                        key={`${copyIdx}-${item.label}-${idx}`}
                        className="flex shrink-0 items-center gap-3.5 rounded-xl border border-zinc-800/80 bg-zinc-950/80 px-4 py-3 shadow-[inset_0_1px_0_rgba(255,255,255,0.03)] transition-colors hover:border-zinc-700"
                      >
                        <div
                          className={cn(
                            "flex h-9 w-9 shrink-0 items-center justify-center rounded-lg border border-zinc-800 bg-zinc-900/90",
                            item.tone
                          )}
                        >
                          <Icon className="h-4 w-4" />
                        </div>
                        <div className="min-w-0">
                          <p className="whitespace-nowrap text-xs font-semibold text-zinc-100">
                            {item.label}
                          </p>
                          <p className="whitespace-nowrap font-mono text-[11px] text-zinc-500">
                            {item.detail}
                          </p>
                        </div>
                      </div>
                    );
                  })}
                </div>
              ))}
            </div>
          </div>

          {/* Track 2: Scrolls Right (Reverse) */}
          <div className="group overflow-hidden">
            <div className="repolens-marquee-track-reverse">
              {[0, 1].map((copyIdx) => (
                <div key={copyIdx} className="flex shrink-0 items-center gap-4 pr-4">
                  {MARQUEE_ROW_BOTTOM.map((item, idx) => {
                    const Icon = item.icon;
                    return (
                      <div
                        key={`${copyIdx}-${item.label}-${idx}`}
                        className="flex shrink-0 items-center gap-3 rounded-xl border border-zinc-800/70 bg-[#0d0d13]/85 px-4 py-2.5 transition-colors hover:border-zinc-700"
                      >
                        <Icon className={cn("h-3.5 w-3.5 shrink-0", item.tone)} />
                        <span className="whitespace-nowrap font-mono text-xs font-medium text-zinc-200">
                          {item.label}
                        </span>
                        <span className="text-zinc-700">·</span>
                        <span className="whitespace-nowrap text-[11px] text-zinc-500">
                          {item.detail}
                        </span>
                      </div>
                    );
                  })}
                </div>
              ))}
            </div>
          </div>
        </div>
      </section>

      {/* Capabilities Asymmetric Bento Grid */}
      <section id="capabilities" className="mx-auto max-w-7xl px-4 py-24 sm:px-6 lg:px-8">
        <div className="mb-12 flex flex-col justify-between gap-4 sm:flex-row sm:items-end">
          <div>
            <Badge variant="info" className="mb-3 font-mono">
              WORKSPACE CAPABILITIES
            </Badge>
            <h2 className="text-3xl font-bold tracking-tight text-white sm:text-4xl">
              Every perspective of a repository in one Studio
            </h2>
            <p className="mt-3 max-w-2xl text-sm leading-relaxed text-zinc-400">
              Jump effortlessly between overview metrics, structural architecture graphs, animated
              call trees, grounded Q&amp;A, and contributor impact reports.
            </p>
          </div>
          <Button variant="outline" onClick={() => onEnterStudio("dashboard")}>
            Open Studio Dashboard
            <ArrowRight className="h-3.5 w-3.5" />
          </Button>
        </div>

        <div className="grid gap-5 md:grid-cols-3">
          {/* Card 1: Animated Execution Flow (Wide) */}
          <div className="group flex flex-col justify-between rounded-2xl border border-zinc-800/85 bg-[#101016]/90 p-6 transition-all hover:border-blue-500/40 hover:shadow-[0_0_36px_-12px_rgba(59,130,246,0.3)] md:col-span-2">
            <div className="flex items-start justify-between gap-4">
              <div>
                <div className="mb-3 inline-flex h-9 w-9 items-center justify-center rounded-lg border border-blue-500/30 bg-blue-500/10 text-blue-400">
                  <Workflow className="h-4 w-4" />
                </div>
                <h3 className="text-base font-semibold text-white">Animated Execution Flow</h3>
                <p className="mt-1.5 max-w-lg text-xs leading-relaxed text-zinc-400">
                  Play through multi-caller execution trees step by step. Outgoing requests flow in
                  blue while synchronous return paths trace back in emerald green.
                </p>
              </div>
              <Badge variant="info" className="hidden shrink-0 font-mono sm:inline-flex">
                REQ / RES
              </Badge>
            </div>

            {/* Mini visual waveform strip */}
            <div className="mt-6 flex flex-wrap items-center justify-between gap-3 rounded-xl border border-zinc-800/80 bg-zinc-950/80 px-4 py-3 font-mono text-[11px]">
              <div className="flex items-center gap-2">
                <span className="rounded bg-blue-500/15 px-2 py-0.5 text-blue-300">
                  handler() → service()
                </span>
                <span className="text-zinc-600">→</span>
                <span className="rounded bg-emerald-500/15 px-2 py-0.5 text-emerald-300">
                  return result
                </span>
              </div>
              <button
                type="button"
                onClick={() => onEnterStudio("execution-flow")}
                className="inline-flex items-center gap-1 text-blue-400 hover:text-blue-300 cursor-pointer"
              >
                Open Execution Flow
                <ArrowRight className="h-3.5 w-3.5 transition-transform group-hover:translate-x-0.5" />
              </button>
            </div>
          </div>

          {/* Card 2: Grounded Hybrid RAG */}
          <div className="group flex flex-col justify-between rounded-2xl border border-zinc-800/85 bg-[#101016]/90 p-6 transition-all hover:border-emerald-500/40 hover:shadow-[0_0_36px_-12px_rgba(34,197,94,0.28)]">
            <div>
              <div className="mb-3 inline-flex h-9 w-9 items-center justify-center rounded-lg border border-emerald-500/30 bg-emerald-500/10 text-emerald-400">
                <MessageSquareCode className="h-4 w-4" />
              </div>
              <h3 className="text-base font-semibold text-white">Grounded Hybrid RAG Chat</h3>
              <p className="mt-1.5 text-xs leading-relaxed text-zinc-400">
                Local Jina v2 embeddings, PostgreSQL FTS, and call-graph neighbors keep answers
                anchored to clickable line ranges.
              </p>
            </div>
            <div className="mt-6 space-y-2">
              <div className="flex flex-wrap gap-1.5 font-mono text-[10px]">
                <span className="rounded border border-emerald-500/30 bg-emerald-500/10 px-2 py-0.5 text-emerald-300">
                  app/auth.py:L14-L28
                </span>
                <span className="rounded border border-blue-500/30 bg-blue-500/10 px-2 py-0.5 text-blue-300">
                  Recall@K Verified
                </span>
              </div>
              <button
                type="button"
                onClick={() => onEnterStudio("chat")}
                className="inline-flex items-center gap-1 text-xs font-medium text-blue-400 hover:text-blue-300 cursor-pointer"
              >
                Open Codebase Chat
                <ArrowRight className="h-3.5 w-3.5 transition-transform group-hover:translate-x-0.5" />
              </button>
            </div>
          </div>

          {/* Card 3: Architecture Map */}
          <div className="group flex flex-col justify-between rounded-2xl border border-zinc-800/85 bg-[#101016]/90 p-6 transition-all hover:border-blue-500/40">
            <div>
              <div className="mb-3 inline-flex h-9 w-9 items-center justify-center rounded-lg border border-blue-500/30 bg-blue-500/10 text-blue-400">
                <Network className="h-4 w-4" />
              </div>
              <h3 className="text-base font-semibold text-white">Layered Architecture</h3>
              <p className="mt-1.5 text-xs leading-relaxed text-zinc-400">
                Group files into API, Services, Data, Core, and Tests modules with interactive
                cross-module edge inspection.
              </p>
            </div>
            <button
              type="button"
              onClick={() => onEnterStudio("architecture")}
              className="mt-6 inline-flex items-center gap-1 text-xs font-medium text-blue-400 hover:text-blue-300 cursor-pointer"
            >
              Open Architecture
              <ArrowRight className="h-3.5 w-3.5 transition-transform group-hover:translate-x-0.5" />
            </button>
          </div>

          {/* Card 4: Dependency Graph */}
          <div className="group flex flex-col justify-between rounded-2xl border border-zinc-800/85 bg-[#101016]/90 p-6 transition-all hover:border-emerald-500/40">
            <div>
              <div className="mb-3 inline-flex h-9 w-9 items-center justify-center rounded-lg border border-emerald-500/30 bg-emerald-500/10 text-emerald-400">
                <Share2 className="h-4 w-4" />
              </div>
              <h3 className="text-base font-semibold text-white">File Dependency Graph</h3>
              <p className="mt-1.5 text-xs leading-relaxed text-zinc-400">
                Inspect incoming dependents and outgoing imports per file with transparent
                statically_confirmed vs inferred markers.
              </p>
            </div>
            <button
              type="button"
              onClick={() => onEnterStudio("dependencies")}
              className="mt-6 inline-flex items-center gap-1 text-xs font-medium text-blue-400 hover:text-blue-300 cursor-pointer"
            >
              Open Dependencies
              <ArrowRight className="h-3.5 w-3.5 transition-transform group-hover:translate-x-0.5" />
            </button>
          </div>

          {/* Card 5: Code Explorer */}
          <div className="group flex flex-col justify-between rounded-2xl border border-zinc-800/85 bg-[#101016]/90 p-6 transition-all hover:border-zinc-700">
            <div>
              <div className="mb-3 inline-flex h-9 w-9 items-center justify-center rounded-lg border border-zinc-700 bg-zinc-800/80 text-zinc-200">
                <FolderTree className="h-4 w-4" />
              </div>
              <h3 className="text-base font-semibold text-white">IDE Code Explorer</h3>
              <p className="mt-1.5 text-xs leading-relaxed text-zinc-400">
                Instant folder/symbol tree filtering, line-highlighted source reading, and 1-click
                execution trace launches.
              </p>
            </div>
            <button
              type="button"
              onClick={() => onEnterStudio("explorer")}
              className="mt-6 inline-flex items-center gap-1 text-xs font-medium text-blue-400 hover:text-blue-300 cursor-pointer"
            >
              Open Code Explorer
              <ArrowRight className="h-3.5 w-3.5 transition-transform group-hover:translate-x-0.5" />
            </button>
          </div>

          {/* Card 6: Contribution Insights + Studio Dashboard (Full-width feature bar) */}
          <div className="group flex flex-col justify-between gap-4 rounded-2xl border border-zinc-800/85 bg-gradient-to-r from-[#101016] via-[#101016] to-emerald-950/15 p-6 transition-all hover:border-emerald-500/40 md:col-span-3 md:flex-row md:items-center">
            <div className="max-w-2xl space-y-1.5">
              <div className="flex items-center gap-2">
                <Sparkles className="h-4 w-4 text-emerald-400" />
                <h3 className="text-base font-semibold text-white">
                  Contribution Intelligence &amp; Impact Planner
                </h3>
                <Badge variant="success" className="font-mono text-[10px]">
                  Zero-Exec
                </Badge>
              </div>
              <p className="text-xs leading-relaxed text-zinc-400">
                Read <code className="text-zinc-200">CONTRIBUTING.md</code> guidelines and map any
                feature or bug description to relevant files, 1-hop incoming dependents, and exact
                related tests without running repository scripts.
              </p>
            </div>
            <Button
              variant="outline"
              onClick={() => onEnterStudio("contribution")}
              className="shrink-0"
            >
              Open Contribution Insights
              <ArrowRight className="h-3.5 w-3.5" />
            </Button>
          </div>
        </div>
      </section>

      {/* Connected End-to-End Pipeline */}
      <section
        id="workflow"
        className="border-y border-zinc-800/80 bg-[#0b0b10]/90 py-24"
      >
        <div className="mx-auto max-w-7xl px-4 sm:px-6 lg:px-8">
          <div className="mb-14 max-w-2xl">
            <Badge variant="default" className="mb-3 font-mono">
              VERIFIED PIPELINE
            </Badge>
            <h2 className="text-3xl font-bold tracking-tight text-white sm:text-4xl">
              From GitHub URL to commit-exact graph
            </h2>
            <p className="mt-3 text-sm leading-relaxed text-zinc-400">
              Every ingested repository tracks its HEAD commit SHA so files, Tree-sitter symbols,
              graph relationships, vectors, and AI answers remain strictly synchronized.
            </p>
          </div>

          <div className="grid gap-6 md:grid-cols-3">
            {PIPELINE_STEPS.map((item) => (
              <div
                key={item.step}
                className="relative rounded-2xl border border-zinc-800/85 bg-zinc-950/80 p-6 shadow-[inset_0_1px_0_rgba(255,255,255,0.03)]"
              >
                <div className="mb-4 inline-flex items-center gap-2 rounded-lg border border-blue-500/30 bg-blue-500/10 px-2.5 py-1 font-mono text-xs font-semibold text-blue-400">
                  STEP {item.step}
                </div>
                <h3 className="text-base font-semibold text-white">{item.title}</h3>
                <p className="mt-2 text-xs leading-relaxed text-zinc-400">{item.detail}</p>
                <ul className="mt-5 space-y-2.5 border-t border-zinc-800/80 pt-4 text-xs text-zinc-300">
                  {item.bullets.map((bullet) => (
                    <li key={bullet} className="flex items-center gap-2">
                      <CheckCircle2 className="h-3.5 w-3.5 shrink-0 text-emerald-400" />
                      <span>{bullet}</span>
                    </li>
                  ))}
                </ul>
              </div>
            ))}
          </div>
        </div>
      </section>

      {/* Security & Policy Console Split */}
      <section id="security" className="mx-auto max-w-7xl px-4 py-24 sm:px-6 lg:px-8">
        <div className="grid items-center gap-10 lg:grid-cols-12">
          <div className="space-y-5 lg:col-span-6">
            <Badge variant="success" className="font-mono">
              HARDENED BY DESIGN
            </Badge>
            <h2 className="text-3xl font-bold tracking-tight text-white sm:text-4xl">
              Untrusted code stays strictly read-only
            </h2>
            <p className="text-sm leading-relaxed text-zinc-400">
              RepoLens treats every cloned repository file, comment, and markdown document as
              untrusted data. No install script, hook, or test suite inside analyzed repositories is
              ever executed.
            </p>

            <div className="grid gap-3 pt-1 sm:grid-cols-2">
              <div className="rounded-xl border border-zinc-800/85 bg-zinc-900/45 p-4">
                <div className="flex items-center gap-2 text-xs font-semibold text-white">
                  <Lock className="h-3.5 w-3.5 text-blue-400" />
                  SSRF &amp; HTTP Security
                </div>
                <p className="mt-1.5 text-[11px] leading-relaxed text-zinc-400">
                  Canonical GitHub HTTPS checks, redirect blocking, `nosniff`, `DENY` framing, and
                  sanitized error logs.
                </p>
              </div>
              <div className="rounded-xl border border-zinc-800/85 bg-zinc-900/45 p-4">
                <div className="flex items-center gap-2 text-xs font-semibold text-white">
                  <Layers className="h-3.5 w-3.5 text-emerald-400" />
                  Production Docker Stack
                </div>
                <p className="mt-1.5 text-[11px] leading-relaxed text-zinc-400">
                  Packaged with non-root FastAPI + Alembic migrations, Nginx SPA proxy, and
                  PostgreSQL 16 + pgvector.
                </p>
              </div>
            </div>
          </div>

          <div className="lg:col-span-6">
            <div className="overflow-hidden rounded-2xl border border-zinc-800/90 bg-[#0b0b10] shadow-2xl">
              <div className="flex items-center justify-between border-b border-zinc-800/80 bg-zinc-950 px-4 py-2.5">
                <div className="flex items-center gap-2 font-mono text-[11px] text-zinc-400">
                  <Terminal className="h-3.5 w-3.5 text-emerald-400" />
                  repolens-security-policy.conf
                </div>
                <Badge variant="success" className="font-mono text-[10px]">
                  Verified
                </Badge>
              </div>
              <div className="divide-y divide-zinc-800/60 p-4 font-mono text-xs">
                {SECURITY_POLICIES.map((rule) => (
                  <div
                    key={rule.key}
                    className="flex flex-col justify-between gap-1 py-2.5 sm:flex-row sm:items-center"
                  >
                    <span className="text-zinc-500">{rule.key}</span>
                    <span className={rule.tone}>{rule.value}</span>
                  </div>
                ))}
              </div>
            </div>
          </div>
        </div>
      </section>

      {/* Atmospheric Final CTA Banner */}
      <section className="mx-auto max-w-7xl px-4 pb-24 sm:px-6 lg:px-8">
        <div className="relative overflow-hidden rounded-3xl border border-zinc-800/90 bg-gradient-to-br from-[#101423] via-[#101016] to-[#0a1b16] p-8 sm:p-12">
          <div className="pointer-events-none absolute -right-16 -top-16 h-64 w-64 rounded-full bg-blue-500/20 blur-[90px]" />
          <div className="pointer-events-none absolute -bottom-16 left-1/3 h-56 w-56 rounded-full bg-emerald-500/15 blur-[90px]" />

          <div className="relative flex flex-col items-start justify-between gap-6 lg:flex-row lg:items-center">
            <div className="max-w-xl">
              <h2 className="text-2xl font-bold tracking-tight text-white sm:text-3xl">
                See your codebase as a living system
              </h2>
              <p className="mt-2 text-sm leading-relaxed text-zinc-300/90">
                Open the RepoLens Studio Dashboard to inspect live telemetry, trace execution paths,
                and query architecture with line-verified citations.
              </p>
            </div>
            <div className="flex flex-wrap items-center gap-3">
              <Button variant="outline" size="lg" onClick={() => onEnterStudio("foundation")}>
                System Telemetry
              </Button>
              <Button variant="primary" size="lg" onClick={() => onEnterStudio("dashboard")}>
                <FileCode2 className="h-4 w-4" />
                Open RepoLens Studio
              </Button>
            </div>
          </div>
        </div>
      </section>

      {/* Modern Multi-Column Website Footer */}
      <footer className="border-t border-zinc-800/80 bg-[#070709] py-12">
        <div className="mx-auto grid max-w-7xl gap-8 px-4 text-xs text-zinc-500 sm:grid-cols-2 sm:px-6 lg:grid-cols-4 lg:px-8">
          <div className="space-y-2.5 sm:col-span-2">
            <div className="flex items-center gap-2.5">
              <div className="flex h-7 w-7 items-center justify-center rounded-md border border-blue-500/40 bg-blue-500/10 font-mono text-[11px] font-bold text-blue-400">
                RL
              </div>
              <span className="text-sm font-semibold text-zinc-100">RepoLens</span>
            </div>
            <p className="max-w-sm leading-relaxed text-zinc-400">
              Don&apos;t read the entire repository. Navigate it through static AST graphs,
              animated request/return flows, and grounded hybrid RAG.
            </p>
          </div>

          <div className="space-y-2.5">
            <p className="font-mono text-[10px] font-semibold uppercase tracking-wider text-zinc-400">
              Studio Workspace
            </p>
            <div className="flex flex-col items-start gap-1.5">
              <button
                type="button"
                onClick={() => onEnterStudio("dashboard")}
                className="hover:text-zinc-200 cursor-pointer"
              >
                Dashboard Overview
              </button>
              <button
                type="button"
                onClick={() => onEnterStudio("repositories")}
                className="hover:text-zinc-200 cursor-pointer"
              >
                Repositories &amp; AST
              </button>
              <button
                type="button"
                onClick={() => onEnterStudio("explorer")}
                className="hover:text-zinc-200 cursor-pointer"
              >
                Code Explorer
              </button>
              <button
                type="button"
                onClick={() => onEnterStudio("execution-flow")}
                className="hover:text-zinc-200 cursor-pointer"
              >
                Execution Flow
              </button>
            </div>
          </div>

          <div className="space-y-2.5">
            <p className="font-mono text-[10px] font-semibold uppercase tracking-wider text-zinc-400">
              Intelligence &amp; Safety
            </p>
            <div className="flex flex-col items-start gap-1.5">
              <button
                type="button"
                onClick={() => onEnterStudio("chat")}
                className="hover:text-zinc-200 cursor-pointer"
              >
                Codebase Chat (RAG)
              </button>
              <button
                type="button"
                onClick={() => onEnterStudio("contribution")}
                className="hover:text-zinc-200 cursor-pointer"
              >
                Contribution Insights
              </button>
              <button
                type="button"
                onClick={() => onEnterStudio("quality")}
                className="hover:text-zinc-200 cursor-pointer"
              >
                Quality &amp; Refactor
              </button>
              <button
                type="button"
                onClick={() => onEnterStudio("foundation")}
                className="hover:text-zinc-200 cursor-pointer"
              >
                System Health &amp; Schema
              </button>
            </div>
          </div>
        </div>
      </footer>
    </div>
  );
}
