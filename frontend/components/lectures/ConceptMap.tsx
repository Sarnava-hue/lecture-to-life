"use client";

import { useMemo } from "react";
import Link from "next/link";
import { Network } from "lucide-react";
import ReactFlow, {
  Background,
  Controls,
  MiniMap,
  type Edge,
  type Node,
} from "reactflow";
import "reactflow/dist/style.css";
import type { ConceptEdgeData, ConceptNodeData } from "@/types/study";

export interface ConceptMapProps {
  nodesData: ConceptNodeData[];
  edgesData: ConceptEdgeData[];
  heightClassName?: string;
}

export default function ConceptMap({
  nodesData,
  edgesData,
  heightClassName = "h-[420px]",
}: ConceptMapProps) {
  const nodes: Node[] = useMemo(
    () =>
      nodesData.map((node) => {
        const isRoot = node.kind === "root";
        const isBranch = node.kind === "branch";

        return {
          id: node.id,
          position: { x: node.x, y: node.y },
          data: { label: node.label },
          style: {
            borderRadius: 12,
            padding: "10px 14px",
            fontSize: 13,
            fontWeight: isRoot ? 700 : 600,
            border: isRoot
              ? "2px solid var(--primary)"
              : isBranch
                ? "1.5px solid var(--ring)"
                : "1px solid var(--border)",
            background: isRoot
              ? "var(--primary)"
              : isBranch
                ? "var(--secondary)"
                : "var(--card)",
            color: isRoot
              ? "var(--primary-foreground)"
              : isBranch
                ? "var(--secondary-foreground)"
                : "var(--card-foreground)",
            boxShadow: "0 4px 12px color-mix(in oklch, var(--foreground) 8%, transparent)",
          },
        };
      }),
    [nodesData]
  );

  const edges: Edge[] = useMemo(
    () =>
      edgesData.map((edge) => ({
        id: edge.id,
        source: edge.source,
        target: edge.target,
        label: edge.label,
        animated: Boolean(edge.label),
        style: { stroke: "var(--ring)", strokeWidth: 1.75 },
        labelStyle: {
          fontSize: 11,
          fill: "var(--muted-foreground)",
          fontWeight: 600,
        },
        labelBgStyle: {
          fill: "var(--card)",
          fillOpacity: 0.9,
        },
      })),
    [edgesData]
  );

  if (nodesData.length === 0) {
    return (
      <div
        className={`flex ${heightClassName} w-full flex-col items-center justify-center gap-3 rounded-xl border border-dashed border-border bg-muted/20 p-6 text-center`}
      >
        <div className="flex h-12 w-12 items-center justify-center rounded-xl bg-primary/10 text-primary">
          <Network size={22} />
        </div>
        <div className="max-w-sm space-y-1">
          <p className="text-sm font-semibold text-foreground">
            No concept map generated for this lecture
          </p>
          <p className="text-xs text-muted-foreground">
            Upload a lecture with Concept Map selected, or reprocess an existing lecture to visualize concept relationships.
          </p>
        </div>
        <Link
          href="/lectures"
          className="text-xs font-medium text-primary hover:underline"
        >
          Browse lectures →
        </Link>
      </div>
    );
  }

  return (
    <div
      className={`${heightClassName} w-full overflow-hidden rounded-xl border border-border bg-muted/20`}
    >
      <ReactFlow nodes={nodes} edges={edges} fitView>
        <Background gap={18} size={1} />
        <Controls />
        <MiniMap
          zoomable
          pannable
          nodeColor="var(--primary)"
          maskColor="color-mix(in oklch, var(--background) 75%, transparent)"
        />
      </ReactFlow>
    </div>
  );
}
