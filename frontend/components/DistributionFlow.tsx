"use client";

import { ReactFlow, Background, Controls, Position, type Node, type Edge } from "@xyflow/react";
import "@xyflow/react/dist/style.css";

const CHAIN = "#1a1a1a";
const BUILT = "#2f5d4c";
const FUTURE = "#b5491e";
const GAP = "#8a6d1e";

const chainNode = (id: string, label: string, x: number) => ({
  id,
  position: { x, y: 140 },
  data: { label },
  style: {
    background: "#fff",
    border: `2px solid ${CHAIN}`,
    borderRadius: 10,
    fontWeight: 600,
    fontSize: 13,
    width: 128,
    padding: 8,
    fontFamily: "inherit",
  },
  sourcePosition: Position.Right,
  targetPosition: Position.Left,
});

const aiNode = (id: string, label: string, x: number, y: number, color: string) => ({
  id,
  position: { x, y },
  data: { label },
  style: {
    background: color === BUILT ? "#e8f0ec" : "#f7ece1",
    border: `2px solid ${color}`,
    borderRadius: 10,
    fontSize: 11.5,
    width: 150,
    padding: 8,
    color: "#1a1a1a",
    fontFamily: "inherit",
  },
  targetPosition: Position.Bottom,
});

const nodes: Node[] = [
  // The physical distribution chain (left → right)
  chainNode("factory", "Factory", 0),
  chainNode("distributor", "Distributor", 220),
  chainNode("so", "Sales Officer", 440),
  chainNode("outlet", "Retailer / Outlet", 660),
  chainNode("consumer", "Consumer", 880),

  // The visibility gap
  {
    id: "gap",
    position: { x: 470, y: 0 },
    data: { label: "⚠ Secondary-sales black box — the root-cause blind spot" },
    style: {
      background: "#fbf3df",
      border: `2px dashed ${GAP}`,
      borderRadius: 10,
      fontSize: 11.5,
      width: 260,
      padding: 8,
      color: "#1a1a1a",
      fontFamily: "inherit",
    },
    sourcePosition: Position.Bottom,
  },

  // AI features — BUILT (green), below the SO
  aiNode("coverage", "✓ Territory Coverage Agent", 300, 260, BUILT),
  aiNode("fit", "✓ Product-fit + swap/train", 470, 260, BUILT),
  aiNode("roster", "✓ Roster agent", 640, 260, BUILT),

  // AI features — FUTURE (amber)
  aiNode("fraud", "Fraud & leakage engine", 230, 360, FUTURE),
  aiNode("secondary", "Secondary-sales reconstruction", 420, 360, FUTURE),
  aiNode("demand", "Demand forecasting", 610, 360, FUTURE),
  aiNode("logistics", "Logistics consolidation", 800, 360, FUTURE),
];

const chainEdge = (s: string, t: string) => ({
  id: `${s}-${t}`,
  source: s,
  target: t,
  animated: true,
  style: { stroke: CHAIN, strokeWidth: 2 },
});

const aiEdge = (s: string, t: string, color: string) => ({
  id: `${s}-${t}`,
  source: s,
  target: t,
  style: { stroke: color, strokeWidth: 1.5, strokeDasharray: color === FUTURE ? "5 4" : undefined },
});

const edges: Edge[] = [
  chainEdge("factory", "distributor"),
  chainEdge("distributor", "so"),
  chainEdge("so", "outlet"),
  chainEdge("outlet", "consumer"),
  { ...aiEdge("gap", "outlet", GAP), source: "gap", target: "outlet", style: { stroke: GAP, strokeWidth: 1.5, strokeDasharray: "4 4" } },
  aiEdge("coverage", "so", BUILT),
  aiEdge("fit", "so", BUILT),
  aiEdge("roster", "outlet", BUILT),
  aiEdge("fraud", "distributor", FUTURE),
  aiEdge("secondary", "outlet", FUTURE),
  aiEdge("demand", "distributor", FUTURE),
  aiEdge("logistics", "outlet", FUTURE),
];

export default function DistributionFlow() {
  return (
    <div style={{ height: 480, width: "100%" }}>
      <ReactFlow
        nodes={nodes}
        edges={edges}
        fitView
        proOptions={{ hideAttribution: true }}
        nodesDraggable={false}
        nodesConnectable={false}
        elementsSelectable={false}
        zoomOnScroll={false}
        panOnDrag
      >
        <Background color="#e5e2dc" gap={20} />
        <Controls showInteractive={false} />
      </ReactFlow>
    </div>
  );
}
