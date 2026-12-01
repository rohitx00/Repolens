import { type FormEvent, useCallback, useEffect, useMemo, useState } from "react";
import {
  ArrowDownLeft,
  ArrowUpRight,
  Braces,
  FileCode2,
  GitBranch,
  GitCommitHorizontal,
  Loader2,
  RefreshCw,
  Search,
  Trash2,
} from "lucide-react";

import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import { Card, CardContent, CardDescription, CardHeader, CardTitle } from "@/components/ui/card";
import { Input } from "@/components/ui/input";
import {
  type AnalysisStatus,
  type CodeSymbol,
  type GraphStats,
  type RepositoryDetail,
  type RepositoryFile,
  type RepositoryFileContent,
  type RepositorySummary,
  type SymbolDetailResponse,
  deleteRepository,
  getRepository,
  getRepositoryFileContent,
  getRepositoryGraph,
  getSymbolDetail,
  listRepositories,
  listRepositoryFiles,
  listRepositorySymbols,
  reanalyzeRepository,
  submitRepository,
  triggerStaticAnalysis,
} from "@/lib/api";

const ACTIVE_STATUSES = new Set<AnalysisStatus>(["pending", "cloning", "parsing", "indexing"]);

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
    case "indexing":
    case "parsing":
      return "info" as const;
    default:
      return "warning" as const;
  }
}

interface RepositoriesViewProps {
  externalSelectedRepoId?: string | null;
  onSelectRepo?: (repoId: string | null) => void;
  onRepositoriesUpdated?: (repos: RepositorySummary[]) => void;
}

