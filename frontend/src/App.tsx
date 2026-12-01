import { useCallback, useEffect, useState } from "react";
import { Database, RefreshCw, Server, ShieldCheck } from "lucide-react";

import { CodebaseChatView } from "@/components/chat/CodebaseChatView";
import { ContributionInsightsView } from "@/components/contribution/ContributionInsightsView";
import { DashboardView } from "@/components/dashboard/DashboardView";
import { CodeExplorerView, type ExplorerTarget } from "@/components/explorer/CodeExplorerView";
import { AppShell, type WorkspaceTab } from "@/components/layout/AppShell";
import { RepositoriesView } from "@/components/repositories/RepositoriesView";
import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import { Card, CardContent, CardDescription, CardHeader, CardTitle } from "@/components/ui/card";
import { ArchitectureView } from "@/components/visualizations/ArchitectureView";
import { DependencyGraphView } from "@/components/visualizations/DependencyGraphView";
import { ExecutionFlowView } from "@/components/visualizations/ExecutionFlowView";
import { QualityAdvisorView } from "@/components/quality/QualityAdvisorView";
import { LandingPage } from "@/components/website/LandingPage";
import {
  type AppHealthResponse,
  type DatabaseHealthResponse,
  type RepositorySummary,
  getApiHealth,
  getDatabaseHealth,
  listRepositories,
} from "@/lib/api";

const SCHEMA_TABLES = [
  { name: "repositories", role: "Submitted GitHub repos, commit SHA, and analysis lifecycle" },
  { name: "repository_files", role: "Tracked source files, language tags, hashes, ignore flags" },
  { name: "code_symbols", role: "Files, modules, classes, functions, methods, and endpoints" },
  {
    name: "code_relationships",
    role: "Directed graph edges with statically_confirmed vs inferred confidence",
  },
  { name: "code_chunks", role: "Code/doc chunks with 768-dim pgvector + PostgreSQL FTS" },
  { name: "chat_sessions", role: "Repository-scoped conversation threads" },
  { name: "chat_messages", role: "User queries and grounded responses with line citations" },
];

