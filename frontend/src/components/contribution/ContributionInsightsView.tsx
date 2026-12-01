import { type FormEvent, useEffect, useState } from "react";
import {
  BookOpen,
  Check,
  Compass,
  Copy,
  ExternalLink,
  FileCode2,
  FlaskConical,
  GitPullRequest,
  Loader2,
  Sparkles,
  Terminal,
  Workflow,
} from "lucide-react";

import type { ExplorerTarget } from "@/components/explorer/CodeExplorerView";
import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import { Card, CardContent, CardDescription, CardHeader, CardTitle } from "@/components/ui/card";
import { EmptyState } from "@/components/ui/empty-state";
import { Input } from "@/components/ui/input";
import {
  type ContributionOverviewResponse,
  type ContributionTaskAnalysisResponse,
  analyzeContributionTask,
  getContributionOverview,
} from "@/lib/api";

interface ContributionInsightsViewProps {
  repoId: string | null;
  onOpenCodeExplorer: (target: ExplorerTarget) => void;
  onOpenExecutionFlow: (symbolId: string) => void;
}

const SAMPLE_TASKS = [
  "Add input validation and error handling to API endpoints",
  "Fix authentication or token verification logic",
  "Add unit tests for core service modules",
];

export function ContributionInsightsView({
  repoId,
  onOpenCodeExplorer,
  onOpenExecutionFlow,
}: ContributionInsightsViewProps) {
  const [overview, setOverview] = useState<ContributionOverviewResponse | null>(null);
  const [loadingOverview, setLoadingOverview] = useState(false);

  const [issueTitle, setIssueTitle] = useState("");
  const [taskDescription, setTaskDescription] = useState("");
  const [analyzing, setAnalyzing] = useState(false);
  const [taskResult, setTaskResult] = useState<ContributionTaskAnalysisResponse | null>(null);
  const [copiedCmd, setCopiedCmd] = useState<string | null>(null);
  const [error, setError] = useState<string | null>(null);

  useEffect(() => {
    setTaskResult(null);
    setError(null);
    if (!repoId) {
      setOverview(null);
      return;
    }

    let cancelled = false;
    setLoadingOverview(true);
    void (async () => {
      try {
        const resp = await getContributionOverview(repoId);
        if (!cancelled) setOverview(resp);
      } catch (err) {
        if (!cancelled) {
          setOverview(null);
          setError(err instanceof Error ? err.message : "Failed to load contribution overview");
        }
      } finally {
        if (!cancelled) setLoadingOverview(false);
      }
    })();

    return () => {
      cancelled = true;
    };
  }, [repoId]);

  const runTaskAnalysis = async (description: string) => {
    if (!repoId || description.trim().length < 3) return;
    setAnalyzing(true);
    setError(null);
    try {
      const resp = await analyzeContributionTask(repoId, description.trim(), issueTitle);
      setTaskResult(resp);
    } catch (err) {
      setError(err instanceof Error ? err.message : "Failed to analyze contribution task");
    } finally {
      setAnalyzing(false);
    }
  };

  const handleSubmit = (event: FormEvent) => {
    event.preventDefault();
    void runTaskAnalysis(taskDescription);
  };

  if (!repoId) {
    return (
      <EmptyState
        icon={Sparkles}
        title="No Repository Selected"
        description="Select an analyzed repository to read onboarding guidelines, module responsibilities, and map feature or bug tasks to files and tests."
      />
    );
  }

  return (
    <div className="space-y-6">
      <Card className="border-zinc-800/90 bg-gradient-to-br from-[#101015] via-[#101014] to-blue-950/15">
        <CardHeader>
          <CardTitle className="flex items-center gap-2 text-sm">
            <Sparkles className="h-4 w-4 text-blue-400" />
            Task &amp; Issue Impact Planner
          </CardTitle>
          <CardDescription>
            Describe a feature, bug, or GitHub issue to identify relevant files, affected
            dependencies, and related tests.
          </CardDescription>
        </CardHeader>
        <CardContent className="space-y-3">
          <form onSubmit={handleSubmit} className="space-y-3">
            <Input
              value={issueTitle}
              onChange={(e) => setIssueTitle(e.target.value)}
              placeholder="Optional issue title (e.g. Fix JWT expiry validation)"
              className="text-xs"
            />
            <div className="flex flex-col gap-3 sm:flex-row">
              <Input
                value={taskDescription}
                onChange={(e) => setTaskDescription(e.target.value)}
                placeholder="Describe what you want to implement or fix..."
                className="text-xs"
              />
              <Button
                type="submit"
                variant="primary"
                disabled={analyzing || taskDescription.trim().length < 3}
                className="shrink-0"
              >
                {analyzing ? (
                  <>
                    <Loader2 className="h-3.5 w-3.5 animate-spin" />
                    Analyzing...
                  </>
                ) : (
                  "Analyze Impact"
                )}
              </Button>
            </div>
          </form>

          <div className="flex flex-wrap gap-1.5">
            {SAMPLE_TASKS.map((sample) => (
              <button
                key={sample}
                type="button"
                onClick={() => {
                  setTaskDescription(sample);
                  void runTaskAnalysis(sample);
                }}
                className="rounded border border-zinc-800 bg-zinc-950 px-2.5 py-1 text-[11px] text-zinc-400 hover:border-blue-500/40 hover:text-zinc-200"
              >
                {sample}
              </button>
            ))}
          </div>

          {error && (
            <p className="rounded border border-red-500/30 bg-red-500/10 px-3 py-2 font-mono text-xs text-red-400">
              {error}
            </p>
          )}
        </CardContent>
      </Card>

      {taskResult && (
        <div className="space-y-4">
          <Card>
            <CardHeader className="py-3">
              <div className="flex items-center justify-between gap-2">
                <CardTitle className="text-xs uppercase tracking-wider text-zinc-300">
                  Contribution Plan
                </CardTitle>
                <Badge variant={taskResult.model_used ? "info" : "default"} className="font-mono">
                  {taskResult.model_used ?? "Graph + Lexical Analysis"}
                </Badge>
              </div>
            </CardHeader>
            <CardContent className="space-y-3 text-xs">
              <p className="leading-relaxed text-zinc-200">{taskResult.guidance_summary}</p>
              {taskResult.suggested_steps.length > 0 && (
                <ol className="list-decimal space-y-1 pl-5 text-zinc-300">
                  {taskResult.suggested_steps.map((step, idx) => (
                    <li key={idx}>{step}</li>
                  ))}
                </ol>
              )}
            </CardContent>
          </Card>

          <div className="grid gap-4 lg:grid-cols-12">
            <Card className="lg:col-span-5">
              <CardHeader className="py-3">
                <CardTitle className="text-xs uppercase tracking-wider text-zinc-400">
                  Relevant Files ({taskResult.relevant_files.length})
                </CardTitle>
              </CardHeader>
              <CardContent className="space-y-2.5">
                {taskResult.relevant_files.length === 0 ? (
                  <p className="text-xs text-zinc-500">No matching source files found.</p>
                ) : (
                  taskResult.relevant_files.map((file) => (
                    <div
                      key={file.file_id}
                      className="space-y-1.5 rounded-md border border-zinc-800 bg-zinc-950 p-3"
                    >
                      <div className="flex items-center justify-between gap-2">
                        <button
                          type="button"
                          onClick={() => onOpenCodeExplorer({ filePath: file.file_path })}
                          className="flex min-w-0 items-center gap-1.5 truncate font-mono text-xs font-medium text-blue-400 hover:underline"
                        >
                          <FileCode2 className="h-3.5 w-3.5 shrink-0" />
                          <span className="truncate">{file.file_path}</span>
                        </button>
                        <span className="shrink-0 font-mono text-[10px] text-zinc-500">
                          {file.line_count}L
                        </span>
                      </div>
                      {file.reasons.length > 0 && (
                        <p className="text-[11px] text-zinc-400">{file.reasons.join(" · ")}</p>
                      )}
                      {file.matched_symbols.length > 0 && (
                        <div className="flex flex-wrap gap-1 pt-1">
                          {file.matched_symbols.map((sym) => (
                            <button
                              key={sym.symbol_id}
                              type="button"
                              onClick={() =>
                                onOpenCodeExplorer({
                                  filePath: file.file_path,
                                  startLine: sym.start_line,
                                  endLine: sym.end_line,
                                  symbolId: sym.symbol_id,
                                })
                              }
                              className="rounded border border-zinc-800 bg-zinc-900 px-1.5 py-0.5 font-mono text-[10px] text-zinc-300 hover:border-blue-500/40"
                            >
                              {sym.name}:L{sym.start_line}
                            </button>
                          ))}
                        </div>
                      )}
                    </div>
                  ))
                )}
              </CardContent>
            </Card>

            <Card className="lg:col-span-4">
              <CardHeader className="py-3">
                <CardTitle className="text-xs uppercase tracking-wider text-zinc-400">
                  Affected Dependencies ({taskResult.affected_dependencies.length})
                </CardTitle>
              </CardHeader>
              <CardContent className="space-y-2">
                {taskResult.affected_dependencies.length === 0 ? (
                  <p className="text-xs text-zinc-500">
                    No cross-file graph dependencies detected for these files.
                  </p>
                ) : (
                  taskResult.affected_dependencies.map((dep, idx) => (
                    <div
                      key={`${dep.source_file_path}-${dep.target_file_path}-${idx}`}
                      className="space-y-1 rounded-md border border-zinc-800 bg-zinc-950 p-2.5 text-[11px]"
                    >
                      <div className="flex items-center justify-between gap-2">
                        <Badge
                          variant={dep.direction === "incoming_dependent" ? "info" : "default"}
                          className="text-[10px]"
                        >
                          {dep.direction === "incoming_dependent"
                            ? "Caller / Dependent"
                            : "Outgoing Dependency"}
                        </Badge>
                        <Badge
                          variant={
                            dep.confidence_level === "statically_confirmed"
                              ? "success"
                              : "warning"
                          }
                          className="text-[10px]"
                        >
                          {dep.confidence_level === "statically_confirmed"
                            ? "confirmed"
                            : "inferred"}
                        </Badge>
                      </div>
                      <button
                        type="button"
                        onClick={() =>
                          onOpenCodeExplorer({
                            filePath:
                              dep.direction === "incoming_dependent"
                                ? dep.source_file_path
                                : dep.target_file_path,
                            startLine: dep.call_site_line ?? undefined,
                          })
                        }
                        className="block w-full truncate text-left font-mono text-zinc-200 hover:text-blue-400"
                      >
                        {dep.source_symbol_name} --[{dep.relationship_type}]→{" "}
                        {dep.target_symbol_name}
                      </button>
                      <p className="truncate font-mono text-[10px] text-zinc-500">
                        {dep.source_file_path} → {dep.target_file_path}
                      </p>
                    </div>
                  ))
                )}
              </CardContent>
            </Card>

            <Card className="lg:col-span-3">
              <CardHeader className="py-3">
                <CardTitle className="flex items-center gap-1.5 text-xs uppercase tracking-wider text-zinc-400">
                  <FlaskConical className="h-3.5 w-3.5 text-emerald-400" />
                  Related Tests ({taskResult.related_tests.length})
                </CardTitle>
              </CardHeader>
              <CardContent className="space-y-2">
                {taskResult.related_tests.length === 0 ? (
                  <p className="text-xs text-zinc-500">No matching test files identified.</p>
                ) : (
                  taskResult.related_tests.map((test) => (
                    <button
                      key={test.file_path}
                      type="button"
                      onClick={() => onOpenCodeExplorer({ filePath: test.file_path })}
                      className="block w-full space-y-1 rounded-md border border-zinc-800 bg-zinc-950 p-2.5 text-left hover:border-emerald-500/40"
                    >
                      <div className="flex items-center justify-between gap-2">
                        <span className="truncate font-mono text-[11px] font-medium text-emerald-300">
                          {test.file_path}
                        </span>
                        <ExternalLink className="h-3 w-3 shrink-0 text-zinc-500" />
                      </div>
                      <p className="text-[10px] text-zinc-400">{test.match_reason}</p>
                    </button>
                  ))
                )}
              </CardContent>
            </Card>
          </div>
        </div>
      )}

      {loadingOverview ? (
        <Card>
          <CardContent className="py-8 text-center text-xs text-zinc-500">
            Loading repository contribution overview...
          </CardContent>
        </Card>
      ) : (
        overview && (
          <div className="grid gap-4 lg:grid-cols-12">
            <Card className="lg:col-span-5">
              <CardHeader className="py-3">
                <div className="flex items-center justify-between">
                  <CardTitle className="flex items-center gap-2 text-xs uppercase tracking-wider text-zinc-300">
                    <BookOpen className="h-3.5 w-3.5 text-blue-400" />
                    Contribution Guidelines &amp; Docs
                  </CardTitle>
                  <Badge variant={overview.has_contributing_guide ? "success" : "default"}>
                    {overview.has_contributing_guide ? "CONTRIBUTING Found" : "Docs Overview"}
                  </Badge>
                </div>
              </CardHeader>
              <CardContent className="space-y-3">
                {overview.guideline_docs.length === 0 ? (
                  <p className="text-xs text-zinc-500">No markdown guidelines found.</p>
                ) : (
                  overview.guideline_docs.slice(0, 6).map((doc) => (
                    <button
                      key={doc.file_path}
                      type="button"
                      onClick={() => onOpenCodeExplorer({ filePath: doc.file_path })}
                      className="block w-full space-y-1 rounded-md border border-zinc-800 bg-zinc-950 p-2.5 text-left hover:border-blue-500/40"
                    >
                      <div className="flex items-center justify-between gap-2">
                        <span className="truncate font-mono text-xs font-medium text-zinc-100">
                          {doc.file_path}
                        </span>
                        <Badge variant="default" className="text-[9px]">
                          {doc.doc_type}
                        </Badge>
                      </div>
                      {doc.excerpt && (
                        <p className="line-clamp-2 text-[11px] text-zinc-400">{doc.excerpt}</p>
                      )}
                    </button>
                  ))
                )}

                {overview.reference_commands.length > 0 && (
                  <div className="space-y-1.5 border-t border-zinc-800 pt-3">
                    <p className="flex items-center gap-1.5 text-[11px] font-medium text-zinc-400">
                      <Terminal className="h-3 w-3" />
                      Documented Dev / Test Commands (Read-Only Reference)
                    </p>
                    <div className="space-y-1">
                      {overview.reference_commands.slice(0, 5).map((cmd) => (
                        <div
                          key={cmd}
                          className="flex items-center justify-between gap-2 rounded border border-zinc-800/80 bg-zinc-950 px-2.5 py-1.5 font-mono text-[11px] text-zinc-300"
                        >
                          <span className="truncate">{cmd}</span>
                          <button
                            type="button"
                            onClick={() => {
                              void navigator.clipboard?.writeText(cmd);
                              setCopiedCmd(cmd);
                              window.setTimeout(() => setCopiedCmd(null), 1500);
                            }}
                            title="Copy command"
                            className="shrink-0 text-zinc-500 hover:text-zinc-200 cursor-pointer"
                          >
                            {copiedCmd === cmd ? (
                              <Check className="h-3 w-3 text-emerald-400" />
                            ) : (
                              <Copy className="h-3 w-3" />
                            )}
                          </button>
                        </div>
                      ))}
                    </div>
                  </div>
                )}
              </CardContent>
            </Card>

            <Card className="lg:col-span-4">
              <CardHeader className="py-3">
                <CardTitle className="flex items-center gap-2 text-xs uppercase tracking-wider text-zinc-300">
                  <GitPullRequest className="h-3.5 w-3.5 text-emerald-400" />
                  Module Responsibilities ({overview.module_responsibilities.length})
                </CardTitle>
              </CardHeader>
              <CardContent className="space-y-2 max-h-80 overflow-y-auto">
                {overview.module_responsibilities.map((mod) => (
                  <div
                    key={mod.module_key}
                    className="space-y-1 rounded-md border border-zinc-800 bg-zinc-950 p-2.5"
                  >
                    <div className="flex items-center justify-between gap-2">
                      <span className="font-mono text-xs font-medium text-zinc-100">
                        {mod.module_key}
                      </span>
                      <span className="text-[10px] text-blue-400">{mod.role}</span>
                    </div>
                    <p className="font-mono text-[10px] text-zinc-500">
                      {mod.file_count} files · {mod.symbol_count} symbols
                    </p>
                    <div className="flex flex-wrap gap-1">
                      {mod.key_files.slice(0, 3).map((fpath) => (
                        <button
                          key={fpath}
                          type="button"
                          onClick={() => onOpenCodeExplorer({ filePath: fpath })}
                          className="truncate rounded bg-zinc-900 px-1.5 py-0.5 font-mono text-[10px] text-zinc-300 hover:text-blue-400"
                        >
                          {fpath.split("/").pop()}
                        </button>
                      ))}
                    </div>
                  </div>
                ))}
              </CardContent>
            </Card>

            <Card className="lg:col-span-3">
              <CardHeader className="py-3">
                <CardTitle className="flex items-center gap-2 text-xs uppercase tracking-wider text-zinc-300">
                  <Compass className="h-3.5 w-3.5 text-amber-400" />
                  Starter Entry Points
                </CardTitle>
                <CardDescription>{overview.test_files.length} test files detected</CardDescription>
              </CardHeader>
              <CardContent className="space-y-2 max-h-80 overflow-y-auto">
                {overview.starter_entry_points.length === 0 ? (
                  <p className="text-xs text-zinc-500">
                    Run Parse AST to surface starter functions and endpoints.
                  </p>
                ) : (
                  overview.starter_entry_points.map((ep) => (
                    <div
                      key={ep.symbol_id}
                      className="space-y-1 rounded-md border border-zinc-800 bg-zinc-950 p-2.5"
                    >
                      <div className="flex items-center justify-between gap-1.5">
                        <button
                          type="button"
                          onClick={() =>
                            onOpenCodeExplorer({
                              filePath: ep.file_path,
                              startLine: ep.start_line,
                              endLine: ep.end_line,
                              symbolId: ep.symbol_id,
                            })
                          }
                          className="truncate font-mono text-xs font-medium text-blue-400 hover:underline"
                        >
                          {ep.name}
                        </button>
                        <Badge variant="default" className="text-[9px]">
                          {ep.symbol_type}
                        </Badge>
                      </div>
                      <p className="truncate font-mono text-[10px] text-zinc-500">
                        {ep.file_path}:L{ep.start_line}
                      </p>
                      <button
                        type="button"
                        onClick={() => onOpenExecutionFlow(ep.symbol_id)}
                        className="inline-flex items-center gap-1 font-mono text-[10px] text-zinc-400 hover:text-zinc-200"
                      >
                        <Workflow className="h-3 w-3 text-blue-400" />
                        Trace Flow
                      </button>
                    </div>
                  ))
                )}
              </CardContent>
            </Card>
          </div>
        )
      )}
    </div>
  );
}
