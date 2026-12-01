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
import { ArrowDownLeft, ArrowUpRight, ExternalLink, Search, Share2 } from "lucide-react";

import type { ExplorerTarget } from "@/components/explorer/CodeExplorerView";
import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import { Card, CardContent, CardDescription, CardHeader, CardTitle } from "@/components/ui/card";
import { EmptyState } from "@/components/ui/empty-state";
import { Input } from "@/components/ui/input";
import {
  type CodeKnowledgeGraphResponse,
  type CodeSymbol,
  getRepositoryGraph,
} from "@/lib/api";

interface DependencyGraphViewProps {
  repoId: string | null;
  onOpenCodeExplorer: (target: ExplorerTarget) => void;
}

export function DependencyGraphView({
  repoId,
  onOpenCodeExplorer,
}: DependencyGraphViewProps) {
  const [graph, setGraph] = useState<CodeKnowledgeGraphResponse | null>(null);
  const [selectedFileId, setSelectedFileId] = useState<string | null>(null);
  const [fileFilter, setFileFilter] = useState("");
  const [loading, setLoading] = useState(false);

  useEffect(() => {
    if (!repoId) {
      setGraph(null);
      setSelectedFileId(null);
      return;
    }

    let cancelled = false;
    setLoading(true);
    void (async () => {
      try {
        const resp = await getRepositoryGraph(repoId, { relationshipType: "imports" });
        if (!cancelled) {
          setGraph(resp);
          const firstFile = resp.nodes.find((n) => n.symbol_type === "file");
          setSelectedFileId(firstFile?.id ?? null);
        }
      } catch {
        if (!cancelled) setGraph(null);
      } finally {
        if (!cancelled) setLoading(false);
      }
    })();

    return () => {
      cancelled = true;
    };
  }, [repoId]);

  const fileNodes = useMemo(() => {
    const base = (graph?.nodes ?? []).filter((n) => n.symbol_type === "file");
    const q = fileFilter.trim().toLowerCase();
    if (!q) return base;
    return base.filter((n) => n.file_path.toLowerCase().includes(q));
  }, [graph, fileFilter]);

  const fileEdges = useMemo(() => {
    const fileIds = new Set(fileNodes.map((n) => n.id));
    return (graph?.edges ?? []).filter(
      (e) => fileIds.has(e.source_symbol_id) && fileIds.has(e.target_symbol_id)
    );
  }, [graph, fileNodes]);

  const { nodes, edges } = useMemo(() => {
    const inDegree = new Map<string, number>();
    const outDegree = new Map<string, number>();
    for (const edge of fileEdges) {
      outDegree.set(edge.source_symbol_id, (outDegree.get(edge.source_symbol_id) ?? 0) + 1);
      inDegree.set(edge.target_symbol_id, (inDegree.get(edge.target_symbol_id) ?? 0) + 1);
    }

    const connectedSet = new Set<string>();
    if (selectedFileId) {
      connectedSet.add(selectedFileId);
      for (const edge of fileEdges) {
        if (edge.source_symbol_id === selectedFileId) connectedSet.add(edge.target_symbol_id);
        if (edge.target_symbol_id === selectedFileId) connectedSet.add(edge.source_symbol_id);
      }
    }

    // Place files in a clean multi-column grid sorted by connectivity.
    const sortedFiles = [...fileNodes].sort((a, b) => {
      const scoreA = (inDegree.get(a.id) ?? 0) + (outDegree.get(a.id) ?? 0);
      const scoreB = (inDegree.get(b.id) ?? 0) + (outDegree.get(b.id) ?? 0);
      return scoreB - scoreA || a.file_path.localeCompare(b.file_path);
    });

    const cols = Math.max(2, Math.min(4, Math.ceil(Math.sqrt(sortedFiles.length || 1))));
    const rfNodes: Node[] = sortedFiles.map((sym, idx) => {
      const col = idx % cols;
      const row = Math.floor(idx / cols);
      const isSelected = sym.id === selectedFileId;
      const isConnected = connectedSet.has(sym.id);
      const dimmed = selectedFileId !== null && !isConnected;

      return {
        id: sym.id,
        position: { x: col * 270, y: row * 115 },
        data: {
          label: (
            <div className="space-y-1 text-left">
              <div className="truncate font-mono text-xs font-semibold text-zinc-100">
                {sym.name}
              </div>
              <div className="truncate font-mono text-[10px] text-zinc-500">{sym.file_path}</div>
            </div>
          ),
        },
        style: {
          width: 220,
          background: isSelected ? "#172554" : "#09090b",
          border: isSelected
            ? "1.5px solid #3b82f6"
            : isConnected && selectedFileId
              ? "1px solid #22c55e"
              : "1px solid #27272a",
          borderRadius: 8,
          padding: "8px 10px",
          opacity: dimmed ? 0.25 : 1,
          color: "#f4f4f5",
        },
      };
    });

    const rfEdges: Edge[] = fileEdges.map((edge) => {
      const isOutgoing = edge.source_symbol_id === selectedFileId;
      const isIncoming = edge.target_symbol_id === selectedFileId;
      const isHighlighted = isOutgoing || isIncoming;
      const stroke = isOutgoing ? "#3b82f6" : isIncoming ? "#22c55e" : "#52525b";

      return {
        id: edge.id,
        source: edge.source_symbol_id,
        target: edge.target_symbol_id,
        animated: isHighlighted,
        markerEnd: { type: MarkerType.ArrowClosed, color: stroke },
        style: {
          stroke,
          strokeWidth: isHighlighted ? 2 : 1.1,
          opacity: selectedFileId && !isHighlighted ? 0.15 : 0.9,
        },
      };
    });

    return { nodes: rfNodes, edges: rfEdges };
  }, [fileNodes, fileEdges, selectedFileId]);

  const selectedFile: CodeSymbol | null = useMemo(
    () => fileNodes.find((n) => n.id === selectedFileId) ?? null,
    [fileNodes, selectedFileId]
  );

  const { incomingFiles, outgoingFiles } = useMemo(() => {
    if (!selectedFileId) return { incomingFiles: [], outgoingFiles: [] };
    const byId = new Map(fileNodes.map((n) => [n.id, n]));
    const inc = fileEdges
      .filter((e) => e.target_symbol_id === selectedFileId)
      .map((e) => byId.get(e.source_symbol_id))
      .filter((n): n is CodeSymbol => Boolean(n));
    const out = fileEdges
      .filter((e) => e.source_symbol_id === selectedFileId)
      .map((e) => byId.get(e.target_symbol_id))
      .filter((n): n is CodeSymbol => Boolean(n));
    return { incomingFiles: inc, outgoingFiles: out };
  }, [fileNodes, fileEdges, selectedFileId]);

  if (!repoId) {
    return (
      <EmptyState
        icon={Share2}
        title="No Repository Selected"
        description="Ingest or select an analyzed repository to inspect file-level imports and dependency coupling."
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
                <Share2 className="h-4 w-4 text-emerald-400" />
                File &amp; Module Dependency Graph
              </CardTitle>
              <CardDescription>
                Select any file node to highlight incoming dependents (green) and outgoing imports
                (blue)
              </CardDescription>
            </div>
            <div className="flex items-center gap-2">
              <div className="relative w-44">
                <Search className="pointer-events-none absolute left-2.5 top-2 h-3.5 w-3.5 text-zinc-500" />
                <Input
                  value={fileFilter}
                  onChange={(e) => setFileFilter(e.target.value)}
                  placeholder="Filter files..."
                  className="h-7.5 pl-8 font-mono text-[11px]"
                />
              </div>
              <Badge variant="default" className="font-mono">
                {fileNodes.length} files · {fileEdges.length} imports
              </Badge>
            </div>
          </div>
        </CardHeader>
        <CardContent className="p-0">
          <div className="relative h-[68vh] w-full bg-[#070709]">
            <div className="pointer-events-none absolute right-3 top-3 z-10 flex items-center gap-3 rounded-md border border-zinc-800/80 bg-zinc-950/85 px-2.5 py-1 font-mono text-[10px] text-zinc-400 backdrop-blur-xs">
              <span className="flex items-center gap-1">
                <span className="h-2 w-2 rounded-full bg-blue-500" />
                Outgoing Import
              </span>
              <span className="flex items-center gap-1">
                <span className="h-2 w-2 rounded-full bg-emerald-500" />
                Incoming Dependent
              </span>
            </div>
            {loading ? (
              <div className="flex h-full items-center justify-center text-xs text-zinc-500">
                Loading dependency graph...
              </div>
            ) : nodes.length === 0 ? (
              <div className="flex h-full items-center justify-center text-xs text-zinc-500">
                No matching files found. Adjust filter or run Parse AST first.
              </div>
            ) : (
              <ReactFlow
                nodes={nodes}
                edges={edges}
                fitView
                onNodeClick={(_event, node) => setSelectedFileId(node.id)}
                onPaneClick={() => setSelectedFileId(null)}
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
          <div className="flex items-center justify-between gap-2">
            <CardTitle className="truncate font-mono text-xs">
              {selectedFile ? selectedFile.file_path : "Dependency Inspector"}
            </CardTitle>
            {selectedFile && (
              <Button
                size="sm"
                variant="outline"
                onClick={() =>
                  onOpenCodeExplorer({
                    filePath: selectedFile.file_path,
                    symbolId: selectedFile.id,
                  })
                }
              >
                <ExternalLink className="h-3 w-3" />
                Source
              </Button>
            )}
          </div>
          <CardDescription>
            {selectedFile
              ? `${incomingFiles.length} incoming · ${outgoingFiles.length} outgoing`
              : "Click a file node to inspect its dependencies"}
          </CardDescription>
        </CardHeader>
        <CardContent className="space-y-4">
          {selectedFile ? (
            <>
              <div>
                <p className="mb-1.5 flex items-center gap-1.5 text-xs font-medium text-zinc-300">
                  <ArrowDownLeft className="h-3.5 w-3.5 text-emerald-400" />
                  Imported By ({incomingFiles.length})
                </p>
                <div className="max-h-44 space-y-1 overflow-y-auto">
                  {incomingFiles.length === 0 ? (
                    <p className="text-xs text-zinc-500">No incoming file imports.</p>
                  ) : (
                    incomingFiles.map((file) => (
                      <button
                        key={file.id}
                        type="button"
                        onClick={() => setSelectedFileId(file.id)}
                        className="block w-full truncate rounded border border-zinc-800 bg-zinc-950 px-2.5 py-1.5 text-left font-mono text-[11px] text-zinc-300 hover:bg-zinc-900"
                      >
                        {file.file_path}
                      </button>
                    ))
                  )}
                </div>
              </div>

              <div>
                <p className="mb-1.5 flex items-center gap-1.5 text-xs font-medium text-zinc-300">
                  <ArrowUpRight className="h-3.5 w-3.5 text-blue-400" />
                  Imports ({outgoingFiles.length})
                </p>
                <div className="max-h-44 space-y-1 overflow-y-auto">
                  {outgoingFiles.length === 0 ? (
                    <p className="text-xs text-zinc-500">No internal repo imports.</p>
                  ) : (
                    outgoingFiles.map((file) => (
                      <button
                        key={file.id}
                        type="button"
                        onClick={() => setSelectedFileId(file.id)}
                        className="block w-full truncate rounded border border-zinc-800 bg-zinc-950 px-2.5 py-1.5 text-left font-mono text-[11px] text-zinc-300 hover:bg-zinc-900"
                      >
                        {file.file_path}
                      </button>
                    ))
                  )}
                </div>
              </div>
            </>
          ) : (
            <p className="py-12 text-center text-xs text-zinc-500">
              Select a node in the graph to highlight connected files and jump to source.
            </p>
          )}
        </CardContent>
      </Card>
    </div>
  );
}
