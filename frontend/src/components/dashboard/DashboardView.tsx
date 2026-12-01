import { type FormEvent, useCallback, useEffect, useMemo, useState } from "react";
import {
  Activity,
  ArrowRight,
  Braces,
  CheckCircle2,
  Database,
  ExternalLink,
  FileCode2,
  FlaskConical,
  FolderTree,
  Gauge,
  GitBranch,
  GitCommitHorizontal,
  LayoutDashboard,
  Loader2,
  MessageSquareCode,
  Network,
  Plus,
  RefreshCw,
  Server,
  Share2,
  ShieldCheck,
  Sparkles,
  Workflow,
} from "lucide-react";

import type { ExplorerTarget } from "@/components/explorer/CodeExplorerView";
import type { WorkspaceTab } from "@/components/layout/AppShell";
import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import { Card, CardContent, CardDescription, CardHeader, CardTitle } from "@/components/ui/card";
import { EmptyState } from "@/components/ui/empty-state";
import { Input } from "@/components/ui/input";
import {
  type AnalysisStatus,
  type AppHealthResponse,
  type ArchitectureOverviewResponse,
  type CodeKnowledgeGraphResponse,
  type ContributionOverviewResponse,
  type DatabaseHealthResponse,
  type RagStatusResponse,
  type RepositoryDetail,
  type RepositorySummary,
  getApiHealth,
  getContributionOverview,
  getDatabaseHealth,
  getRagStatus,
  getRepository,
  getRepositoryArchitecture,
  getRepositoryGraph,
  reanalyzeRepository,
  submitRepository,
  triggerRagIndexing,
} from "@/lib/api";
import { cn } from "@/lib/utils";

interface DashboardViewProps {
  repositories: RepositorySummary[];
  selectedRepoId: string | null;
  onSelectRepo: (repoId: string) => void;
  onNavigateTab: (tab: WorkspaceTab) => void;
  onOpenCodeExplorer: (target: ExplorerTarget) => void;
  onOpenExecutionFlow: (symbolId: string) => void;
  onRepositoriesChanged: () => Promise<void>;
}

const LANGUAGE_COLORS = [
  "bg-blue-500",
  "bg-emerald-500",
  "bg-violet-500",
  "bg-amber-400",
  "bg-cyan-400",
  "bg-rose-400",
  "bg-zinc-400",
];

function formatBytes(bytes: number): string {
  if (bytes < 1024) return `${bytes} B`;
  if (bytes < 1024 * 1024) return `${(bytes / 1024).toFixed(1)} KB`;
  return `${(bytes / (1024 * 1024)).toFixed(2)} MB`;
}

function statusBadgeVariant(status: AnalysisStatus) {
  switch (status) {
    case "ready":
      return "success" as const;
    case "failed":
      return "danger" as const;
    case "cloning":
    case "parsing":
    case "indexing":
      return "info" as const;
    default:
      return "warning" as const;
  }
}

