import { useEffect, useMemo, useState } from "react";
import {
  Background,
  BackgroundVariant,
  Controls,
  type Edge,
  MarkerType,
  MiniMap,
  type Node,
  ReactFlow,
} from "@xyflow/react";
import {
  ChevronLeft,
  ChevronRight,
  ExternalLink,
  Pause,
  Play,
  RotateCcw,
  Workflow,
} from "lucide-react";

import type { ExplorerTarget } from "@/components/explorer/CodeExplorerView";
import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import { Card, CardContent, CardDescription, CardHeader, CardTitle } from "@/components/ui/card";
import { EmptyState } from "@/components/ui/empty-state";
import { Input } from "@/components/ui/input";
import {
  type CodeSymbol,
  type ExecutionFlowResponse,
  getSymbolExecutionFlow,
  listRepositorySymbols,
} from "@/lib/api";

interface ExecutionFlowViewProps {
  repoId: string | null;
  initialSymbolId: string | null;
  onOpenCodeExplorer: (target: ExplorerTarget) => void;
}

const CALLABLE_TYPES = new Set(["endpoint", "function", "method"]);

export function ExecutionFlowView({
  repoId,
  initialSymbolId,
  onOpenCodeExplorer,
}: ExecutionFlowViewProps) {
  const [callableSymbols, setCallableSymbols] = useState<CodeSymbol[]>([]);
  const [symbolSearch, setSymbolSearch] = useState("");
  const [selectedSymbolId, setSelectedSymbolId] = useState<string | null>(initialSymbolId);
  const [flow, setFlow] = useState<ExecutionFlowResponse | null>(null);
  const [loading, setLoading] = useState(false);

  const [currentStepIdx, setCurrentStepIdx] = useState<number>(0);
  const [isPlaying, setIsPlaying] = useState(false);

  useEffect(() => {
    if (initialSymbolId) {
      setSelectedSymbolId(initialSymbolId);
    }
  }, [initialSymbolId]);

  useEffect(() => {
    if (!repoId) {
      setCallableSymbols([]);
      setSelectedSymbolId(null);
      setFlow(null);
      return;
    }

    let cancelled = false;
    void (async () => {
      try {
        const resp = await listRepositorySymbols(repoId);
        if (cancelled) return;
        const callables = resp.items
          .filter((sym) => CALLABLE_TYPES.has(sym.symbol_type))
          .sort((a, b) => {
            if (a.symbol_type === "endpoint" && b.symbol_type !== "endpoint") return -1;
            if (b.symbol_type === "endpoint" && a.symbol_type !== "endpoint") return 1;
            return a.file_path.localeCompare(b.file_path) || a.start_line - b.start_line;
          });
        setCallableSymbols(callables);
        setSelectedSymbolId((prev) => {
          if (prev && callables.some((c) => c.id === prev)) return prev;
          return callables[0]?.id ?? null;
        });
      } catch {
        if (!cancelled) setCallableSymbols([]);
      }
    })();

    return () => {
      cancelled = true;
    };
  }, [repoId]);

  useEffect(() => {
    if (!repoId || !selectedSymbolId) {
      setFlow(null);
      return;
    }

    let cancelled = false;
    setLoading(true);
    setIsPlaying(false);
    setCurrentStepIdx(0);

    void (async () => {
      try {
        const resp = await getSymbolExecutionFlow(repoId, selectedSymbolId, 5);
        if (!cancelled) {
          setFlow(resp);
          setCurrentStepIdx(resp.steps.length > 0 ? 0 : -1);
        }
      } catch {
        if (!cancelled) setFlow(null);
      } finally {
        if (!cancelled) setLoading(false);
      }
    })();

    return () => {
      cancelled = true;
    };
  }, [repoId, selectedSymbolId]);

  const totalSteps = flow?.steps.length ?? 0;

  useEffect(() => {
    if (!isPlaying || totalSteps === 0) return;
    const timer = window.setInterval(() => {
      setCurrentStepIdx((prev) => {
        if (prev + 1 >= totalSteps) {
          setIsPlaying(false);
          return prev;
        }
        return prev + 1;
      });
    }, 1150);
    return () => window.clearInterval(timer);
  }, [isPlaying, totalSteps]);

  const activeStep =
    flow && currentStepIdx >= 0 && currentStepIdx < flow.steps.length
      ? flow.steps[currentStepIdx]
      : null;

  const filteredCallables = useMemo(() => {
    const q = symbolSearch.trim().toLowerCase();
    if (!q) return callableSymbols;
    return callableSymbols.filter(
      (sym) =>
        sym.name.toLowerCase().includes(q) || sym.file_path.toLowerCase().includes(q)
    );
  }, [callableSymbols, symbolSearch]);

  const { nodes, edges } = useMemo(() => {
    if (!flow) return { nodes: [] as Node[], edges: [] as Edge[] };

    const visitedEdgeDirections = new Map<string, "request" | "response">();
    if (currentStepIdx >= 0) {
      for (let i = 0; i <= currentStepIdx && i < flow.steps.length; i += 1) {
        const step = flow.steps[i];
        visitedEdgeDirections.set(step.edge_id, step.direction);
      }
    }

    const depthBuckets = new Map<number, typeof flow.nodes>();
    for (const node of flow.nodes) {
      const list = depthBuckets.get(node.depth) ?? [];
      list.push(node);
      depthBuckets.set(node.depth, list);
    }

    const rfNodes: Node[] = [];
    for (const [depth, bucket] of Array.from(depthBuckets.entries()).sort((a, b) => a[0] - b[0])) {
      bucket.forEach((item, idx) => {
        const isActiveTarget = activeStep?.active_symbol_id === item.symbol.id;
        const isActiveRequest = isActiveTarget && activeStep?.direction === "request";
        const isActiveResponse = isActiveTarget && activeStep?.direction === "response";

        rfNodes.push({
          id: item.symbol.id,
          position: { x: depth * 300, y: idx * 125 },
          data: {
            label: (
              <div className="space-y-1 text-left">
                <div className="flex items-center justify-between gap-1.5">
                  <span className="truncate font-mono text-xs font-semibold text-zinc-100">
                    {item.symbol.name}()
                  </span>
                  <span className="rounded bg-zinc-800 px-1 font-mono text-[9px] uppercase text-zinc-300">
                    {item.symbol.symbol_type}
                  </span>
                </div>
                <div className="truncate font-mono text-[10px] text-zinc-400">
                  {item.symbol.file_path}:{item.symbol.start_line}
                </div>
                {item.is_shared_callee && (
                  <div className="font-mono text-[9px] text-amber-400">
                    shared callee ({item.incoming_count_in_flow} paths)
                  </div>
                )}
              </div>
            ),
          },
          style: {
            width: 235,
            background: isActiveRequest
              ? "#172554"
              : isActiveResponse
                ? "#052e16"
                : "#09090b",
            border: isActiveRequest
              ? "2px solid #3b82f6"
              : isActiveResponse
                ? "2px solid #22c55e"
                : item.is_root
                  ? "1.5px solid #60a5fa"
                  : "1px solid #27272a",
            borderRadius: 8,
            padding: "9px 11px",
            color: "#f4f4f5",
          },
        });
      });
    }

    const rfEdges: Edge[] = flow.edges.map((edge) => {
      const isCurrentEdge = activeStep?.edge_id === edge.id;
      const isCurrentRequest = isCurrentEdge && activeStep?.direction === "request";
      const isCurrentResponse = isCurrentEdge && activeStep?.direction === "response";
      const prevDir = visitedEdgeDirections.get(edge.id);

      const stroke = isCurrentRequest
        ? "#3b82f6"
        : isCurrentResponse
          ? "#22c55e"
          : prevDir === "request"
            ? "#2563eb"
            : prevDir === "response"
              ? "#16a34a"
              : "#52525b";

      const edgeClass = isCurrentRequest
        ? "repolens-edge-request"
        : isCurrentResponse
          ? "repolens-edge-response"
          : undefined;

      const labelParts = [edge.is_async ? "async" : edge.relationship_type];
      if (edge.confidence_level === "inferred") labelParts.push("inferred");
      if (isCurrentResponse) labelParts.push("return");

      return {
        id: edge.id,
        source: edge.source_symbol_id,
        target: edge.target_symbol_id,
        className: edgeClass,
        label: labelParts.join(" · "),
        labelStyle: {
          fill: isCurrentRequest ? "#93c5fd" : isCurrentResponse ? "#86efac" : "#a1a1aa",
          fontSize: 10,
        },
        labelBgStyle: { fill: "#09090b", fillOpacity: 0.85 },
        markerEnd: isCurrentResponse
          ? undefined
          : { type: MarkerType.ArrowClosed, color: stroke },
        markerStart: isCurrentResponse
          ? { type: MarkerType.ArrowClosed, color: "#22c55e" }
          : undefined,
        style: {
          stroke,
          strokeWidth: isCurrentEdge ? 2.5 : prevDir ? 1.75 : 1.2,
          strokeDasharray: edge.confidence_level === "inferred" && !isCurrentEdge ? "4 4" : undefined,
        },
      };
    });

    return { nodes: rfNodes, edges: rfEdges };
  }, [flow, activeStep, currentStepIdx]);

  if (!repoId) {
    return (
      <EmptyState
        icon={Workflow}
        title="No Repository Selected"
        description="Ingest or select an analyzed repository to trace endpoint or function execution flows with request and return animations."
      />
    );
  }

  const progressPct =
    totalSteps > 0 && currentStepIdx >= 0
      ? Math.round(((currentStepIdx + 1) / totalSteps) * 100)
      : 0;

  return (
    <div className="space-y-5">
      <Card>
        <CardContent className="space-y-3 py-3">
          <div className="flex flex-col gap-3 lg:flex-row lg:items-center lg:justify-between">
            <div className="flex flex-1 flex-wrap items-center gap-2">
              <Input
                value={symbolSearch}
                onChange={(e) => setSymbolSearch(e.target.value)}
                placeholder="Filter endpoints, functions, methods..."
                className="w-56 font-mono text-xs"
              />
              <select
                aria-label="Entry point symbol"
                value={selectedSymbolId ?? ""}
                onChange={(e) => setSelectedSymbolId(e.target.value)}
                className="h-9 max-w-md flex-1 rounded-md border border-zinc-800 bg-zinc-950 px-2.5 font-mono text-xs text-zinc-100 focus:outline-none focus:ring-1 focus:ring-blue-500"
              >
                {filteredCallables.length === 0 ? (
                  <option value="">No callable symbols found (run Parse AST first)</option>
                ) : (
                  filteredCallables.map((sym) => (
                    <option key={sym.id} value={sym.id}>
                      [{sym.symbol_type}] {sym.name} — {sym.file_path}:{sym.start_line}
                    </option>
                  ))
                )}
              </select>
            </div>

            <div className="flex flex-wrap items-center gap-2">
              <Button
                size="sm"
                variant="outline"
                disabled={totalSteps === 0}
                onClick={() => {
                  setIsPlaying(false);
                  setCurrentStepIdx(0);
                }}
              >
                <RotateCcw className="h-3.5 w-3.5" />
                Reset
              </Button>
              <Button
                size="sm"
                variant="outline"
                disabled={totalSteps === 0 || currentStepIdx <= 0}
                onClick={() => {
                  setIsPlaying(false);
                  setCurrentStepIdx((prev) => Math.max(0, prev - 1));
                }}
              >
                <ChevronLeft className="h-3.5 w-3.5" />
                Prev
              </Button>
              <Button
                size="sm"
                variant="primary"
                disabled={totalSteps === 0}
                onClick={() => {
                  if (currentStepIdx + 1 >= totalSteps) setCurrentStepIdx(0);
                  setIsPlaying((prev) => !prev);
                }}
              >
                {isPlaying ? (
                  <>
                    <Pause className="h-3.5 w-3.5" />
                    Pause
                  </>
                ) : (
                  <>
                    <Play className="h-3.5 w-3.5" />
                    Play Flow
                  </>
                )}
              </Button>
              <Button
                size="sm"
                variant="outline"
                disabled={totalSteps === 0 || currentStepIdx + 1 >= totalSteps}
                onClick={() => {
                  setIsPlaying(false);
                  setCurrentStepIdx((prev) => Math.min(totalSteps - 1, prev + 1));
                }}
              >
                Next
                <ChevronRight className="h-3.5 w-3.5" />
              </Button>
            </div>
          </div>

          {totalSteps > 0 && (
            <div className="flex items-center gap-3">
              <div className="h-1 flex-1 overflow-hidden rounded-full bg-zinc-900">
                <div
                  className={
                    activeStep?.direction === "response"
                      ? "h-full rounded-full bg-emerald-500 transition-all duration-300"
                      : "h-full rounded-full bg-blue-500 transition-all duration-300"
                  }
                  style={{ width: `${progressPct}%` }}
                />
              </div>
              <span className="font-mono text-[11px] tabular-nums text-zinc-400">
                {currentStepIdx + 1}/{totalSteps}
              </span>
            </div>
          )}
        </CardContent>
      </Card>

      <div className="grid gap-4 lg:grid-cols-12">
        <Card className="overflow-hidden lg:col-span-8">
          <CardHeader className="py-3">
            <div className="flex flex-wrap items-center justify-between gap-2">
              <div>
                <CardTitle className="flex items-center gap-2 text-sm">
                  <Workflow className="h-4 w-4 text-blue-400" />
                  Tree-Based Execution Flow
                </CardTitle>
                <CardDescription>
                  Blue animates outgoing request/call execution; Green animates supported return
                  flow
                </CardDescription>
              </div>
              {flow && (
                <Badge variant="default" className="font-mono">
                  {flow.nodes.length} nodes · {flow.edges.length} edges · {flow.steps.length} steps
                </Badge>
              )}
            </div>
          </CardHeader>
          <CardContent className="p-0">
            <div className="h-[62vh] w-full bg-[#070709]">
              {loading ? (
                <div className="flex h-full items-center justify-center text-xs text-zinc-500">
                  Tracing execution flow...
                </div>
              ) : nodes.length === 0 ? (
                <div className="flex h-full items-center justify-center text-xs text-zinc-500">
                  Select a parsed endpoint, function, or method above to visualize its call flow.
                </div>
              ) : (
                <ReactFlow
                  nodes={nodes}
                  edges={edges}
                  fitView
                  onNodeClick={(_event, node) => {
                    const matched = flow?.nodes.find((n) => n.symbol.id === node.id);
                    if (matched) {
                      onOpenCodeExplorer({
                        filePath: matched.symbol.file_path,
                        startLine: matched.symbol.start_line,
                        endLine: matched.symbol.end_line,
                        symbolId: matched.symbol.id,
                      });
                    }
                  }}
                >
                  <Background variant={BackgroundVariant.Dots} color="#27272a" gap={20} size={1} />
                  <Controls />
                  <MiniMap nodeColor="#27272a" maskColor="rgba(9,9,11,0.75)" />
                </ReactFlow>
              )}
            </div>
          </CardContent>
        </Card>

        <Card className="lg:col-span-4">
          <CardHeader className="py-3">
            <CardTitle className="text-xs uppercase tracking-wider text-zinc-400">
              Step-by-Step Context
            </CardTitle>
            <CardDescription>
              {activeStep
                ? `Step ${activeStep.step_index} of ${totalSteps}`
                : "No outgoing call steps detected from this symbol"}
            </CardDescription>
          </CardHeader>
          <CardContent className="space-y-4">
            {activeStep && (
              <div className="space-y-2.5 rounded-md border border-zinc-800 bg-zinc-950 p-3">
                <div className="flex flex-wrap items-center justify-between gap-2">
                  <Badge variant={activeStep.direction === "request" ? "info" : "success"}>
                    {activeStep.direction === "request"
                      ? "Request / Execution"
                      : "Response / Return"}
                  </Badge>
                  <Badge
                    variant={
                      activeStep.confidence_level === "statically_confirmed"
                        ? "success"
                        : "warning"
                    }
                  >
                    {activeStep.confidence_level === "statically_confirmed"
                      ? "confirmed"
                      : "inferred"}
                  </Badge>
                </div>

                <p className="font-mono text-xs font-semibold text-zinc-100">{activeStep.label}</p>
                <p className="font-mono text-[11px] text-zinc-400">
                  {activeStep.source_name}() → {activeStep.target_name}()
                </p>
                {activeStep.is_async && (
                  <p className="text-[11px] text-amber-400">
                    Asynchronous edge (`await`): no synchronous call-stack return assumed.
                  </p>
                )}
                {activeStep.file_path && (
                  <div className="flex items-center justify-between gap-2 pt-1">
                    <span className="truncate font-mono text-[11px] text-zinc-400">
                      {activeStep.file_path}:{activeStep.line_number ?? 1}
                    </span>
                    <Button
                      size="sm"
                      variant="outline"
                      onClick={() =>
                        onOpenCodeExplorer({
                          filePath: activeStep.file_path!,
                          startLine: activeStep.line_number ?? 1,
                          symbolId: activeStep.active_symbol_id,
                        })
                      }
                    >
                      <ExternalLink className="h-3 w-3" />
                      Code
                    </Button>
                  </div>
                )}
              </div>
            )}

            {flow && flow.incoming_callers.length > 0 && (
              <div>
                <p className="mb-1.5 text-xs font-medium text-zinc-300">
                  Multiple / Incoming Callers ({flow.incoming_callers.length})
                </p>
                <div className="space-y-1">
                  {flow.incoming_callers.map((caller) => (
                    <button
                      key={caller.id}
                      type="button"
                      onClick={() => setSelectedSymbolId(caller.source_symbol_id)}
                      className="flex w-full items-center justify-between rounded border border-zinc-800 bg-zinc-950 px-2.5 py-1.5 font-mono text-[11px] text-zinc-300 hover:bg-zinc-900"
                    >
                      <span>Trace from caller</span>
                      <span className="text-zinc-500">
                        {caller.call_site_file_path}:{caller.call_site_line}
                      </span>
                    </button>
                  ))}
                </div>
              </div>
            )}

            {flow && flow.steps.length > 0 && (
              <div>
                <p className="mb-1.5 text-xs font-medium text-zinc-300">Execution Sequence</p>
                <div className="max-h-56 space-y-1 overflow-y-auto">
                  {flow.steps.map((step, idx) => (
                    <button
                      key={`${step.step_index}-${step.direction}`}
                      type="button"
                      onClick={() => {
                        setIsPlaying(false);
                        setCurrentStepIdx(idx);
                      }}
                      className={`flex w-full items-center justify-between gap-2 rounded border px-2.5 py-1.5 text-left font-mono text-[11px] ${
                        idx === currentStepIdx
                          ? step.direction === "request"
                            ? "border-blue-500/60 bg-blue-500/15 text-blue-200"
                            : "border-emerald-500/60 bg-emerald-500/15 text-emerald-200"
                          : "border-zinc-800 bg-zinc-950 text-zinc-400 hover:bg-zinc-900"
                      }`}
                    >
                      <span className="truncate">
                        {step.step_index}. {step.label}
                      </span>
                      <span
                        className={
                          step.direction === "request" ? "text-blue-400" : "text-emerald-400"
                        }
                      >
                        {step.direction === "request" ? "REQ" : "RES"}
                      </span>
                    </button>
                  ))}
                </div>
              </div>
            )}
          </CardContent>
        </Card>
      </div>
    </div>
  );
}