export function App() {
  const [surface, setSurface] = useState<"website" | "studio">(() =>
    window.location.hash === "#studio" ? "studio" : "website"
  );
  const [activeTab, setActiveTab] = useState<WorkspaceTab>("dashboard");
  const [repositories, setRepositories] = useState<RepositorySummary[]>([]);
  const [selectedRepoId, setSelectedRepoId] = useState<string | null>(null);
  const [explorerTarget, setExplorerTarget] = useState<ExplorerTarget | null>(null);
  const [flowSymbolId, setFlowSymbolId] = useState<string | null>(null);

  const [apiHealth, setApiHealth] = useState<AppHealthResponse | null>(null);
  const [apiError, setApiError] = useState<string | null>(null);
  const [dbHealth, setDbHealth] = useState<DatabaseHealthResponse | null>(null);
  const [dbError, setDbError] = useState<string | null>(null);
  const [checking, setChecking] = useState(false);

  const refreshRepositories = useCallback(async () => {
    try {
      const resp = await listRepositories();
      setRepositories(resp.items);
      if (resp.items.length > 0) {
        setSelectedRepoId((prev) => prev ?? resp.items[0].id);
      }
    } catch {
      // Handled in individual views if backend is offline
    }
  }, []);

  useEffect(() => {
    void refreshRepositories();
    void getApiHealth()
      .then((res) => setApiHealth(res))
      .catch(() => setApiHealth(null));

    const onHashChange = () => {
      if (window.location.hash === "#studio") {
        setSurface("studio");
      } else if (window.location.hash === "#home" || window.location.hash === "") {
        setSurface("website");
      }
    };
    window.addEventListener("hashchange", onHashChange);
    return () => window.removeEventListener("hashchange", onHashChange);
  }, [refreshRepositories]);

  const handleEnterStudio = useCallback(
    (tab: WorkspaceTab = "dashboard", repoId?: string | null) => {
      if (repoId !== undefined) {
        setSelectedRepoId(repoId);
      }
      setActiveTab(tab);
      setSurface("studio");
      window.location.hash = "studio";
    },
    []
  );

  const handleBackHome = useCallback(() => {
    setSurface("website");
    window.location.hash = "home";
  }, []);

  const handleRepositoryCreatedFromHero = useCallback(
    async (created: RepositorySummary) => {
      setSelectedRepoId(created.id);
      await refreshRepositories();
    },
    [refreshRepositories]
  );

  const runHealthChecks = useCallback(async () => {
    setChecking(true);
    setApiError(null);
    setDbError(null);

    try {
      const api = await getApiHealth();
      setApiHealth(api);
    } catch (err) {
      setApiHealth(null);
      setApiError(err instanceof Error ? err.message : "Backend API unreachable");
    }

    try {
      const db = await getDatabaseHealth();
      setDbHealth(db);
    } catch (err) {
      setDbHealth(null);
      setDbError(err instanceof Error ? err.message : "Database probe failed");
    } finally {
      setChecking(false);
    }
  }, []);

  useEffect(() => {
    if (activeTab === "foundation") {
      void runHealthChecks();
    }
  }, [activeTab, runHealthChecks]);

  const handleOpenCodeExplorer = useCallback((target: ExplorerTarget) => {
    setExplorerTarget(target);
    setActiveTab("explorer");
  }, []);

  const handleOpenExecutionFlow = useCallback((symbolId: string) => {
    setFlowSymbolId(symbolId);
    setActiveTab("execution-flow");
  }, []);

  if (surface === "website") {
    return (
      <LandingPage
        repositories={repositories}
        apiHealth={apiHealth}
        onEnterStudio={handleEnterStudio}
        onRepositoryCreated={handleRepositoryCreatedFromHero}
      />
    );
  }

  return (
    <AppShell
      activeTab={activeTab}
      onTabChange={setActiveTab}
      repositories={repositories}
      selectedRepoId={selectedRepoId}
      onSelectRepo={(id) => setSelectedRepoId(id || null)}
      onBackHome={handleBackHome}
    >
      {activeTab === "dashboard" && (
        <DashboardView
          repositories={repositories}
          selectedRepoId={selectedRepoId}
          onSelectRepo={(id) => setSelectedRepoId(id)}
          onNavigateTab={setActiveTab}
          onOpenCodeExplorer={handleOpenCodeExplorer}
          onOpenExecutionFlow={handleOpenExecutionFlow}
          onRepositoriesChanged={refreshRepositories}
        />
      )}

      {activeTab === "repositories" && (
        <RepositoriesView
          externalSelectedRepoId={selectedRepoId}
          onSelectRepo={setSelectedRepoId}
          onRepositoriesUpdated={setRepositories}
        />
      )}

      {activeTab === "explorer" && (
        <CodeExplorerView
          repoId={selectedRepoId}
          target={explorerTarget}
          onOpenExecutionFlow={handleOpenExecutionFlow}
        />
      )}

      {activeTab === "architecture" && (
        <ArchitectureView repoId={selectedRepoId} onOpenCodeExplorer={handleOpenCodeExplorer} />
      )}

      {activeTab === "dependencies" && (
        <DependencyGraphView
          repoId={selectedRepoId}
          onOpenCodeExplorer={handleOpenCodeExplorer}
        />
      )}

      {activeTab === "execution-flow" && (
        <ExecutionFlowView
          repoId={selectedRepoId}
          initialSymbolId={flowSymbolId}
          onOpenCodeExplorer={handleOpenCodeExplorer}
        />
      )}

      {activeTab === "chat" && (
        <CodebaseChatView
          repoId={selectedRepoId}
          onOpenCodeExplorer={handleOpenCodeExplorer}
        />
      )}

      {activeTab === "contribution" && (
        <ContributionInsightsView
          repoId={selectedRepoId}
          onOpenCodeExplorer={handleOpenCodeExplorer}
          onOpenExecutionFlow={handleOpenExecutionFlow}
        />
      )}

      {activeTab === "quality" && (
        <QualityAdvisorView
          repoId={selectedRepoId}
          onOpenCodeExplorer={handleOpenCodeExplorer}
          onOpenExecutionFlow={handleOpenExecutionFlow}
        />
      )}

      {activeTab === "foundation" && (
        <div className="space-y-6">
          <div className="flex flex-col gap-3 rounded-lg border border-zinc-800/80 bg-gradient-to-r from-zinc-900/80 via-[#101014] to-blue-950/20 px-5 py-4 sm:flex-row sm:items-center sm:justify-between">
            <div>
              <div className="flex items-center gap-2">
                <h2 className="text-base font-semibold tracking-tight text-zinc-100">
                  Platform Health &amp; Security Baseline
                </h2>
                <Badge variant="info" className="font-mono text-[10px]">
                  Phases 1–7 Ready
                </Badge>
              </div>
              <p className="mt-1 text-xs text-zinc-400">
                Modular FastAPI monolith, PostgreSQL 16 + pgvector hybrid index, Tree-sitter static
                engine, and strict untrusted-code sandbox limits.
              </p>
            </div>
            <Button
              variant="outline"
              size="sm"
              onClick={() => void runHealthChecks()}
              disabled={checking}
            >
              <RefreshCw className={`h-3.5 w-3.5 ${checking ? "animate-spin" : ""}`} />
              {checking ? "Probing..." : "Re-check Telemetry"}
            </Button>
          </div>

          <div className="grid gap-4 md:grid-cols-3">
            <Card>
              <CardHeader>
                <div className="flex items-center justify-between">
                  <CardTitle className="flex items-center gap-2">
                    <Server className="h-4 w-4 text-blue-400" />
                    Backend API
                  </CardTitle>
                  {apiHealth ? (
                    <Badge variant="success">
                      <span className="h-1.5 w-1.5 rounded-full bg-emerald-400" />
                      Online
                    </Badge>
                  ) : (
                    <Badge variant="danger">Offline</Badge>
                  )}
                </div>
                <CardDescription>FastAPI liveness via /api/v1/health</CardDescription>
              </CardHeader>
              <CardContent className="space-y-2 text-xs">
                {apiHealth ? (
                  <>
                    <div className="flex justify-between rounded bg-zinc-950/70 px-2.5 py-1.5 text-zinc-300">
                      <span className="text-zinc-500">Service</span>
                      <span className="font-mono">
                        {apiHealth.app_name} v{apiHealth.version}
                      </span>
                    </div>
                    <div className="flex justify-between rounded bg-zinc-950/70 px-2.5 py-1.5 text-zinc-300">
                      <span className="text-zinc-500">Environment</span>
                      <span className="font-mono">{apiHealth.environment}</span>
                    </div>
                  </>
                ) : (
                  <p className="rounded bg-red-500/10 px-2.5 py-2 font-mono text-red-400">
                    {apiError ?? "Start backend on 127.0.0.1:8000 to verify"}
                  </p>
                )}
              </CardContent>
            </Card>

            <Card>
              <CardHeader>
                <div className="flex items-center justify-between">
                  <CardTitle className="flex items-center gap-2">
                    <Database className="h-4 w-4 text-emerald-400" />
                    PostgreSQL &amp; pgvector
                  </CardTitle>
                  {dbHealth?.status === "ok" ? (
                    <Badge variant="success">
                      <span className="h-1.5 w-1.5 rounded-full bg-emerald-400" />
                      Ready
                    </Badge>
                  ) : dbHealth?.status === "degraded" ? (
                    <Badge variant="warning">Degraded</Badge>
                  ) : (
                    <Badge variant="danger">Unavailable</Badge>
                  )}
                </div>
                <CardDescription>Readiness via /api/v1/health/db</CardDescription>
              </CardHeader>
              <CardContent className="space-y-2 text-xs">
                {dbHealth ? (
                  <>
                    <div className="flex justify-between rounded bg-zinc-950/70 px-2.5 py-1.5 text-zinc-300">
                      <span className="text-zinc-500">Connected</span>
                      <span className="font-mono">{String(dbHealth.connected)}</span>
                    </div>
                    <div className="flex justify-between rounded bg-zinc-950/70 px-2.5 py-1.5 text-zinc-300">
                      <span className="text-zinc-500">pgvector</span>
                      <span className="font-mono">{String(dbHealth.pgvector_enabled)}</span>
                    </div>
                  </>
                ) : (
                  <p className="rounded bg-zinc-950 px-2.5 py-2 font-mono text-zinc-400">
                    {dbError ?? "Run docker compose up -d postgres to connect"}
                  </p>
                )}
              </CardContent>
            </Card>

            <Card>
              <CardHeader>
                <div className="flex items-center justify-between">
                  <CardTitle className="flex items-center gap-2">
                    <ShieldCheck className="h-4 w-4 text-blue-400" />
                    Security Hardening
                  </CardTitle>
                  <Badge variant="info">Enforced</Badge>
                </div>
                <CardDescription>SSRF, traversal &amp; execution isolation</CardDescription>
              </CardHeader>
              <CardContent className="space-y-2 text-xs text-zinc-400">
                <div className="flex justify-between rounded bg-zinc-950/70 px-2.5 py-1.5">
                  <span className="text-zinc-500">Repo Execution</span>
                  <span className="font-mono text-emerald-400">Disabled (0-exec)</span>
                </div>
                <div className="flex justify-between rounded bg-zinc-950/70 px-2.5 py-1.5">
                  <span className="text-zinc-500">Caps</span>
                  <span className="font-mono text-zinc-300">200 MB · 512 KB · 300s</span>
                </div>
              </CardContent>
            </Card>
          </div>

          <Card>
            <CardHeader>
              <CardTitle>PostgreSQL Schema Inventory (Alembic 0001)</CardTitle>
              <CardDescription>
                Normalized commit-scoped storage across ingestion, code graphs, and hybrid RAG.
              </CardDescription>
            </CardHeader>
            <CardContent>
              <div className="grid gap-2 sm:grid-cols-2">
                {SCHEMA_TABLES.map((table) => (
                  <div
                    key={table.name}
                    className="flex flex-col justify-between gap-1 rounded-md border border-zinc-800/80 bg-zinc-950/60 px-3 py-2.5"
                  >
                    <span className="font-mono text-xs font-medium text-blue-400">
                      {table.name}
                    </span>
                    <span className="text-xs leading-snug text-zinc-400">{table.role}</span>
                  </div>
                ))}
              </div>
            </CardContent>
          </Card>
        </div>
      )}
    </AppShell>
  );
}

export default App;
