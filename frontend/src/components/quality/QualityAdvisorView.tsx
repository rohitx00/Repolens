import { type FormEvent, useEffect, useState } from "react";
import {
  AlertTriangle,
  CheckCircle2,
  ExternalLink,
  Flame,
  Gauge,
  Ghost,
  GitFork,
  Loader2,
  RefreshCw,
  Wand2,
  Workflow,
} from "lucide-react";

import type { ExplorerTarget } from "@/components/explorer/CodeExplorerView";
import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import { Card, CardContent, CardDescription, CardHeader, CardTitle } from "@/components/ui/card";
import { EmptyState } from "@/components/ui/empty-state";
import { Input } from "@/components/ui/input";
import {
  type CodeQualityOverviewResponse,
  type RefactorPlanResponse,
  generateRefactorPlan,
  getRepositoryQualityOverview,
} from "@/lib/api";
import { cn } from "@/lib/utils";

interface QualityAdvisorViewProps {
  repoId: string | null;
  onOpenCodeExplorer: (target: ExplorerTarget) => void;
  onOpenExecutionFlow: (symbolId: string) => void;
}

type QualitySubTab = "hotspots" | "coupling" | "dead-code";

function severityBadgeVariant(severity: "high" | "medium" | "low") {
  if (severity === "high") return "danger" as const;
  if (severity === "medium") return "warning" as const;
  return "info" as const;
}

function gradeAccent(grade: CodeQualityOverviewResponse["grade"]): string {
  switch (grade) {
    case "A":
    case "B":
      return "text-emerald-400 border-emerald-500/40 bg-emerald-500/10";
    case "C":
      return "text-amber-300 border-amber-500/40 bg-amber-500/10";
    default:
      return "text-red-400 border-red-500/40 bg-red-500/10";
  }
}

