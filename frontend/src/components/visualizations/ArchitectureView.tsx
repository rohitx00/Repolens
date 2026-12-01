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
import { ExternalLink, FileCode2, Network } from "lucide-react";

import type { ExplorerTarget } from "@/components/explorer/CodeExplorerView";
import { Badge } from "@/components/ui/badge";
import { Card, CardContent, CardDescription, CardHeader, CardTitle } from "@/components/ui/card";
import { EmptyState } from "@/components/ui/empty-state";
import {
  type ArchitectureModule,
  type ArchitectureOverviewResponse,
  getRepositoryArchitecture,
} from "@/lib/api";

interface ArchitectureViewProps {
  repoId: string | null;
  onOpenCodeExplorer: (target: ExplorerTarget) => void;
}

const ROLE_COLUMN_ORDER: Record<string, number> = {
  "UI & Views": 0,
  "API / Routes": 1,
  "Domain Services": 2,
  "Data & Schemas": 3,
  "Core / Utilities": 4,
  Module: 4,
  Tests: 5,
};

export function ArchitectureView({ repoId, onOpenCodeExplorer }: ArchitectureViewProps) {
  const [data, setData] = useState<ArchitectureOverviewResponse | null>(null);
  const [selectedModuleKey, setSelectedModuleKey] = useState<string | null>(null);
  const [loading, setLoading] = useState(false);

  useEffect(() => {
    if (!repoId) {
      setData(null);
      setSelectedModuleKey(null);
      return;
    }

    let cancelled = false;
    setLoading(true);
    void (async () => {
      try {
        const resp = await getRepositoryArchitecture(repoId);
        if (!cancelled) {
          setData(resp);
          setSelectedModuleKey(resp.modules[0]?.module_key ?? null);
        }
      } catch {
        if (!cancelled) setData(null);
      } finally {
        if (!cancelled) setLoading(false);
      }
    })();

    return () => {
      cancelled = true;
    };
  }, [repoId]);

  const { nodes, edges } = useMemo(() => {
    if (!data) return { nodes: [] as Node[], edges: [] as Edge[] };

    const columnBuckets = new Map<number, ArchitectureModule[]>();
    for (const mod of data.modules) {
      const col = ROLE_COLUMN_ORDER[mod.role] ?? 4;
      const list = columnBuckets.get(col) ?? [];
      list.push(mod);
      columnBuckets.set(col, list);
    }

    const sortedCols = Array.from(columnBuckets.keys()).sort((a, b) => a - b);
    const builtNodes: Node[] = [];

    sortedCols.forEach((colKey, visualColIdx) => {
      const mods = columnBuckets.get(colKey) ?? [];
      mods.forEach((mod, rowIdx) => {
        const isSelected = mod.module_key === selectedModuleKey;
        const isConnected =
          selectedModuleKey !== null &&
          data.edges.some(
            (e) =>
              (e.source_module === selectedModuleKey && e.target_module === mod.module_key) ||
              (e.target_module === selectedModuleKey && e.source_module === mod.module_key)
          );
        const dimmed = selectedModuleKey !== null && !isSelected && !isConnected;

        builtNodes.push({
          id: mod.module_key,
          position: { x: visualColIdx * 280, y: rowIdx * 135 },
          data: {
            label: (
              <div className="space-y-1 text-left">
                <div className="flex items-center justify-between gap-2">
                  <span className="truncate font-mono text-xs font-semibold text-zinc-100">
                    {mod.label}
                  </span>
                </div>
                <div className="text-[10px] text-blue-400">{mod.role}</div>
                <div className="font-mono text-[10px] text-zinc-400">
                  {mod.file_count} files · {mod.symbol_count} symbols
                </div>
              </div>
            ),
          },
          style: {
            width: 225,
            background: isSelected ? "#172554" : "#09090b",
            border: isSelected
              ? "1.5px solid #3b82f6"
              : isConnected
                ? "1px solid #22c55e"
                : "1px solid #27272a",
            borderRadius: 8,
            padding: "10px 12px",
            opacity: dimmed ? 0.35 : 1,
            color: "#f4f4f5",
          },
        });
      });
    });

    const builtEdges: Edge[] = data.edges.map((edge) => {
      const isOutgoing = edge.source_module === selectedModuleKey;
      const isIncoming = edge.target_module === selectedModuleKey;
      const isHighlighted = isOutgoing || isIncoming;
      const stroke = isOutgoing ? "#3b82f6" : isIncoming ? "#22c55e" : "#52525b";

      return {
        id: `${edge.source_module}->${edge.target_module}`,
        source: edge.source_module,
        target: edge.target_module,
        animated: isHighlighted,
        label: `${edge.edge_count} (${edge.relationship_types.join(", ")})`,
        labelStyle: { fill: "#a1a1aa", fontSize: 10 },
        labelBgStyle: { fill: "#09090b", fillOpacity: 0.85 },
        markerEnd: { type: MarkerType.ArrowClosed, color: stroke },
        style: {
          stroke,
          strokeWidth: isHighlighted ? 2 : 1.25,
          opacity: selectedModuleKey && !isHighlighted ? 0.2 : 1,
        },
      };
    });

    return { nodes: builtNodes, edges: builtEdges };
  }, [data, selectedModuleKey]);

  const selectedModule = useMemo(
    () => data?.modules.find((m) => m.module_key === selectedModuleKey) ?? null,
    [data, selectedModuleKey]
  );

  if (!repoId) {
    return (
      <EmptyState
        icon={Network}
        title="No Repository Selected"
        description="Ingest or select an analyzed repository to explore module boundaries and cross-layer dependencies."
      />
    );
  }

  return (
    <div className="grid gap-5 lg:grid-cols-12">
      <Card className="overflow-hidden lg:col-span-8">
        <CardHeader className="py-3">
          <div className="flex flex-wrap items-center justify-between gap-2">
            <div>
              <CardTitle className="flex items-center gap-2 text-sm">
                <Network className="h-4 w-4 text-blue-400" />
                Architecture Module Graph
              </CardTitle>
              <CardDescription>
                Directory/package modules and cross-module dependencies (click a module to inspect)
              </CardDescription>
            </div>
            {data && (
              <Badge variant="default" className="font-mono">
                {data.modules.length} modules · {data.edges.length} links
              </Badge>
            )}
          </div>
        </CardHeader>
        <CardContent className="p-0">
          <div className="relative h-[68vh] w-full bg-[#070709]">
            <div className="pointer-events-none absolute right-3 top-3 z-10 flex items-center gap-3 rounded-md border border-zinc-800/80 bg-zinc-950/85 px-2.5 py-1 font-mono text-[10px] text-zinc-400 backdrop-blur-xs">
              <span className="flex items-center gap-1">
                <span className="h-2 w-2 rounded-full bg-blue-500" />
                Outgoing
              </span>
              <span className="flex items-center gap-1">
                <span className="h-2 w-2 rounded-full bg-emerald-500" />
                Incoming
              </span>
            </div>
            {loading ? (
              <div className="flex h-full items-center justify-center text-xs text-zinc-500">
                Loading architecture graph...
              </div>
            ) : nodes.length === 0 ? (
              <div className="flex h-full items-center justify-center text-xs text-zinc-500">
                No modules available. Run ingestion &amp; Parse AST first.
              </div>
            ) : (
              <ReactFlow
                nodes={nodes}
                edges={edges}
                fitView
                onNodeClick={(_event, node) => setSelectedModuleKey(node.id)}
                onPaneClick={() => setSelectedModuleKey(null)}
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
          <CardTitle className="font-mono text-xs">
            {selectedModule ? selectedModule.label : "Module Details"}
          </CardTitle>
          <CardDescription>
            {selectedModule
              ? `${selectedModule.role} · ${selectedModule.file_count} files`
              : "Select a module node in the canvas"}
          </CardDescription>
        </CardHeader>
        <CardContent className="space-y-4">
          {selectedModule ? (
            <>
              <div className="grid grid-cols-2 gap-2 text-xs">
                <div className="rounded border border-zinc-800 bg-zinc-950 p-2.5">
                  <p className="text-[11px] text-zinc-500">Incoming Edges</p>
                  <p className="font-mono text-sm font-semibold text-emerald-400">
                    {selectedModule.incoming_edge_count}
                  </p>
                </div>
                <div className="rounded border border-zinc-800 bg-zinc-950 p-2.5">
                  <p className="text-[11px] text-zinc-500">Outgoing Edges</p>
                  <p className="font-mono text-sm font-semibold text-blue-400">
                    {selectedModule.outgoing_edge_count}
                  </p>
                </div>
              </div>

              <div className="flex flex-wrap gap-1.5">
                {Object.entries(selectedModule.languages).map(([lang, count]) => (
                  <Badge key={lang} variant="info" className="font-mono">
                    {lang}: {count}
                  </Badge>
                ))}
              </div>

              <div>
                <p className="mb-2 text-xs font-medium text-zinc-300">
                  Files in Module ({selectedModule.file_paths.length})
                </p>
                <div className="max-h-72 divide-y divide-zinc-800/70 overflow-y-auto rounded-md border border-zinc-800 bg-zinc-950">
                  {selectedModule.file_paths.map((filePath) => (
                    <button
                      key={filePath}
                      type="button"
                      onClick={() => onOpenCodeExplorer({ filePath })}
                      className="flex w-full items-center justify-between gap-2 px-3 py-2 text-left font-mono text-[11px] text-zinc-300 hover:bg-zinc-900"
                    >
                      <span className="flex min-w-0 items-center gap-1.5 truncate">
                        <FileCode2 className="h-3.5 w-3.5 shrink-0 text-zinc-500" />
                        <span className="truncate">{filePath}</span>
                      </span>
                      <ExternalLink className="h-3 w-3 shrink-0 text-zinc-500" />
                    </button>
                  ))}
                </div>
              </div>
            </>
          ) : (
            <p className="py-12 text-center text-xs text-zinc-500">
              Click any architecture module on the left to inspect its files and cross-module
              dependencies.
            </p>
          )}
        </CardContent>
      </Card>
    </div>
  );
}