export function RepositoriesView({
  externalSelectedRepoId,
  onSelectRepo,
  onRepositoriesUpdated,
}: RepositoriesViewProps = {}) {
  const [repos, setRepos] = useState<RepositorySummary[]>([]);
  const [repoUrl, setRepoUrl] = useState("");
  const [submitting, setSubmitting] = useState(false);
  const [submitError, setSubmitError] = useState<string | null>(null);

  const [internalSelectedRepoId, setInternalSelectedRepoId] = useState<string | null>(null);
  const selectedRepoId =
    externalSelectedRepoId !== undefined ? externalSelectedRepoId : internalSelectedRepoId;

  const setSelectedRepoId = useCallback(
    (id: string | null) => {
      setInternalSelectedRepoId(id);
      onSelectRepo?.(id);
    },
    [onSelectRepo]
  );

  const [selectedDetail, setSelectedDetail] = useState<RepositoryDetail | null>(null);
  const [inspectorTab, setInspectorTab] = useState<"files" | "symbols">("files");

  const [files, setFiles] = useState<RepositoryFile[]>([]);
  const [includeIgnored, setIncludeIgnored] = useState(false);
  const [languageFilter, setLanguageFilter] = useState<string | null>(null);
  const [searchQuery, setSearchQuery] = useState("");

  const [symbols, setSymbols] = useState<CodeSymbol[]>([]);
  const [symbolCounts, setSymbolCounts] = useState<Record<string, number>>({});
  const [graphStats, setGraphStats] = useState<GraphStats | null>(null);
  const [symbolTypeFilter, setSymbolTypeFilter] = useState<string | null>(null);
  const [symbolSearch, setSymbolSearch] = useState("");
  const [selectedSymbolDetail, setSelectedSymbolDetail] = useState<SymbolDetailResponse | null>(
    null
  );
  const [highlightLines, setHighlightLines] = useState<{ start: number; end: number } | null>(null);

  const [fileContent, setFileContent] = useState<RepositoryFileContent | null>(null);
  const [contentError, setContentError] = useState<string | null>(null);
  const [loadingContent, setLoadingContent] = useState(false);

  const loadRepositories = useCallback(async () => {
    try {
      const data = await listRepositories();
      setRepos(data.items);
      onRepositoriesUpdated?.(data.items);
      if (data.items.length > 0 && !selectedRepoId) {
        setSelectedRepoId(data.items[0].id);
      }
    } catch (err) {
      setSubmitError(err instanceof Error ? err.message : "Failed to load repositories");
    }
  }, [selectedRepoId, onRepositoriesUpdated, setSelectedRepoId]);

  const loadSelectedDetails = useCallback(async () => {
    if (!selectedRepoId) {
      setSelectedDetail(null);
      setFiles([]);
      setSymbols([]);
      setGraphStats(null);
      return;
    }

    try {
      const [detail, filesResp, symbolsResp, graphResp] = await Promise.all([
        getRepository(selectedRepoId),
        listRepositoryFiles(selectedRepoId, {
          includeIgnored,
          language: languageFilter,
          search: searchQuery,
        }),
        listRepositorySymbols(selectedRepoId, {
          symbolType: symbolTypeFilter,
          search: symbolSearch,
        }),
        getRepositoryGraph(selectedRepoId),
      ]);
      setSelectedDetail(detail);
      setFiles(filesResp.items);
      setSymbols(symbolsResp.items);
      setSymbolCounts(symbolsResp.counts_by_type);
      setGraphStats(graphResp.stats);
    } catch {
      setSelectedDetail(null);
      setFiles([]);
      setSymbols([]);
      setGraphStats(null);
    }
  }, [
    selectedRepoId,
    includeIgnored,
    languageFilter,
    searchQuery,
    symbolTypeFilter,
    symbolSearch,
  ]);

  useEffect(() => {
    void loadRepositories();
  }, [loadRepositories]);

  useEffect(() => {
    void loadSelectedDetails();
  }, [loadSelectedDetails]);

  const hasActiveJobs = useMemo(
    () => repos.some((repo) => ACTIVE_STATUSES.has(repo.analysis_status)),
    [repos]
  );

  useEffect(() => {
    if (!hasActiveJobs) return;
    const timer = window.setInterval(() => {
      void loadRepositories();
      void loadSelectedDetails();
    }, 2000);
    return () => window.clearInterval(timer);
  }, [hasActiveJobs, loadRepositories, loadSelectedDetails]);

  const handleSubmit = async (event: FormEvent) => {
    event.preventDefault();
    if (!repoUrl.trim()) return;
    setSubmitting(true);
    setSubmitError(null);

    try {
      const created = await submitRepository(repoUrl.trim());
      setRepoUrl("");
      setSelectedRepoId(created.id);
      setFileContent(null);
      setSelectedSymbolDetail(null);
      setHighlightLines(null);
      await loadRepositories();
    } catch (err) {
      setSubmitError(err instanceof Error ? err.message : "Failed to submit repository");
    } finally {
      setSubmitting(false);
    }
  };

  const handleReanalyze = async (repoId: string) => {
    setSubmitError(null);
    try {
      await reanalyzeRepository(repoId);
      setFileContent(null);
      setSelectedSymbolDetail(null);
      setHighlightLines(null);
      await loadRepositories();
      await loadSelectedDetails();
    } catch (err) {
      setSubmitError(err instanceof Error ? err.message : "Failed to re-analyze repository");
    }
  };

  const handleStaticParse = async (repoId: string) => {
    setSubmitError(null);
    try {
      await triggerStaticAnalysis(repoId);
      setSelectedSymbolDetail(null);
      await loadRepositories();
      await loadSelectedDetails();
    } catch (err) {
      setSubmitError(err instanceof Error ? err.message : "Failed to trigger static analysis");
    }
  };

  const handleDelete = async (repoId: string) => {
    setSubmitError(null);
    try {
      await deleteRepository(repoId);
      if (selectedRepoId === repoId) {
        setSelectedRepoId(null);
        setSelectedDetail(null);
        setFiles([]);
        setSymbols([]);
        setGraphStats(null);
        setFileContent(null);
        setSelectedSymbolDetail(null);
        setHighlightLines(null);
      }
      await loadRepositories();
    } catch (err) {
      setSubmitError(err instanceof Error ? err.message : "Failed to delete repository");
    }
  };

  const handleOpenFilePath = async (
    filePath: string,
    lineRange?: { start: number; end: number } | null
  ) => {
    if (!selectedRepoId) return;
    setLoadingContent(true);
    setContentError(null);
    setHighlightLines(lineRange ?? null);
    try {
      const data = await getRepositoryFileContent(selectedRepoId, filePath);
      setFileContent(data);
    } catch (err) {
      setFileContent(null);
      setContentError(err instanceof Error ? err.message : "Failed to read file content");
    } finally {
      setLoadingContent(false);
    }
  };

  const handleOpenFile = async (file: RepositoryFile) => {
    if (file.is_ignored) return;
    await handleOpenFilePath(file.file_path, null);
  };

  const handleSelectSymbol = async (sym: CodeSymbol) => {
    if (!selectedRepoId) return;
    try {
      const detail = await getSymbolDetail(selectedRepoId, sym.id);
      setSelectedSymbolDetail(detail);
    } catch {
      setSelectedSymbolDetail(null);
    }
    await handleOpenFilePath(sym.file_path, { start: sym.start_line, end: sym.end_line });
  };

  const numberedLines = useMemo(() => {
    if (!fileContent) return [];
    return fileContent.content.split(/\r?\n/);
  }, [fileContent]);

  return (
    <div className="space-y-6">
      <Card className="border-zinc-800/90 bg-gradient-to-br from-[#101015] via-[#101014] to-blue-950/15">
        <CardHeader>
          <div className="flex flex-wrap items-center justify-between gap-2">
            <div>
              <CardTitle>Ingest Public GitHub Repository</CardTitle>
              <CardDescription>
                Enter an HTTPS GitHub URL to clone safely (0-exec sandbox), detect languages, and
                extract Tree-sitter AST symbols &amp; knowledge graph.
              </CardDescription>
            </div>
            <div className="flex flex-wrap items-center gap-1.5">
              <span className="text-[11px] text-zinc-500">Examples:</span>
              {["https://github.com/pallets/flask", "https://github.com/fastapi/fastapi"].map(
                (sampleUrl) => (
                  <button
                    key={sampleUrl}
                    type="button"
                    onClick={() => setRepoUrl(sampleUrl)}
                    className="rounded border border-zinc-800 bg-zinc-950/80 px-2 py-0.5 font-mono text-[10px] text-zinc-400 transition-colors hover:border-blue-500/40 hover:text-blue-300 cursor-pointer"
                  >
                    {sampleUrl.replace("https://github.com/", "")}
                  </button>
                )
              )}
            </div>
          </div>
        </CardHeader>
        <CardContent>
          <form onSubmit={(e) => void handleSubmit(e)} className="flex flex-col gap-3 sm:flex-row">
            <Input
              value={repoUrl}
              onChange={(e) => setRepoUrl(e.target.value)}
              placeholder="https://github.com/pallets/flask"
              aria-label="GitHub repository URL"
              className="font-mono text-xs"
            />
            <Button
              type="submit"
              variant="primary"
              disabled={submitting || !repoUrl.trim()}
              className="shrink-0"
            >
              {submitting ? (
                <>
                  <Loader2 className="h-3.5 w-3.5 animate-spin" />
                  Submitting...
                </>
              ) : (
                "Ingest Repository"
              )}
            </Button>
          </form>
          {submitError && (
            <p className="mt-2.5 rounded-md border border-red-500/30 bg-red-500/10 px-3 py-2 font-mono text-xs text-red-400">
              {submitError}
            </p>
          )}
        </CardContent>
      </Card>

      <div className="grid gap-6 lg:grid-cols-12">
        <div className="space-y-3 lg:col-span-5">
          <div className="flex items-center justify-between">
            <h2 className="text-xs font-semibold uppercase tracking-wider text-zinc-400">
              Registered Repositories ({repos.length})
            </h2>
            <Button variant="ghost" size="sm" onClick={() => void loadRepositories()}>
              <RefreshCw className="h-3.5 w-3.5" />
              Refresh
            </Button>
          </div>

          {repos.length === 0 ? (
            <Card>
              <CardContent className="py-8 text-center text-xs text-zinc-500">
                No repositories ingested yet. Submit a public GitHub URL above to begin.
              </CardContent>
            </Card>
          ) : (
            repos.map((repo) => {
              const selected = repo.id === selectedRepoId;
              return (
                <Card
                  key={repo.id}
                  className={
                    selected
                      ? "cursor-pointer border-blue-500/50 bg-zinc-900"
                      : "cursor-pointer hover:border-zinc-700"
                  }
                  onClick={() => {
                    setSelectedRepoId(repo.id);
                    setLanguageFilter(null);
                    setSymbolTypeFilter(null);
                    setFileContent(null);
                    setSelectedSymbolDetail(null);
                    setHighlightLines(null);
                  }}
                >
                  <CardContent className="space-y-2.5 py-4">
                    <div className="flex items-start justify-between gap-2">
                      <div className="min-w-0">
                        <p className="truncate font-mono text-xs font-semibold text-zinc-100">
                          {repo.full_name}
                        </p>
                        {repo.description && (
                          <p className="mt-0.5 line-clamp-2 text-xs text-zinc-400">
                            {repo.description}
                          </p>
                        )}
                      </div>
                      <Badge variant={statusBadgeVariant(repo.analysis_status)}>
                        {ACTIVE_STATUSES.has(repo.analysis_status) && (
                          <Loader2 className="h-3 w-3 animate-spin" />
                        )}
                        {repo.analysis_status}
                      </Badge>
                    </div>

                    <div className="flex flex-wrap items-center gap-3 text-[11px] text-zinc-400">
                      <span className="inline-flex items-center gap-1 font-mono">
                        <GitBranch className="h-3 w-3" />
                        {repo.default_branch}
                      </span>
                      {repo.analyzed_commit_sha && (
                        <span className="inline-flex items-center gap-1 font-mono">
                          <GitCommitHorizontal className="h-3 w-3" />
                          {repo.analyzed_commit_sha.slice(0, 8)}
                        </span>
                      )}
                      {repo.primary_language && (
                        <span className="text-blue-400">{repo.primary_language}</span>
                      )}
                      <span>{repo.total_files} files</span>
                      <span>{formatBytes(repo.total_size_bytes)}</span>
                    </div>

                    {repo.error_message && (
                      <p className="rounded bg-red-500/10 px-2 py-1 font-mono text-[11px] text-red-400">
                        {repo.error_message}
                      </p>
                    )}

                    <div
                      className="flex flex-wrap items-center justify-end gap-2 pt-1"
                      onClick={(e) => e.stopPropagation()}
                    >
                      <Button
                        variant="outline"
                        size="sm"
                        disabled={ACTIVE_STATUSES.has(repo.analysis_status)}
                        onClick={() => void handleStaticParse(repo.id)}
                      >
                        <Braces className="h-3 w-3" />
                        Parse AST
                      </Button>
                      <Button
                        variant="outline"
                        size="sm"
                        disabled={ACTIVE_STATUSES.has(repo.analysis_status)}
                        onClick={() => void handleReanalyze(repo.id)}
                      >
                        <RefreshCw className="h-3 w-3" />
                        Re-analyze
                      </Button>
                      <Button
                        variant="ghost"
                        size="sm"
                        onClick={() => void handleDelete(repo.id)}
                      >
                        <Trash2 className="h-3 w-3 text-red-400" />
                      </Button>
                    </div>
                  </CardContent>
                </Card>
              );
            })
          )}
        </div>

        <div className="space-y-4 lg:col-span-7">
          {selectedDetail ? (
            <>
              <Card>
                <CardHeader>
                  <div className="flex flex-wrap items-center justify-between gap-2">
                    <div>
                      <CardTitle className="font-mono">{selectedDetail.full_name}</CardTitle>
                      <CardDescription>
                        {selectedDetail.total_files} tracked files ·{" "}
                        {selectedDetail.ignored_files_count} ignored ·{" "}
                        {graphStats?.total_symbols ?? 0} symbols ·{" "}
                        {graphStats?.total_relationships ?? 0} relationships
                      </CardDescription>
                    </div>
                    <div className="flex items-center gap-1.5">
                      <Button
                        variant={inspectorTab === "files" ? "secondary" : "ghost"}
                        size="sm"
                        onClick={() => setInspectorTab("files")}
                      >
                        Files
                      </Button>
                      <Button
                        variant={inspectorTab === "symbols" ? "secondary" : "ghost"}
                        size="sm"
                        onClick={() => setInspectorTab("symbols")}
                      >
                        Symbols &amp; Graph
                      </Button>
                    </div>
                  </div>
                </CardHeader>

                <CardContent className="space-y-4">
                  {inspectorTab === "files" ? (
                    <>
                      <div className="flex flex-wrap gap-1.5">
                        <button
                          type="button"
                          onClick={() => setLanguageFilter(null)}
                          className={
                            languageFilter === null
                              ? "rounded-md border border-blue-500/50 bg-blue-500/10 px-2 py-1 font-mono text-[11px] text-blue-300"
                              : "rounded-md border border-zinc-800 bg-zinc-950 px-2 py-1 font-mono text-[11px] text-zinc-400 hover:text-zinc-200"
                          }
                        >
                          All Languages
                        </button>
                        {Object.entries(selectedDetail.language_breakdown).map(
                          ([lang, count]) => (
                            <button
                              key={lang}
                              type="button"
                              onClick={() =>
                                setLanguageFilter((prev) => (prev === lang ? null : lang))
                              }
                              className={
                                languageFilter === lang
                                  ? "rounded-md border border-blue-500/50 bg-blue-500/10 px-2 py-1 font-mono text-[11px] text-blue-300"
                                  : "rounded-md border border-zinc-800 bg-zinc-950 px-2 py-1 font-mono text-[11px] text-zinc-400 hover:text-zinc-200"
                              }
                            >
                              {lang} ({count})
                            </button>
                          )
                        )}
                      </div>

                      <div className="flex flex-col gap-2 sm:flex-row sm:items-center">
                        <div className="relative flex-1">
                          <Search className="pointer-events-none absolute left-2.5 top-2.5 h-3.5 w-3.5 text-zinc-500" />
                          <Input
                            value={searchQuery}
                            onChange={(e) => setSearchQuery(e.target.value)}
                            placeholder="Filter file paths..."
                            className="pl-8 font-mono text-xs"
                          />
                        </div>
                        <label className="flex cursor-pointer items-center gap-2 text-xs text-zinc-400">
                          <input
                            type="checkbox"
                            checked={includeIgnored}
                            onChange={(e) => setIncludeIgnored(e.target.checked)}
                            className="rounded border-zinc-700 bg-zinc-900"
                          />
                          Show ignored
                        </label>
                      </div>

                      <div className="max-h-64 divide-y divide-zinc-800/70 overflow-y-auto rounded-md border border-zinc-800 bg-zinc-950">
                        {files.length === 0 ? (
                          <p className="p-4 text-center text-xs text-zinc-500">
                            No matching files found.
                          </p>
                        ) : (
                          files.map((file) => (
                            <button
                              key={file.id}
                              type="button"
                              disabled={file.is_ignored}
                              onClick={() => void handleOpenFile(file)}
                              className="flex w-full items-center justify-between gap-3 px-3 py-2 text-left text-xs hover:bg-zinc-900/70 disabled:cursor-not-allowed disabled:opacity-60"
                            >
                              <span className="flex min-w-0 items-center gap-2 font-mono text-zinc-200">
                                <FileCode2 className="h-3.5 w-3.5 shrink-0 text-zinc-500" />
                                <span className="truncate">{file.file_path}</span>
                              </span>
                              <span className="flex shrink-0 items-center gap-2 text-[11px] text-zinc-500">
                                {file.is_ignored ? (
                                  <Badge variant="warning">
                                    {file.ignore_reason ?? "ignored"}
                                  </Badge>
                                ) : (
                                  <>
                                    {file.language && <span>{file.language}</span>}
                                    <span className="font-mono">{file.line_count}L</span>
                                  </>
                                )}
                              </span>
                            </button>
                          ))
                        )}
                      </div>
                    </>
                  ) : (
                    <>
                      {graphStats && (
                        <div className="grid gap-2 sm:grid-cols-3">
                          <div className="rounded-md border border-zinc-800 bg-zinc-950 px-3 py-2">
                            <p className="text-[11px] text-zinc-500">Extracted Symbols</p>
                            <p className="font-mono text-sm font-semibold text-zinc-100">
                              {graphStats.total_symbols}
                            </p>
                          </div>
                          <div className="rounded-md border border-zinc-800 bg-zinc-950 px-3 py-2">
                            <p className="text-[11px] text-zinc-500">Statically Confirmed</p>
                            <p className="font-mono text-sm font-semibold text-emerald-400">
                              {graphStats.relationships_by_confidence.statically_confirmed ?? 0}
                            </p>
                          </div>
                          <div className="rounded-md border border-zinc-800 bg-zinc-950 px-3 py-2">
                            <p className="text-[11px] text-zinc-500">Inferred Edges</p>
                            <p className="font-mono text-sm font-semibold text-amber-400">
                              {graphStats.relationships_by_confidence.inferred ?? 0}
                            </p>
                          </div>
                        </div>
                      )}

                      <div className="flex flex-wrap gap-1.5">
                        <button
                          type="button"
                          onClick={() => setSymbolTypeFilter(null)}
                          className={
                            symbolTypeFilter === null
                              ? "rounded-md border border-blue-500/50 bg-blue-500/10 px-2 py-1 font-mono text-[11px] text-blue-300"
                              : "rounded-md border border-zinc-800 bg-zinc-950 px-2 py-1 font-mono text-[11px] text-zinc-400 hover:text-zinc-200"
                          }
                        >
                          All Types
                        </button>
                        {Object.entries(symbolCounts).map(([type, count]) => (
                          <button
                            key={type}
                            type="button"
                            onClick={() =>
                              setSymbolTypeFilter((prev) => (prev === type ? null : type))
                            }
                            className={
                              symbolTypeFilter === type
                                ? "rounded-md border border-blue-500/50 bg-blue-500/10 px-2 py-1 font-mono text-[11px] text-blue-300"
                                : "rounded-md border border-zinc-800 bg-zinc-950 px-2 py-1 font-mono text-[11px] text-zinc-400 hover:text-zinc-200"
                            }
                          >
                            {type} ({count})
                          </button>
                        ))}
                      </div>

                      <div className="relative">
                        <Search className="pointer-events-none absolute left-2.5 top-2.5 h-3.5 w-3.5 text-zinc-500" />
                        <Input
                          value={symbolSearch}
                          onChange={(e) => setSymbolSearch(e.target.value)}
                          placeholder="Search symbol name or qualified path..."
                          className="pl-8 font-mono text-xs"
                        />
                      </div>

                      <div className="max-h-64 divide-y divide-zinc-800/70 overflow-y-auto rounded-md border border-zinc-800 bg-zinc-950">
                        {symbols.length === 0 ? (
                          <p className="p-4 text-center text-xs text-zinc-500">
                            No extracted symbols yet. Click &ldquo;Parse AST&rdquo; to analyze this
                            repository.
                          </p>
                        ) : (
                          symbols.map((sym) => (
                            <button
                              key={sym.id}
                              type="button"
                              onClick={() => void handleSelectSymbol(sym)}
                              className="flex w-full items-center justify-between gap-3 px-3 py-2 text-left text-xs hover:bg-zinc-900/70"
                            >
                              <div className="min-w-0">
                                <div className="flex items-center gap-2">
                                  <Badge variant="info" className="font-mono text-[10px]">
                                    {sym.symbol_type}
                                  </Badge>
                                  <span className="truncate font-mono font-medium text-zinc-100">
                                    {sym.name}
                                  </span>
                                </div>
                                <p className="mt-0.5 truncate font-mono text-[11px] text-zinc-500">
                                  {sym.file_path}
                                </p>
                              </div>
                              <span className="shrink-0 font-mono text-[11px] text-zinc-400">
                                L{sym.start_line}-{sym.end_line}
                              </span>
                            </button>
                          ))
                        )}
                      </div>

                      {selectedSymbolDetail && (
                        <div className="space-y-3 rounded-md border border-zinc-800 bg-zinc-950 p-3">
                          <div className="flex items-center justify-between gap-2">
                            <span className="font-mono text-xs font-semibold text-blue-400">
                              {selectedSymbolDetail.symbol.qualified_name}
                            </span>
                            <span className="font-mono text-[11px] text-zinc-500">
                              L{selectedSymbolDetail.symbol.start_line}–
                              {selectedSymbolDetail.symbol.end_line}
                            </span>
                          </div>
                          {selectedSymbolDetail.symbol.signature && (
                            <p className="rounded bg-zinc-900 px-2 py-1 font-mono text-[11px] text-zinc-300">
                              {selectedSymbolDetail.symbol.signature}
                            </p>
                          )}
                          <div className="grid gap-3 sm:grid-cols-2">
                            <div>
                              <p className="mb-1 flex items-center gap-1 text-[11px] font-medium text-zinc-400">
                                <ArrowDownLeft className="h-3 w-3 text-emerald-400" />
                                Incoming ({selectedSymbolDetail.incoming_relationships.length})
                              </p>
                              <div className="space-y-1">
                                {selectedSymbolDetail.incoming_relationships.length === 0 ? (
                                  <p className="text-[11px] text-zinc-600">None detected</p>
                                ) : (
                                  selectedSymbolDetail.incoming_relationships.map((rel) => (
                                    <div
                                      key={rel.id}
                                      className="flex items-center justify-between rounded bg-zinc-900/70 px-2 py-1 font-mono text-[11px]"
                                    >
                                      <span className="truncate text-zinc-200">
                                        {rel.source_name} ({rel.relationship_type})
                                      </span>
                                      <Badge
                                        variant={
                                          rel.confidence_level === "statically_confirmed"
                                            ? "success"
                                            : "warning"
                                        }
                                        className="text-[9px]"
                                      >
                                        {rel.confidence_level === "statically_confirmed"
                                          ? "confirmed"
                                          : "inferred"}
                                      </Badge>
                                    </div>
                                  ))
                                )}
                              </div>
                            </div>
                            <div>
                              <p className="mb-1 flex items-center gap-1 text-[11px] font-medium text-zinc-400">
                                <ArrowUpRight className="h-3 w-3 text-blue-400" />
                                Outgoing ({selectedSymbolDetail.outgoing_relationships.length})
                              </p>
                              <div className="space-y-1">
                                {selectedSymbolDetail.outgoing_relationships.length === 0 ? (
                                  <p className="text-[11px] text-zinc-600">None detected</p>
                                ) : (
                                  selectedSymbolDetail.outgoing_relationships.map((rel) => (
                                    <div
                                      key={rel.id}
                                      className="flex items-center justify-between rounded bg-zinc-900/70 px-2 py-1 font-mono text-[11px]"
                                    >
                                      <span className="truncate text-zinc-200">
                                        {rel.relationship_type} → {rel.target_name}
                                      </span>
                                      <Badge
                                        variant={
                                          rel.confidence_level === "statically_confirmed"
                                            ? "success"
                                            : "warning"
                                        }
                                        className="text-[9px]"
                                      >
                                        {rel.confidence_level === "statically_confirmed"
                                          ? "confirmed"
                                          : "inferred"}
                                      </Badge>
                                    </div>
                                  ))
                                )}
                              </div>
                            </div>
                          </div>
                        </div>
                      )}
                    </>
                  )}
                </CardContent>
              </Card>

              {(fileContent || loadingContent || contentError) && (
                <Card>
                  <CardHeader>
                    <CardTitle className="font-mono text-xs">
                      {loadingContent
                        ? "Loading file..."
                        : fileContent?.file_path ?? "File Preview"}
                    </CardTitle>
                    {fileContent && (
                      <CardDescription>
                        {fileContent.language ?? "Plain text"} · {fileContent.line_count} lines ·{" "}
                        {formatBytes(fileContent.size_bytes)}
                        {highlightLines
                          ? ` · Highlighting L${highlightLines.start}–L${highlightLines.end}`
                          : ""}
                      </CardDescription>
                    )}
                  </CardHeader>
                  <CardContent>
                    {contentError ? (
                      <p className="font-mono text-xs text-red-400">{contentError}</p>
                    ) : (
                      <div className="max-h-96 overflow-auto rounded-md border border-zinc-800 bg-zinc-950 p-3 font-mono text-xs">
                        {numberedLines.map((line, index) => {
                          const lineNo = index + 1;
                          const isHighlighted =
                            highlightLines !== null &&
                            lineNo >= highlightLines.start &&
                            lineNo <= highlightLines.end;
                          return (
                            <div
                              key={index}
                              className={
                                isHighlighted
                                  ? "flex gap-4 bg-blue-500/15 leading-5"
                                  : "flex gap-4 leading-5 hover:bg-zinc-900/60"
                              }
                            >
                              <span
                                className={
                                  isHighlighted
                                    ? "w-10 shrink-0 select-none text-right text-blue-400"
                                    : "w-10 shrink-0 select-none text-right text-zinc-600"
                                }
                              >
                                {lineNo}
                              </span>
                              <pre className="whitespace-pre text-zinc-200">{line || " "}</pre>
                            </div>
                          );
                        })}
                      </div>
                    )}
                  </CardContent>
                </Card>
              )}
            </>
          ) : (
            <Card>
              <CardContent className="py-12 text-center text-xs text-zinc-500">
                Select a repository on the left to inspect its scanned files, languages, and AST
                symbols.
              </CardContent>
            </Card>
          )}
        </div>
      </div>
    </div>
  );
}