export function QualityAdvisorView({
  repoId,
  onOpenCodeExplorer,
  onOpenExecutionFlow,
}: QualityAdvisorViewProps) {
  const [overview, setOverview] = useState<CodeQualityOverviewResponse | null>(null);
  const [loading, setLoading] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [subTab, setSubTab] = useState<QualitySubTab>("hotspots");

  const [refactorGoal, setRefactorGoal] = useState("");
  const [activeTarget, setActiveTarget] = useState<{
    symbolId?: string;
    filePath?: string;
    label: string;
  } | null>(null);
  const [planning, setPlanning] = useState(false);
  const [plan, setPlan] = useState<RefactorPlanResponse | null>(null);

  const loadQuality = async (targetRepoId: string) => {
    setLoading(true);
    setError(null);
    try {
      const data = await getRepositoryQualityOverview(targetRepoId);
      setOverview(data);
    } catch (err) {
      setOverview(null);
      setError(err instanceof Error ? err.message : "Failed to load code quality metrics");
    } finally {
      setLoading(false);
    }
  };

  useEffect(() => {
    setPlan(null);
    setActiveTarget(null);
    setError(null);
    if (!repoId) {
      setOverview(null);
      return;
    }
    void loadQuality(repoId);
  }, [repoId]);

  const requestRefactorPlan = async (
    target: { symbolId?: string; filePath?: string; label: string },
    goalOverride?: string
  ) => {
    if (!repoId) return;
    setActiveTarget(target);
    setPlanning(true);
    setError(null);
    try {
      const resp = await generateRefactorPlan(repoId, {
        symbolId: target.symbolId,
        filePath: target.filePath,
        goal: goalOverride ?? refactorGoal,
      });
      setPlan(resp);
    } catch (err) {
      setError(err instanceof Error ? err.message : "Failed to generate refactor plan");
    } finally {
      setPlanning(false);
    }
  };

  const handleRegenerateWithGoal = (event: FormEvent) => {
    event.preventDefault();
    if (!activeTarget) return;
    void requestRefactorPlan(activeTarget, refactorGoal);
  };

  if (!repoId) {
    return (
      <EmptyState
        icon={Gauge}
        title="No Repository Selected"
        description="Ingest or select a parsed repository to inspect complexity hotspots, circular import cycles, unreferenced symbols, and AI-guided refactor plans."
      />
    );
  }

  return (
    <div className="space-y-6">
      {/* Quality Score Summary Header */}
      <Card className="border-zinc-800/90 bg-gradient-to-br from-[#111118] via-[#111116] to-blue-950/20">
        <CardContent className="flex flex-col justify-between gap-5 py-5 lg:flex-row lg:items-center">
          <div className="flex items-center gap-4">
            <div
              className={cn(
                "flex h-16 w-16 shrink-0 flex-col items-center justify-center rounded-2xl border font-mono",
                overview ? gradeAccent(overview.grade) : "border-zinc-800 bg-zinc-950 text-zinc-400"
              )}
            >
              <span className="text-2xl font-bold leading-none">
                {overview ? overview.grade : "–"}
              </span>
              <span className="mt-1 text-[10px] opacity-80">
                {overview ? `${overview.quality_score}/100` : "Score"}
              </span>
            </div>
            <div className="space-y-1">
              <div className="flex flex-wrap items-center gap-2">
                <h2 className="text-base font-semibold tracking-tight text-white">
                  Code Quality &amp; Maintainability Health
                </h2>
                <Badge variant="info" className="font-mono text-[10px]">
                  0-Exec Static Audit
                </Badge>
              </div>
              <p className="text-xs text-zinc-400">
                {overview
                  ? `Evaluated ${overview.total_symbols_evaluated} code symbols across ${overview.analyzed_code_files} source files · ${overview.docstring_coverage_pct}% docstring coverage`
                  : "Analyzing AST symbols, branching complexity, and import graph topology..."}
              </p>
            </div>
          </div>

          <div className="flex flex-wrap items-center gap-3">
            {overview && (
              <div className="flex flex-wrap items-center gap-2 font-mono text-[11px]">
                <Badge variant={overview.circular_import_count > 0 ? "danger" : "success"}>
                  {overview.circular_import_count} cycles
                </Badge>
                <Badge variant={overview.high_complexity_count > 0 ? "warning" : "success"}>
                  {overview.high_complexity_count} high-complexity
                </Badge>
                <Badge variant="default">
                  {overview.dead_code_candidate_count} unreferenced
                </Badge>
              </div>
            )}
            <Button
              size="sm"
              variant="outline"
              disabled={loading}
              onClick={() => void loadQuality(repoId)}
            >
              <RefreshCw className={cn("h-3.5 w-3.5", loading && "animate-spin")} />
              Re-scan
            </Button>
          </div>
        </CardContent>
      </Card>

      {error && (
        <p className="rounded-lg border border-red-500/30 bg-red-500/10 px-4 py-2.5 font-mono text-xs text-red-400">
          {error}
        </p>
      )}

      {overview && overview.top_recommendations.length > 0 && (
        <Card>
          <CardHeader className="py-3.5">
            <CardTitle className="flex items-center gap-2 text-xs uppercase tracking-wider text-zinc-300">
              <CheckCircle2 className="h-3.5 w-3.5 text-emerald-400" />
              Prioritized Refactoring Recommendations
            </CardTitle>
          </CardHeader>
          <CardContent className="grid gap-2.5 sm:grid-cols-2">
            {overview.top_recommendations.map((rec, idx) => (
              <div
                key={idx}
                className="flex items-start gap-2.5 rounded-lg border border-zinc-800/80 bg-zinc-950/75 px-3.5 py-2.5 text-xs text-zinc-300"
              >
                <span className="mt-0.5 font-mono text-[10px] font-semibold text-blue-400">
                  0{idx + 1}
                </span>
                <span className="leading-relaxed">{rec}</span>
              </div>
            ))}
          </CardContent>
        </Card>
      )}

      {/* Main Split Workbench: Left Findings List | Right Interactive Refactor Plan */}
      <div className="grid gap-5 lg:grid-cols-12">
        <Card className="lg:col-span-7">
          <CardHeader className="py-3.5">
            <div className="flex flex-wrap items-center justify-between gap-2">
              <div className="flex flex-wrap items-center gap-1.5">
                <Button
                  size="sm"
                  variant={subTab === "hotspots" ? "secondary" : "ghost"}
                  onClick={() => setSubTab("hotspots")}
                >
                  <Flame className="h-3.5 w-3.5 text-amber-400" />
                  Hotspots ({overview?.complexity_hotspots.length ?? 0})
                </Button>
                <Button
                  size="sm"
                  variant={subTab === "coupling" ? "secondary" : "ghost"}
                  onClick={() => setSubTab("coupling")}
                >
                  <GitFork className="h-3.5 w-3.5 text-blue-400" />
                  Coupling ({overview?.coupling_smells.length ?? 0})
                </Button>
                <Button
                  size="sm"
                  variant={subTab === "dead-code" ? "secondary" : "ghost"}
                  onClick={() => setSubTab("dead-code")}
                >
                  <Ghost className="h-3.5 w-3.5 text-zinc-400" />
                  Unreferenced ({overview?.dead_code_candidates.length ?? 0})
                </Button>
              </div>
            </div>
          </CardHeader>

          <CardContent className="max-h-[62vh] space-y-3 overflow-y-auto">
            {loading && !overview ? (
              <div className="flex items-center justify-center py-12 text-xs text-zinc-500">
                <Loader2 className="mr-2 h-4 w-4 animate-spin" />
                Scanning symbols and dependency graph...
              </div>
            ) : !overview ? (
              <p className="py-10 text-center text-xs text-zinc-500">
                No quality data loaded. Run Parse AST on this repository first.
              </p>
            ) : subTab === "hotspots" ? (
              overview.complexity_hotspots.length === 0 ? (
                <p className="py-10 text-center text-xs text-zinc-500">
                  No complexity hotspots found. Functions and classes are concise.
                </p>
              ) : (
                overview.complexity_hotspots.map((item) => (
                  <div
                    key={item.symbol_id}
                    className="space-y-2 rounded-lg border border-zinc-800/85 bg-zinc-950/75 p-3.5"
                  >
                    <div className="flex flex-wrap items-center justify-between gap-2">
                      <div className="min-w-0">
                        <div className="flex items-center gap-2">
                          <span className="truncate font-mono text-xs font-semibold text-blue-300">
                            {item.name}
                          </span>
                          <Badge variant={severityBadgeVariant(item.severity)}>
                            {item.severity}
                          </Badge>
                          <Badge variant="default" className="font-mono text-[10px]">
                            {item.symbol_type}
                          </Badge>
                        </div>
                        <p className="mt-0.5 truncate font-mono text-[11px] text-zinc-500">
                          {item.file_path}:L{item.start_line}-L{item.end_line}
                        </p>
                      </div>
                      <span className="font-mono text-[11px] text-zinc-400">
                        {item.line_span}L · {item.branch_count} branches · {item.outgoing_calls} out
                      </span>
                    </div>

                    <p className="text-xs text-zinc-400">{item.recommendation}</p>

                    <div className="flex flex-wrap items-center gap-2 pt-1">
                      <Button
                        size="sm"
                        variant="outline"
                        className="h-7 px-2.5 text-[11px]"
                        onClick={() =>
                          onOpenCodeExplorer({
                            filePath: item.file_path,
                            startLine: item.start_line,
                            endLine: item.end_line,
                            symbolId: item.symbol_id,
                          })
                        }
                      >
                        <ExternalLink className="h-3 w-3" />
                        Code
                      </Button>
                      {item.symbol_type !== "class" && (
                        <Button
                          size="sm"
                          variant="outline"
                          className="h-7 px-2.5 text-[11px]"
                          onClick={() => onOpenExecutionFlow(item.symbol_id)}
                        >
                          <Workflow className="h-3 w-3 text-blue-400" />
                          Flow
                        </Button>
                      )}
                      <Button
                        size="sm"
                        variant="primary"
                        className="h-7 px-2.5 text-[11px]"
                        disabled={planning}
                        onClick={() =>
                          void requestRefactorPlan({
                            symbolId: item.symbol_id,
                            label: `${item.name} (${item.file_path})`,
                          })
                        }
                      >
                        <Wand2 className="h-3 w-3" />
                        Refactor Plan
                      </Button>
                    </div>
                  </div>
                ))
              )
            ) : subTab === "coupling" ? (
              overview.coupling_smells.length === 0 ? (
                <p className="py-10 text-center text-xs text-zinc-500">
                  Zero circular imports or high-coupling hubs detected.
                </p>
              ) : (
                overview.coupling_smells.map((smell, idx) => (
                  <div
                    key={`${smell.smell_type}-${idx}`}
                    className="space-y-2 rounded-lg border border-zinc-800/85 bg-zinc-950/75 p-3.5"
                  >
                    <div className="flex flex-wrap items-center justify-between gap-2">
                      <span className="text-xs font-semibold text-zinc-100">{smell.title}</span>
                      <div className="flex items-center gap-1.5">
                        <Badge variant={severityBadgeVariant(smell.severity)}>
                          {smell.severity}
                        </Badge>
                        <Badge
                          variant={
                            smell.confidence_level === "statically_confirmed"
                              ? "success"
                              : "warning"
                          }
                        >
                          {smell.confidence_level}
                        </Badge>
                      </div>
                    </div>
                    <p className="font-mono text-[11px] text-zinc-300">{smell.description}</p>
                    <p className="text-xs text-zinc-400">{smell.recommendation}</p>
                    <div className="flex flex-wrap items-center gap-2 pt-1">
                      {smell.involved_files.map((fpath) => (
                        <button
                          key={fpath}
                          type="button"
                          onClick={() => onOpenCodeExplorer({ filePath: fpath })}
                          className="rounded border border-zinc-800 bg-zinc-900 px-2 py-0.5 font-mono text-[10px] text-blue-300 hover:border-blue-500/40 cursor-pointer"
                        >
                          {fpath}
                        </button>
                      ))}
                      {smell.involved_files[0] && (
                        <Button
                          size="sm"
                          variant="primary"
                          className="ml-auto h-7 px-2.5 text-[11px]"
                          disabled={planning}
                          onClick={() =>
                            void requestRefactorPlan({
                              filePath: smell.involved_files[0],
                              label: smell.involved_files[0],
                            })
                          }
                        >
                          <Wand2 className="h-3 w-3" />
                          Break Coupling
                        </Button>
                      )}
                    </div>
                  </div>
                ))
              )
            ) : overview.dead_code_candidates.length === 0 ? (
              <p className="py-10 text-center text-xs text-zinc-500">
                No unreferenced symbol candidates found.
              </p>
            ) : (
              overview.dead_code_candidates.map((cand) => (
                <div
                  key={cand.symbol_id}
                  className="space-y-2 rounded-lg border border-zinc-800/85 bg-zinc-950/75 p-3.5"
                >
                  <div className="flex flex-wrap items-center justify-between gap-2">
                    <div>
                      <span className="font-mono text-xs font-semibold text-zinc-100">
                        {cand.name}
                      </span>
                      <p className="font-mono text-[11px] text-zinc-500">
                        {cand.file_path}:L{cand.start_line}-L{cand.end_line}
                      </p>
                    </div>
                    <Badge variant="warning">{cand.confidence_level}</Badge>
                  </div>
                  <p className="flex items-start gap-1.5 text-[11px] text-zinc-400">
                    <AlertTriangle className="mt-0.5 h-3 w-3 shrink-0 text-amber-400" />
                    <span>{cand.caveat}</span>
                  </p>
                  <div className="flex items-center gap-2">
                    <Button
                      size="sm"
                      variant="outline"
                      className="h-7 px-2.5 text-[11px]"
                      onClick={() =>
                        onOpenCodeExplorer({
                          filePath: cand.file_path,
                          startLine: cand.start_line,
                          endLine: cand.end_line,
                          symbolId: cand.symbol_id,
                        })
                      }
                    >
                      <ExternalLink className="h-3 w-3" />
                      Inspect Code
                    </Button>
                  </div>
                </div>
              ))
            )}
          </CardContent>
        </Card>

        {/* Right Column: Interactive Refactor Plan */}
        <Card className="lg:col-span-5">
          <CardHeader className="py-3.5">
            <div className="flex items-center justify-between gap-2">
              <CardTitle className="flex items-center gap-2">
                <Wand2 className="h-4 w-4 text-blue-400" />
                Refactoring Plan
              </CardTitle>
              {plan && (
                <Badge variant={plan.model_used ? "info" : "default"} className="font-mono">
                  {plan.model_used ?? "Graph Analysis"}
                </Badge>
              )}
            </div>
            <CardDescription>
              {activeTarget
                ? `Target: ${activeTarget.label}`
                : "Select any hotspot or coupling smell to generate a compatibility-safe plan"}
            </CardDescription>
          </CardHeader>

          <CardContent className="space-y-4">
            <form onSubmit={handleRegenerateWithGoal} className="flex gap-2">
              <Input
                value={refactorGoal}
                onChange={(e) => setRefactorGoal(e.target.value)}
                placeholder="Optional goal (e.g. extract async helpers)..."
                className="text-xs"
              />
              <Button
                type="submit"
                size="sm"
                variant="outline"
                disabled={planning || !activeTarget}
                className="shrink-0"
              >
                {planning ? <Loader2 className="h-3.5 w-3.5 animate-spin" /> : "Refine"}
              </Button>
            </form>

            {planning ? (
              <div className="flex items-center justify-center py-12 text-xs text-zinc-500">
                <Loader2 className="mr-2 h-4 w-4 animate-spin" />
                Building refactoring plan...
              </div>
            ) : !plan ? (
              <div className="rounded-lg border border-dashed border-zinc-800 bg-zinc-950/50 px-4 py-12 text-center text-xs text-zinc-500">
                Click <span className="font-medium text-zinc-300">Refactor Plan</span> on any
                hotspot or coupling smell to inspect concrete extraction steps and caller risks.
              </div>
            ) : (
              <div className="space-y-4 text-xs">
                <div className="flex flex-wrap items-center justify-between gap-2 rounded-md border border-zinc-800 bg-zinc-950 px-3 py-2 font-mono text-[11px]">
                  <button
                    type="button"
                    onClick={() =>
                      onOpenCodeExplorer({
                        filePath: plan.target_file_path,
                        startLine: plan.start_line,
                        endLine: plan.end_line,
                      })
                    }
                    className="truncate text-blue-400 hover:underline cursor-pointer"
                  >
                    {plan.target_file_path}:L{plan.start_line}-L{plan.end_line}
                  </button>
                  <span className="text-zinc-500">
                    {plan.line_span}L · {plan.branch_count} branches
                  </span>
                </div>

                <p className="leading-relaxed text-zinc-200">{plan.summary}</p>

                <div>
                  <p className="mb-1.5 font-mono text-[10px] font-semibold uppercase tracking-wider text-zinc-400">
                    Recommended Steps
                  </p>
                  <ol className="list-decimal space-y-1.5 pl-4 text-zinc-300">
                    {plan.refactor_steps.map((step, idx) => (
                      <li key={idx} className="leading-relaxed">
                        {step}
                      </li>
                    ))}
                  </ol>
                </div>

                {plan.risk_notes.length > 0 && (
                  <div className="rounded-md border border-amber-500/25 bg-amber-500/5 p-3">
                    <p className="mb-1 font-mono text-[10px] font-semibold uppercase tracking-wider text-amber-300">
                      Caller &amp; Compatibility Notes
                    </p>
                    <ul className="space-y-1 text-[11px] text-amber-200/85">
                      {plan.risk_notes.map((risk, idx) => (
                        <li key={idx}>• {risk}</li>
                      ))}
                    </ul>
                  </div>
                )}

                {plan.incoming_callers.length > 0 && (
                  <div>
                    <p className="mb-1 font-mono text-[10px] uppercase tracking-wider text-zinc-500">
                      Incoming Callers ({plan.incoming_callers.length})
                    </p>
                    <div className="max-h-28 space-y-1 overflow-y-auto font-mono text-[10px] text-zinc-400">
                      {plan.incoming_callers.map((caller) => (
                        <div key={caller} className="truncate rounded bg-zinc-950 px-2 py-1">
                          {caller}
                        </div>
                      ))}
                    </div>
                  </div>
                )}
              </div>
            )}
          </CardContent>
        </Card>
      </div>
    </div>
  );
}