export function DashboardView({
  repositories,
  selectedRepoId,
  onSelectRepo,
  onNavigateTab,
  onOpenCodeExplorer,
  onOpenExecutionFlow,
  onRepositoriesChanged,
}: DashboardViewProps) {
  const [repoDetail, setRepoDetail] = useState<RepositoryDetail | null>(null);
  const [graph, setGraph] = useState<CodeKnowledgeGraphResponse | null>(null);
  const [architecture, setArchitecture] = useState<ArchitectureOverviewResponse | null>(null);
  const [ragStatus, setRagStatus] = useState<RagStatusResponse | null>(null);
  const [contribution, setContribution] = useState<ContributionOverviewResponse | null>(null);
  const [apiHealth, setApiHealth] = useState<AppHealthResponse | null>(null);
  const [dbHealth, setDbHealth] = useState<DatabaseHealthResponse | null>(null);

  const [loading, setLoading] = useState(false);
  const [quickUrl, setQuickUrl] = useState("");
  const [submittingUrl, setSubmittingUrl] = useState(false);
  const [actionBusy, setActionBusy] = useState<string | null>(null);
  const [actionError, setActionError] = useState<string | null>(null);

  const loadDashboardData = useCallback(async () => {
    setActionError(null);
    const [apiRes, dbRes] = await Promise.all([
      getApiHealth().catch(() => null),
      getDatabaseHealth().catch(() => null),
    ]);
    setApiHealth(apiRes);
    setDbHealth(dbRes);

    if (!selectedRepoId) {
      setRepoDetail(null);
      setGraph(null);
      setArchitecture(null);
      setRagStatus(null);
      setContribution(null);
      return;
    }

    setLoading(true);
    try {
      const [detailRes, graphRes, archRes, ragRes, contribRes] = await Promise.all([
        getRepository(selectedRepoId).catch(() => null),
        getRepositoryGraph(selectedRepoId).catch(() => null),
        getRepositoryArchitecture(selectedRepoId).catch(() => null),
        getRagStatus(selectedRepoId).catch(() => null),
        getContributionOverview(selectedRepoId).catch(() => null),
      ]);
      setRepoDetail(detailRes);
      setGraph(graphRes);
      setArchitecture(archRes);
      setRagStatus(ragRes);
      setContribution(contribRes);
    } finally {
      setLoading(false);
    }
  }, [selectedRepoId]);

  useEffect(() => {
    void loadDashboardData();
  }, [loadDashboardData]);

  // Auto-refresh while active repo or any portfolio job is still ingesting/indexing.
  const hasActiveJobs = useMemo(
    () =>
      repositories.some((r) =>
        ["pending", "cloning", "parsing", "indexing"].includes(r.analysis_status)
      ),
    [repositories]
  );

  useEffect(() => {
    if (!hasActiveJobs) return;
    const timer = window.setInterval(() => {
      void onRepositoriesChanged();
      void loadDashboardData();
    }, 2500);
    return () => window.clearInterval(timer);
  }, [hasActiveJobs, loadDashboardData, onRepositoriesChanged]);

  const portfolioStats = useMemo(() => {
    const readyCount = repositories.filter((r) => r.analysis_status === "ready").length;
    const totalFiles = repositories.reduce((sum, r) => sum + r.total_files, 0);
    const totalBytes = repositories.reduce((sum, r) => sum + r.total_size_bytes, 0);
    return { readyCount, totalFiles, totalBytes };
  }, [repositories]);

  const languageEntries = useMemo(() => {
    if (!repoDetail) return [];
    const entries = Object.entries(repoDetail.language_breakdown).sort((a, b) => b[1] - a[1]);
    const total = entries.reduce((sum, [, count]) => sum + count, 0) || 1;
    return entries.map(([lang, count], idx) => ({
      lang,
      count,
      pct: Math.round((count / total) * 100),
      colorClass: LANGUAGE_COLORS[idx % LANGUAGE_COLORS.length],
    }));
  }, [repoDetail]);

  const symbolTypeEntries = useMemo(() => {
    if (!graph) return [];
    const entries = Object.entries(graph.stats.symbols_by_type).sort((a, b) => b[1] - a[1]);
    const maxCount = Math.max(...entries.map(([, c]) => c), 1);
    return entries.map(([type, count]) => ({
      type,
      count,
      widthPct: Math.max(6, Math.round((count / maxCount) * 100)),
    }));
  }, [graph]);

  const confidenceStats = useMemo(() => {
    const confirmed = graph?.stats.relationships_by_confidence.statically_confirmed ?? 0;
    const inferred = graph?.stats.relationships_by_confidence.inferred ?? 0;
    const total = confirmed + inferred;
    const confirmedPct = total > 0 ? Math.round((confirmed / total) * 100) : 0;
    return { confirmed, inferred, total, confirmedPct };
  }, [graph]);

  const handleQuickIngest = async (event: FormEvent) => {
    event.preventDefault();
    const url = quickUrl.trim();
    if (!url) return;
    setSubmittingUrl(true);
    setActionError(null);
    try {
      const created = await submitRepository(url);
      setQuickUrl("");
      await onRepositoriesChanged();
      onSelectRepo(created.id);
    } catch (err) {
      setActionError(err instanceof Error ? err.message : "Failed to submit repository");
    } finally {
      setSubmittingUrl(false);
    }
  };

  const handleReanalyze = async () => {
    if (!selectedRepoId) return;
    setActionBusy("reanalyze");
    setActionError(null);
    try {
      await reanalyzeRepository(selectedRepoId);
      await onRepositoriesChanged();
      await loadDashboardData();
    } catch (err) {
      setActionError(err instanceof Error ? err.message : "Failed to trigger re-analysis");
    } finally {
      setActionBusy(null);
    }
  };

  const handleIndexRag = async () => {
    if (!selectedRepoId) return;
    setActionBusy("rag");
    setActionError(null);
    try {
      await triggerRagIndexing(selectedRepoId);
      await loadDashboardData();
    } catch (err) {
      setActionError(err instanceof Error ? err.message : "Failed to trigger RAG indexing");
    } finally {
      setActionBusy(null);
    }
  };

  return (
    <div className="space-y-6">
      {/* Portfolio Header & Quick Repository Ingest */}
      <div className="grid gap-5 lg:grid-cols-12">
        <Card className="border-zinc-800/90 bg-gradient-to-br from-[#111118] via-[#111116] to-blue-950/20 lg:col-span-7">
          <CardHeader className="border-b-0 pb-2">
            <div className="flex flex-wrap items-center justify-between gap-2">
              <div className="flex items-center gap-2.5">
                <div className="flex h-8 w-8 items-center justify-center rounded-lg border border-blue-500/30 bg-blue-500/10 text-blue-400">
                  <LayoutDashboard className="h-4 w-4" />
                </div>
                <CardTitle>Workspace Command Center</CardTitle>
              </div>
              <div className="flex items-center gap-2">
                <Badge variant={apiHealth ? "success" : "danger"} className="font-mono text-[10px]">
                  <Server className="h-3 w-3" />
                  {apiHealth ? "API Online" : "API Offline"}
                </Badge>
                <Badge
                  variant={dbHealth?.status === "ok" ? "success" : "warning"}
                  className="font-mono text-[10px]"
                >
                  <Database className="h-3 w-3" />
                  {dbHealth?.pgvector_enabled ? "pgvector Ready" : "DB Check"}
                </Badge>
              </div>
            </div>
            <CardDescription className="pt-1">
              Real-time repository telemetry across AST symbols, knowledge graphs, RAG chunks, and
              onboarding intelligence.
            </CardDescription>
          </CardHeader>
          <CardContent className="grid grid-cols-1 gap-3 pt-2 sm:grid-cols-3">
            <div className="rounded-lg border border-zinc-800/80 bg-zinc-950/75 px-4 py-3">
              <p className="text-[11px] font-medium uppercase tracking-wider text-zinc-500">
                Ingested Repos
              </p>
              <p className="mt-1.5 font-mono text-xl font-semibold tracking-tight tabular-nums text-white">
                {repositories.length}
                <span className="ml-1.5 text-xs font-normal text-emerald-400">
                  ({portfolioStats.readyCount} ready)
                </span>
              </p>
            </div>
            <div className="rounded-lg border border-zinc-800/80 bg-zinc-950/75 px-4 py-3">
              <p className="text-[11px] font-medium uppercase tracking-wider text-zinc-500">
                Tracked Files
              </p>
              <p className="mt-1.5 font-mono text-xl font-semibold tracking-tight tabular-nums text-white">
                {portfolioStats.totalFiles.toLocaleString()}
              </p>
            </div>
            <div className="rounded-lg border border-zinc-800/80 bg-zinc-950/75 px-4 py-3">
              <p className="text-[11px] font-medium uppercase tracking-wider text-zinc-500">
                Indexed Footprint
              </p>
              <p className="mt-1.5 font-mono text-xl font-semibold tracking-tight tabular-nums text-white">
                {formatBytes(portfolioStats.totalBytes)}
              </p>
            </div>
          </CardContent>
        </Card>

        <Card className="lg:col-span-5">
          <CardHeader className="border-b-0 pb-2">
            <CardTitle className="flex items-center gap-2">
              <Plus className="h-4 w-4 text-blue-400" />
              Quick Ingest Repository
            </CardTitle>
            <CardDescription className="pt-1">
              Add any public GitHub URL (`https://github.com/owner/repo`) into the 0-exec pipeline.
            </CardDescription>
          </CardHeader>
          <CardContent className="space-y-3 pt-2">
            <form onSubmit={(e) => void handleQuickIngest(e)} className="flex gap-2">
              <Input
                value={quickUrl}
                onChange={(e) => setQuickUrl(e.target.value)}
                placeholder="https://github.com/pallets/flask"
                aria-label="Quick GitHub URL"
                className="font-mono text-xs"
              />
              <Button
                type="submit"
                variant="primary"
                disabled={submittingUrl || !quickUrl.trim()}
                className="shrink-0"
              >
                {submittingUrl ? <Loader2 className="h-3.5 w-3.5 animate-spin" /> : "Ingest"}
              </Button>
            </form>
            <div className="flex flex-wrap items-center justify-between gap-2 text-[11px] text-zinc-500">
              <div className="flex items-center gap-1.5">
                <ShieldCheck className="h-3.5 w-3.5 text-emerald-400" />
                <span>SSRF &amp; symlink guarded · 200 MB cap</span>
              </div>
              <button
                type="button"
                onClick={() => onNavigateTab("repositories")}
                className="font-medium text-blue-400 hover:underline cursor-pointer"
              >
                Manage All →
              </button>
            </div>
            {actionError && (
              <p className="rounded border border-red-500/30 bg-red-500/10 px-2.5 py-1.5 font-mono text-[11px] text-red-400">
                {actionError}
              </p>
            )}
          </CardContent>
        </Card>
      </div>

      {/* Active Repository Telemetry */}
      {!repoDetail ? (
        <EmptyState
          icon={GitBranch}
          title="No Repository Selected Yet"
          description="Ingest a public GitHub repository above or pick an existing repository below to populate live AST metrics, module topology, and RAG readiness."
          action={
            <Button variant="primary" onClick={() => onNavigateTab("repositories")}>
              Go to Repositories
              <ArrowRight className="h-3.5 w-3.5" />
            </Button>
          }
        />
      ) : (
        <>
          {/* Active Repo Banner & Action Bar */}
          <Card>
            <CardContent className="flex flex-col justify-between gap-4 py-5 lg:flex-row lg:items-center">
              <div className="min-w-0 space-y-1.5">
                <div className="flex flex-wrap items-center gap-2.5">
                  <h2 className="truncate font-mono text-lg font-semibold tracking-tight text-white">
                    {repoDetail.full_name}
                  </h2>
                  <Badge variant={statusBadgeVariant(repoDetail.analysis_status)}>
                    {["pending", "cloning", "parsing", "indexing"].includes(
                      repoDetail.analysis_status
                    ) && <Loader2 className="h-3 w-3 animate-spin" />}
                    {repoDetail.analysis_status}
                  </Badge>
                  {repoDetail.primary_language && (
                    <Badge variant="info" className="font-mono">
                      {repoDetail.primary_language}
                    </Badge>
                  )}
                </div>
                {repoDetail.description && (
                  <p className="line-clamp-1 text-xs text-zinc-400">{repoDetail.description}</p>
                )}
                <div className="flex flex-wrap items-center gap-4 font-mono text-[11px] text-zinc-500">
                  <span className="inline-flex items-center gap-1">
                    <GitBranch className="h-3 w-3" />
                    {repoDetail.default_branch}
                  </span>
                  {repoDetail.analyzed_commit_sha && (
                    <span className="inline-flex items-center gap-1 text-zinc-400">
                      <GitCommitHorizontal className="h-3 w-3" />
                      {repoDetail.analyzed_commit_sha.slice(0, 10)}
                    </span>
                  )}
                  {repoDetail.last_analyzed_at && (
                    <span>
                      Updated {new Date(repoDetail.last_analyzed_at).toLocaleString()}
                    </span>
                  )}
                </div>
              </div>

              <div className="flex flex-wrap items-center gap-2">
                <Button size="sm" variant="outline" onClick={() => onNavigateTab("explorer")}>
                  <FolderTree className="h-3.5 w-3.5 text-blue-400" />
                  Code Explorer
                </Button>
                <Button
                  size="sm"
                  variant="outline"
                  onClick={() => onNavigateTab("execution-flow")}
                >
                  <Workflow className="h-3.5 w-3.5 text-blue-400" />
                  Execution Flow
                </Button>
                <Button size="sm" variant="outline" onClick={() => onNavigateTab("chat")}>
                  <MessageSquareCode className="h-3.5 w-3.5 text-emerald-400" />
                  Ask AI
                </Button>
                <Button
                  size="sm"
                  variant="outline"
                  onClick={() => onNavigateTab("contribution")}
                >
                  <Sparkles className="h-3.5 w-3.5 text-blue-400" />
                  Plan Task
                </Button>
                <Button size="sm" variant="outline" onClick={() => onNavigateTab("quality")}>
                  <Gauge className="h-3.5 w-3.5 text-emerald-400" />
                  Quality Audit
                </Button>
                <Button
                  size="sm"
                  variant="secondary"
                  disabled={actionBusy !== null}
                  onClick={() => void handleReanalyze()}
                >
                  <RefreshCw
                    className={cn(
                      "h-3.5 w-3.5",
                      (actionBusy === "reanalyze" || loading) && "animate-spin"
                    )}
                  />
                  Refresh
                </Button>
              </div>
            </CardContent>
          </Card>

          {/* 4 Core KPI Cards */}
          <div className="grid gap-5 sm:grid-cols-2 xl:grid-cols-4">
            <Card className="p-5">
              <div className="flex items-center justify-between">
                <span className="text-[11px] font-medium uppercase tracking-wider text-zinc-400">
                  Tracked Source Files
                </span>
                <div className="flex h-8 w-8 items-center justify-center rounded-lg border border-blue-500/25 bg-blue-500/10 text-blue-400">
                  <FileCode2 className="h-4 w-4" />
                </div>
              </div>
              <p className="mt-3 font-mono text-3xl font-semibold tracking-tight tabular-nums text-white">
                {repoDetail.total_files.toLocaleString()}
              </p>
              <p className="mt-1.5 font-mono text-[11px] text-zinc-500">
                {formatBytes(repoDetail.total_size_bytes)} · {repoDetail.ignored_files_count} ignored
              </p>
            </Card>

            <Card className="p-5">
              <div className="flex items-center justify-between">
                <span className="text-[11px] font-medium uppercase tracking-wider text-zinc-400">
                  AST Symbols Indexed
                </span>
                <div className="flex h-8 w-8 items-center justify-center rounded-lg border border-emerald-500/25 bg-emerald-500/10 text-emerald-400">
                  <Braces className="h-4 w-4" />
                </div>
              </div>
              <p className="mt-3 font-mono text-3xl font-semibold tracking-tight tabular-nums text-white">
                {(graph?.stats.total_symbols ?? 0).toLocaleString()}
              </p>
              <p className="mt-1.5 font-mono text-[11px] text-zinc-500">
                {(graph?.stats.symbols_by_type.endpoint ?? 0)} endpoints ·{" "}
                {(graph?.stats.symbols_by_type.class ?? 0)} classes ·{" "}
                {(graph?.stats.symbols_by_type.function ?? 0)} funcs
              </p>
            </Card>

            <Card className="p-5">
              <div className="flex items-center justify-between">
                <span className="text-[11px] font-medium uppercase tracking-wider text-zinc-400">
                  Graph Edges &amp; Precision
                </span>
                <div className="flex h-8 w-8 items-center justify-center rounded-lg border border-blue-500/25 bg-blue-500/10 text-blue-400">
                  <Share2 className="h-4 w-4" />
                </div>
              </div>
              <p className="mt-3 font-mono text-3xl font-semibold tracking-tight tabular-nums text-white">
                {confidenceStats.total.toLocaleString()}
              </p>
              <div className="mt-2 space-y-1.5">
                <div className="h-1.5 w-full overflow-hidden rounded-full bg-zinc-800">
                  <div
                    className="h-full rounded-full bg-emerald-500 transition-all"
                    style={{ width: `${confidenceStats.confirmedPct}%` }}
                  />
                </div>
                <p className="font-mono text-[11px] text-zinc-500">
                  {confidenceStats.confirmed} confirmed ({confidenceStats.confirmedPct}%) ·{" "}
                  {confidenceStats.inferred} inferred
                </p>
              </div>
            </Card>

            <Card className="p-5">
              <div className="flex items-center justify-between">
                <span className="text-[11px] font-medium uppercase tracking-wider text-zinc-400">
                  Hybrid RAG &amp; Tests
                </span>
                <div className="flex h-8 w-8 items-center justify-center rounded-lg border border-emerald-500/25 bg-emerald-500/10 text-emerald-400">
                  <Activity className="h-4 w-4" />
                </div>
              </div>
              <div className="mt-3 flex items-baseline justify-between gap-2">
                <p className="font-mono text-3xl font-semibold tracking-tight tabular-nums text-white">
                  {(ragStatus?.indexed_chunks ?? 0).toLocaleString()}
                </p>
                {ragStatus?.ready ? (
                  <Badge variant="success">Indexed</Badge>
                ) : (
                  <Button
                    size="sm"
                    variant="outline"
                    disabled={actionBusy === "rag"}
                    onClick={() => void handleIndexRag()}
                    className="h-6 px-2 text-[11px]"
                  >
                    {actionBusy === "rag" ? "Indexing..." : "Index RAG"}
                  </Button>
                )}
              </div>
              <p className="mt-1.5 font-mono text-[11px] text-zinc-500">
                {contribution?.test_files.length ?? 0} test files ·{" "}
                {ragStatus?.groq_configured || ragStatus?.gemini_fallback_configured
                  ? "LLM Ready"
                  : "Graph Mode"}
              </p>
            </Card>
          </div>

          {/* Analytics Row: Languages & Symbol Breakdown */}
          <div className="grid gap-5 lg:grid-cols-12">
            <Card className="lg:col-span-6">
              <CardHeader className="py-3">
                <div className="flex items-center justify-between">
                  <CardTitle className="text-xs uppercase tracking-wider text-zinc-300">
                    Language Footprint
                  </CardTitle>
                  <span className="font-mono text-[11px] text-zinc-500">
                    {languageEntries.length} detected
                  </span>
                </div>
              </CardHeader>
              <CardContent className="space-y-4">
                {languageEntries.length === 0 ? (
                  <p className="py-6 text-center text-xs text-zinc-500">
                    No tracked source languages detected yet.
                  </p>
                ) : (
                  <>
                    <div className="flex h-2.5 w-full overflow-hidden rounded-full bg-zinc-900">
                      {languageEntries.map((entry) => (
                        <div
                          key={entry.lang}
                          className={entry.colorClass}
                          style={{ width: `${Math.max(entry.pct, 2)}%` }}
                          title={`${entry.lang}: ${entry.count} files (${entry.pct}%)`}
                        />
                      ))}
                    </div>
                    <div className="grid gap-2 sm:grid-cols-2">
                      {languageEntries.map((entry) => (
                        <div
                          key={entry.lang}
                          className="flex items-center justify-between rounded-md border border-zinc-800/80 bg-zinc-950/60 px-3 py-2 text-xs"
                        >
                          <span className="flex items-center gap-2 font-mono text-zinc-200">
                            <span className={cn("h-2.5 w-2.5 rounded-full", entry.colorClass)} />
                            {entry.lang}
                          </span>
                          <span className="font-mono text-[11px] tabular-nums text-zinc-400">
                            {entry.count} ({entry.pct}%)
                          </span>
                        </div>
                      ))}
                    </div>
                  </>
                )}
              </CardContent>
            </Card>

            <Card className="lg:col-span-6">
              <CardHeader className="py-3">
                <div className="flex items-center justify-between">
                  <CardTitle className="text-xs uppercase tracking-wider text-zinc-300">
                    AST Symbol &amp; Relationship Distribution
                  </CardTitle>
                  <button
                    type="button"
                    onClick={() => onNavigateTab("dependencies")}
                    className="font-mono text-[11px] text-blue-400 hover:underline cursor-pointer"
                  >
                    Open Graph →
                  </button>
                </div>
              </CardHeader>
              <CardContent className="space-y-4">
                {symbolTypeEntries.length === 0 ? (
                  <p className="py-6 text-center text-xs text-zinc-500">
                    No parsed AST symbols yet. Run Parse AST from Repositories.
                  </p>
                ) : (
                  <div className="space-y-2.5">
                    {symbolTypeEntries.slice(0, 5).map((item) => (
                      <div key={item.type} className="space-y-1">
                        <div className="flex justify-between font-mono text-[11px]">
                          <span className="uppercase text-zinc-300">{item.type}</span>
                          <span className="tabular-nums text-zinc-400">{item.count}</span>
                        </div>
                        <div className="h-1.5 w-full overflow-hidden rounded-full bg-zinc-900">
                          <div
                            className="h-full rounded-full bg-blue-500"
                            style={{ width: `${item.widthPct}%` }}
                          />
                        </div>
                      </div>
                    ))}
                  </div>
                )}

                {graph && Object.keys(graph.stats.relationships_by_type).length > 0 && (
                  <div className="flex flex-wrap gap-2 border-t border-zinc-800/80 pt-3">
                    {Object.entries(graph.stats.relationships_by_type).map(([relType, count]) => (
                      <Badge key={relType} variant="default" className="font-mono">
                        {relType}: {count}
                      </Badge>
                    ))}
                  </div>
                )}
              </CardContent>
            </Card>
          </div>

          {/* Operational Row: Architectural Modules & Starter Entry Points */}
          <div className="grid gap-5 lg:grid-cols-12">
            <Card className="lg:col-span-6">
              <CardHeader className="py-3">
                <div className="flex items-center justify-between">
                  <CardTitle className="flex items-center gap-2 text-xs uppercase tracking-wider text-zinc-300">
                    <Network className="h-3.5 w-3.5 text-blue-400" />
                    Architectural Modules ({architecture?.modules.length ?? 0})
                  </CardTitle>
                  <button
                    type="button"
                    onClick={() => onNavigateTab("architecture")}
                    className="font-mono text-[11px] text-blue-400 hover:underline cursor-pointer"
                  >
                    Visualize Layers →
                  </button>
                </div>
              </CardHeader>
              <CardContent className="space-y-2">
                {!architecture || architecture.modules.length === 0 ? (
                  <p className="py-6 text-center text-xs text-zinc-500">
                    No architectural modules extracted yet.
                  </p>
                ) : (
                  architecture.modules.slice(0, 6).map((mod) => (
                    <div
                      key={mod.module_key}
                      className="flex items-center justify-between gap-3 rounded-md border border-zinc-800/80 bg-zinc-950/70 px-3 py-2"
                    >
                      <div className="min-w-0">
                        <div className="flex items-center gap-2">
                          <span className="truncate font-mono text-xs font-medium text-zinc-100">
                            {mod.label}
                          </span>
                          <Badge variant="info" className="text-[10px]">
                            {mod.role}
                          </Badge>
                        </div>
                        <p className="mt-0.5 font-mono text-[10px] text-zinc-500">
                          {mod.file_count} files · {mod.symbol_count} symbols
                        </p>
                      </div>
                      <div className="flex shrink-0 items-center gap-2 font-mono text-[10px]">
                        <span className="text-emerald-400">{mod.incoming_edge_count} in</span>
                        <span className="text-zinc-600">/</span>
                        <span className="text-blue-400">{mod.outgoing_edge_count} out</span>
                      </div>
                    </div>
                  ))
                )}
              </CardContent>
            </Card>

            <Card className="lg:col-span-6">
              <CardHeader className="py-3">
                <div className="flex items-center justify-between">
                  <CardTitle className="flex items-center gap-2 text-xs uppercase tracking-wider text-zinc-300">
                    <Workflow className="h-3.5 w-3.5 text-emerald-400" />
                    Starter Entry Points &amp; Onboarding
                  </CardTitle>
                  <div className="flex items-center gap-2">
                    {contribution?.has_contributing_guide && (
                      <Badge variant="success" className="text-[10px]">
                        <CheckCircle2 className="h-3 w-3" />
                        CONTRIBUTING.md
                      </Badge>
                    )}
                    <Badge variant="default" className="font-mono text-[10px]">
                      <FlaskConical className="h-3 w-3 text-emerald-400" />
                      {contribution?.test_files.length ?? 0} tests
                    </Badge>
                  </div>
                </div>
              </CardHeader>
              <CardContent className="space-y-2">
                {!contribution || contribution.starter_entry_points.length === 0 ? (
                  <p className="py-6 text-center text-xs text-zinc-500">
                    No callable entry points discovered yet.
                  </p>
                ) : (
                  contribution.starter_entry_points.slice(0, 6).map((ep) => (
                    <div
                      key={ep.symbol_id}
                      className="flex items-center justify-between gap-2 rounded-md border border-zinc-800/80 bg-zinc-950/70 px-3 py-2"
                    >
                      <div className="min-w-0">
                        <div className="flex items-center gap-2">
                          <span className="truncate font-mono text-xs font-medium text-blue-300">
                            {ep.name}
                          </span>
                          <Badge variant="default" className="font-mono text-[9px]">
                            {ep.symbol_type}
                          </Badge>
                        </div>
                        <p className="truncate font-mono text-[10px] text-zinc-500">
                          {ep.file_path}:L{ep.start_line}
                        </p>
                      </div>
                      <div className="flex shrink-0 items-center gap-1.5">
                        <Button
                          size="sm"
                          variant="ghost"
                          className="h-7 px-2 text-[11px]"
                          onClick={() =>
                            onOpenCodeExplorer({
                              filePath: ep.file_path,
                              startLine: ep.start_line,
                              endLine: ep.end_line,
                              symbolId: ep.symbol_id,
                            })
                          }
                        >
                          <ExternalLink className="h-3 w-3" />
                          Code
                        </Button>
                        <Button
                          size="sm"
                          variant="outline"
                          className="h-7 px-2 text-[11px]"
                          onClick={() => onOpenExecutionFlow(ep.symbol_id)}
                        >
                          <Workflow className="h-3 w-3 text-blue-400" />
                          Flow
                        </Button>
                      </div>
                    </div>
                  ))
                )}
              </CardContent>
            </Card>
          </div>
        </>
      )}

      {/* All Registered Repositories Inventory Table */}
      {repositories.length > 0 && (
        <Card>
          <CardHeader className="py-3">
            <div className="flex items-center justify-between">
              <CardTitle className="text-xs uppercase tracking-wider text-zinc-300">
                Registered Repositories ({repositories.length})
              </CardTitle>
              <span className="text-[11px] text-zinc-500">Click any row to switch focus</span>
            </div>
          </CardHeader>
          <CardContent className="p-0">
            <div className="divide-y divide-zinc-800/70">
              {repositories.map((repo) => {
                const isSelected = repo.id === selectedRepoId;
                return (
                  <button
                    key={repo.id}
                    type="button"
                    onClick={() => onSelectRepo(repo.id)}
                    className={cn(
                      "flex w-full flex-wrap items-center justify-between gap-3 px-5 py-3 text-left text-xs transition-colors cursor-pointer",
                      isSelected
                        ? "bg-blue-500/10 text-zinc-100"
                        : "text-zinc-300 hover:bg-zinc-900/60"
                    )}
                  >
                    <div className="flex min-w-0 items-center gap-3">
                      <span
                        className={cn(
                          "h-2 w-2 shrink-0 rounded-full",
                          repo.analysis_status === "ready"
                            ? "bg-emerald-400"
                            : repo.analysis_status === "failed"
                              ? "bg-red-400"
                              : "bg-blue-400 animate-pulse"
                        )}
                      />
                      <span className="truncate font-mono font-medium">{repo.full_name}</span>
                      {repo.primary_language && (
                        <Badge variant="default" className="font-mono text-[10px]">
                          {repo.primary_language}
                        </Badge>
                      )}
                    </div>
                    <div className="flex items-center gap-4 font-mono text-[11px] text-zinc-400">
                      <span>{repo.total_files} files</span>
                      <span>{formatBytes(repo.total_size_bytes)}</span>
                      <Badge variant={statusBadgeVariant(repo.analysis_status)}>
                        {repo.analysis_status}
                      </Badge>
                    </div>
                  </button>
                );
              })}
            </div>
          </CardContent>
        </Card>
      )}
    </div>
  );
}
