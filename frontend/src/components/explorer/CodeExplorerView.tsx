import { useCallback, useEffect, useMemo, useRef, useState } from "react";
import {
  ArrowDownLeft,
  ArrowUpRight,
  Check,
  ChevronDown,
  ChevronRight,
  Copy,
  FileCode2,
  Folder,
  FolderOpen,
  FolderTree,
  Search,
  Workflow,
} from "lucide-react";

import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import { Card, CardContent, CardDescription, CardHeader, CardTitle } from "@/components/ui/card";
import { EmptyState } from "@/components/ui/empty-state";
import { Input } from "@/components/ui/input";
import {
  type RepositoryFileContent,
  type RepositoryTreeNode,
  type SymbolDetailResponse,
  type TreeSymbol,
  getRepositoryFileContent,
  getRepositoryTree,
  getSymbolDetail,
} from "@/lib/api";

export interface ExplorerTarget {
  filePath: string;
  startLine?: number;
  endLine?: number;
  symbolId?: string;
}

interface CodeExplorerViewProps {
  repoId: string | null;
  target: ExplorerTarget | null;
  onOpenExecutionFlow: (symbolId: string) => void;
}

export function CodeExplorerView({
  repoId,
  target,
  onOpenExecutionFlow,
}: CodeExplorerViewProps) {
  const [tree, setTree] = useState<RepositoryTreeNode[]>([]);
  const [treeSearch, setTreeSearch] = useState("");
  const [expandedFolders, setExpandedFolders] = useState<Set<string>>(new Set());
  const [expandedFiles, setExpandedFiles] = useState<Set<string>>(new Set());
  const [copiedPath, setCopiedPath] = useState(false);

  const [activeFilePath, setActiveFilePath] = useState<string | null>(null);
  const [fileContent, setFileContent] = useState<RepositoryFileContent | null>(null);
  const [loadingFile, setLoadingFile] = useState(false);
  const [fileError, setFileError] = useState<string | null>(null);

  const [highlightRange, setHighlightRange] = useState<{ start: number; end: number } | null>(
    null
  );
  const [symbolDetail, setSymbolDetail] = useState<SymbolDetailResponse | null>(null);

  const lineRefs = useRef<Record<number, HTMLDivElement | null>>({});

  useEffect(() => {
    if (!repoId) {
      setTree([]);
      setFileContent(null);
      setSymbolDetail(null);
      return;
    }

    let cancelled = false;
    void (async () => {
      try {
        const resp = await getRepositoryTree(repoId);
        if (cancelled) return;
        setTree(resp.items);
        // Auto-expand top-level folders so tree feels immediately navigable.
        const initialFolders = new Set(
          resp.items.filter((item) => item.node_type === "folder").map((item) => item.path)
        );
        setExpandedFolders(initialFolders);
      } catch {
        if (!cancelled) setTree([]);
      }
    })();

    return () => {
      cancelled = true;
    };
  }, [repoId]);

  const openFile = useCallback(
    async (
      filePath: string,
      range?: { start: number; end: number } | null,
      symbolId?: string
    ) => {
      if (!repoId) return;
      setActiveFilePath(filePath);
      setHighlightRange(range ?? null);
      setLoadingFile(true);
      setFileError(null);

      // Expand ancestor folders in tree
      const segments = filePath.split("/");
      if (segments.length > 1) {
        setExpandedFolders((prev) => {
          const next = new Set(prev);
          for (let i = 1; i < segments.length; i += 1) {
            next.add(segments.slice(0, i).join("/"));
          }
          return next;
        });
      }
      setExpandedFiles((prev) => new Set(prev).add(filePath));

      try {
        const [contentResp, symResp] = await Promise.all([
          getRepositoryFileContent(repoId, filePath),
          symbolId ? getSymbolDetail(repoId, symbolId).catch(() => null) : Promise.resolve(null),
        ]);
        setFileContent(contentResp);
        setSymbolDetail(symResp);
      } catch (err) {
        setFileContent(null);
        setFileError(err instanceof Error ? err.message : "Failed to load file");
      } finally {
        setLoadingFile(false);
      }
    },
    [repoId]
  );

  useEffect(() => {
    if (!target || !repoId) return;
    const range =
      target.startLine && target.endLine
        ? { start: target.startLine, end: target.endLine }
        : target.startLine
          ? { start: target.startLine, end: target.startLine }
          : null;
    void openFile(target.filePath, range, target.symbolId);
  }, [target, repoId, openFile]);

  useEffect(() => {
    if (!highlightRange || !fileContent) return;
    const el = lineRefs.current[highlightRange.start];
    if (el) {
      el.scrollIntoView({ behavior: "smooth", block: "center" });
    }
  }, [highlightRange, fileContent]);

  const toggleFolder = (path: string) => {
    setExpandedFolders((prev) => {
      const next = new Set(prev);
      if (next.has(path)) next.delete(path);
      else next.add(path);
      return next;
    });
  };

  const toggleFileSymbols = (path: string) => {
    setExpandedFiles((prev) => {
      const next = new Set(prev);
      if (next.has(path)) next.delete(path);
      else next.add(path);
      return next;
    });
  };

  const lines = useMemo(
    () => (fileContent ? fileContent.content.split(/\r?\n/) : []),
    [fileContent]
  );

  const filteredTree = useMemo(() => {
    const q = treeSearch.trim().toLowerCase();
    if (!q) return tree;
    const filterNodes = (nodes: RepositoryTreeNode[]): RepositoryTreeNode[] => {
      const acc: RepositoryTreeNode[] = [];
      for (const node of nodes) {
        if (node.node_type === "folder") {
          const matchingChildren = filterNodes(node.children);
          if (node.path.toLowerCase().includes(q) || matchingChildren.length > 0) {
            acc.push({ ...node, children: matchingChildren });
          }
        } else if (
          node.path.toLowerCase().includes(q) ||
          node.symbols.some((s) => s.name.toLowerCase().includes(q))
        ) {
          acc.push(node);
        }
      }
      return acc;
    };
    return filterNodes(tree);
  }, [tree, treeSearch]);

  const handleCopyPath = async () => {
    if (!fileContent) return;
    try {
      await navigator.clipboard.writeText(fileContent.file_path);
      setCopiedPath(true);
      window.setTimeout(() => setCopiedPath(false), 1600);
    } catch {
      // Clipboard may be unavailable in restricted contexts
    }
  };

  const renderSymbolNode = (sym: TreeSymbol, filePath: string, depth: number) => (
    <div key={sym.id}>
      <button
        type="button"
        onClick={() =>
          void openFile(filePath, { start: sym.start_line, end: sym.end_line }, sym.id)
        }
        style={{ paddingLeft: `${depth * 14 + 12}px` }}
        className="flex w-full items-center justify-between gap-2 py-1 pr-2 text-left text-[11px] text-zinc-400 hover:bg-zinc-900 hover:text-zinc-100"
      >
        <span className="flex min-w-0 items-center gap-1.5 truncate font-mono">
          <span className="rounded bg-zinc-800 px-1 text-[9px] uppercase text-blue-300">
            {sym.symbol_type.slice(0, 3)}
          </span>
          <span className="truncate">{sym.name}</span>
        </span>
        <span className="shrink-0 font-mono text-[10px] text-zinc-600">L{sym.start_line}</span>
      </button>
      {sym.children.map((child) => renderSymbolNode(child, filePath, depth + 1))}
    </div>
  );

  const renderTreeNode = (node: RepositoryTreeNode, depth: number) => {
    if (node.node_type === "folder") {
      const isOpen = expandedFolders.has(node.path);
      return (
        <div key={node.path}>
          <button
            type="button"
            onClick={() => toggleFolder(node.path)}
            style={{ paddingLeft: `${depth * 14 + 8}px` }}
            className="flex w-full items-center gap-1.5 py-1.5 pr-2 text-left text-xs text-zinc-300 hover:bg-zinc-900"
          >
            {isOpen ? (
              <ChevronDown className="h-3.5 w-3.5 shrink-0 text-zinc-500" />
            ) : (
              <ChevronRight className="h-3.5 w-3.5 shrink-0 text-zinc-500" />
            )}
            {isOpen ? (
              <FolderOpen className="h-3.5 w-3.5 shrink-0 text-blue-400" />
            ) : (
              <Folder className="h-3.5 w-3.5 shrink-0 text-zinc-400" />
            )}
            <span className="truncate font-mono">{node.name}</span>
          </button>
          {isOpen && node.children.map((child) => renderTreeNode(child, depth + 1))}
        </div>
      );
    }

    const isExpanded = expandedFiles.has(node.path);
    const isActive = activeFilePath === node.path;
    return (
      <div key={node.path}>
        <div
          style={{ paddingLeft: `${depth * 14 + 8}px` }}
          className={`flex items-center justify-between gap-1 py-1.5 pr-2 text-xs ${
            isActive ? "bg-blue-500/10 text-blue-300" : "text-zinc-300 hover:bg-zinc-900"
          }`}
        >
          <button
            type="button"
            onClick={() => void openFile(node.path)}
            className="flex min-w-0 flex-1 items-center gap-1.5 text-left"
          >
            <FileCode2 className="h-3.5 w-3.5 shrink-0 text-zinc-500" />
            <span className="truncate font-mono">{node.name}</span>
          </button>
          {node.symbols.length > 0 && (
            <button
              type="button"
              onClick={() => toggleFileSymbols(node.path)}
              className="rounded px-1 font-mono text-[10px] text-zinc-500 hover:bg-zinc-800 hover:text-zinc-200"
              title="Toggle file symbols"
            >
              {isExpanded ? "−" : `+${node.symbols.length}`}
            </button>
          )}
        </div>
        {isExpanded && node.symbols.map((sym) => renderSymbolNode(sym, node.path, depth + 1))}
      </div>
    );
  };

  if (!repoId) {
    return (
      <EmptyState
        icon={FolderTree}
        title="No Repository Selected"
        description="Ingest or select a repository in Repositories to inspect its hierarchical tree, source viewer, and symbol call links."
      />
    );
  }

  return (
    <div className="grid gap-5 lg:grid-cols-12">
      <Card className="lg:col-span-4 xl:col-span-3">
        <CardHeader className="space-y-2.5 py-3">
          <div>
            <CardTitle className="text-xs uppercase tracking-wider text-zinc-400">
              Repository Tree
            </CardTitle>
            <CardDescription>Folders, files, classes, functions &amp; endpoints</CardDescription>
          </div>
          <div className="relative">
            <Search className="pointer-events-none absolute left-2.5 top-2.5 h-3.5 w-3.5 text-zinc-500" />
            <Input
              value={treeSearch}
              onChange={(e) => setTreeSearch(e.target.value)}
              placeholder="Filter files or symbols..."
              className="h-8 pl-8 font-mono text-xs"
            />
          </div>
        </CardHeader>
        <CardContent className="p-0">
          <div className="max-h-[68vh] overflow-y-auto py-1">
            {filteredTree.length === 0 ? (
              <p className="p-4 text-center text-xs text-zinc-500">
                {tree.length === 0
                  ? "No tracked files found for this repository."
                  : "No matching files or symbols."}
              </p>
            ) : (
              filteredTree.map((node) => renderTreeNode(node, 0))
            )}
          </div>
        </CardContent>
      </Card>

      <div className="space-y-4 lg:col-span-8 xl:col-span-9">
        <Card>
          <CardHeader className="py-3">
            <div className="flex flex-wrap items-center justify-between gap-2">
              <div className="min-w-0">
                <div className="flex items-center gap-2">
                  <CardTitle className="truncate font-mono text-xs">
                    {loadingFile
                      ? "Loading file..."
                      : fileContent?.file_path ?? "Select a file or symbol from the tree"}
                  </CardTitle>
                  {fileContent && (
                    <button
                      type="button"
                      onClick={() => void handleCopyPath()}
                      title="Copy file path"
                      className="rounded border border-zinc-800 bg-zinc-900/70 p-1 text-zinc-400 hover:text-zinc-100 cursor-pointer"
                    >
                      {copiedPath ? (
                        <Check className="h-3 w-3 text-emerald-400" />
                      ) : (
                        <Copy className="h-3 w-3" />
                      )}
                    </button>
                  )}
                </div>
                {fileContent && (
                  <CardDescription>
                    {fileContent.language ?? "Plain text"} · {fileContent.line_count} lines
                    {highlightRange
                      ? ` · Highlighting L${highlightRange.start}–L${highlightRange.end}`
                      : ""}
                  </CardDescription>
                )}
              </div>

              {symbolDetail && (
                <Button
                  size="sm"
                  variant="primary"
                  onClick={() => onOpenExecutionFlow(symbolDetail.symbol.id)}
                >
                  <Workflow className="h-3.5 w-3.5" />
                  Trace Execution Flow
                </Button>
              )}
            </div>
          </CardHeader>
          <CardContent>
            {fileError ? (
              <p className="font-mono text-xs text-red-400">{fileError}</p>
            ) : !fileContent ? (
              <p className="py-16 text-center text-xs text-zinc-500">
                Click any file or nested symbol in the repository tree to inspect its source code.
              </p>
            ) : (
              <div className="max-h-[55vh] overflow-auto rounded-md border border-zinc-800/90 bg-zinc-950 p-3 font-mono text-xs">
                {lines.map((line, idx) => {
                  const lineNo = idx + 1;
                  const isHighlighted =
                    highlightRange !== null &&
                    lineNo >= highlightRange.start &&
                    lineNo <= highlightRange.end;
                  return (
                    <div
                      key={lineNo}
                      ref={(el) => {
                        lineRefs.current[lineNo] = el;
                      }}
                      className={
                        isHighlighted
                          ? "flex gap-4 border-l-2 border-blue-500 bg-blue-500/15 pl-2 leading-5"
                          : "flex gap-4 border-l-2 border-transparent pl-2 leading-5 hover:bg-zinc-900/60"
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

        {symbolDetail && (
          <Card>
            <CardHeader className="py-3">
              <div className="flex flex-wrap items-center justify-between gap-2">
                <CardTitle className="font-mono text-xs text-blue-400">
                  {symbolDetail.symbol.qualified_name}
                </CardTitle>
                <Badge variant="info">{symbolDetail.symbol.symbol_type}</Badge>
              </div>
              {symbolDetail.symbol.signature && (
                <CardDescription className="font-mono">
                  {symbolDetail.symbol.signature}
                </CardDescription>
              )}
            </CardHeader>
            <CardContent className="grid gap-4 md:grid-cols-2">
              <div>
                <p className="mb-1.5 flex items-center gap-1.5 text-xs font-medium text-zinc-300">
                  <ArrowDownLeft className="h-3.5 w-3.5 text-emerald-400" />
                  Incoming Relationships ({symbolDetail.incoming_relationships.length})
                </p>
                <div className="space-y-1.5">
                  {symbolDetail.incoming_relationships.length === 0 ? (
                    <p className="text-xs text-zinc-500">No incoming edges detected.</p>
                  ) : (
                    symbolDetail.incoming_relationships.map((rel) => (
                      <div
                        key={rel.id}
                        className="flex items-center justify-between rounded border border-zinc-800 bg-zinc-950 px-2.5 py-1.5 font-mono text-[11px]"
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
                <p className="mb-1.5 flex items-center gap-1.5 text-xs font-medium text-zinc-300">
                  <ArrowUpRight className="h-3.5 w-3.5 text-blue-400" />
                  Outgoing Relationships ({symbolDetail.outgoing_relationships.length})
                </p>
                <div className="space-y-1.5">
                  {symbolDetail.outgoing_relationships.length === 0 ? (
                    <p className="text-xs text-zinc-500">No outgoing edges detected.</p>
                  ) : (
                    symbolDetail.outgoing_relationships.map((rel) => (
                      <div
                        key={rel.id}
                        className="flex items-center justify-between rounded border border-zinc-800 bg-zinc-950 px-2.5 py-1.5 font-mono text-[11px]"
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
            </CardContent>
          </Card>
        )}
      </div>
    </div>
  );
}
