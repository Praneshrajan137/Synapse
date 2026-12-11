import { type ColorRole, hexColor, hexColorWithAlpha, readRoleRgb } from "@lib/css-tokens";
import type { TopologyEdge, TopologyNode } from "@surfaces/twin-lab/useTopology";
import Graph from "graphology";
import louvain from "graphology-communities-louvain";
import forceAtlas2 from "graphology-layout-forceatlas2";

/**
 * Supply-graph builder for the WebGL renderer (SENSORIUM Phase 6b).
 *
 * Pure transform: topology nodes/edges → a graphology Graph with deterministic
 * seed positions, a ForceAtlas2 layout, and Louvain community detection (the
 * supply network's natural zones — a genuine analytic upgrade over the old 3D
 * view). Sigma renders this graph on the GPU (WebGL); keeping the transform
 * separate makes it unit-testable without a WebGL context.
 *
 * Deterministic by construction (seed positions hashed from node id) so renders
 * are reproducible (FE-INV-009).
 *
 * Colours come from the generated colour roles, read when the graph is built.
 * Sigma's WebGL programs parse colour strings, not CSS variables, so each role is
 * written as hex. Build the graph again after `onThemeChange` fires. A role that
 * cannot be read throws `TokenUnavailableError` rather than painting an invented
 * colour (I-7).
 */

/** The node types the topology names, in supply-chain order. */
export const SUPPLY_NODE_TYPES = ["Supplier", "Warehouse", "DarkStore", "Rider"] as const;
export type SupplyNodeType = (typeof SUPPLY_NODE_TYPES)[number];

/**
 * Node types take the neutral tier ramp in supply-chain order, so the type reads as
 * a lightness step and no node claims a meaning colour (ADR-066 3.7: marks are
 * neutral).
 */
export const NODE_TYPE_ROLE: Readonly<Record<SupplyNodeType, ColorRole>> = {
  Supplier: "tier-1",
  Warehouse: "tier-2",
  DarkStore: "tier-3",
  Rider: "tier-4",
};

/** A node whose type the topology does not name: the tertiary role, which marks unknown. */
export const UNKNOWN_NODE_ROLE: ColorRole = "text-tertiary";

/** Links: the strong border role, at the opacity the graph has always drawn them. */
export const EDGE_ROLE: ColorRole = "border-strong";
export const EDGE_OPACITY = 0.35;

function isSupplyNodeType(type: string): type is SupplyNodeType {
  return SUPPLY_NODE_TYPES.some((known) => known === type);
}

/** Deterministic [x,y] seed on the unit circle from a node id + index. */
function seedPosition(id: string, index: number, total: number): { x: number; y: number } {
  let h = 0;
  for (let i = 0; i < id.length; i++) h = (h * 31 + id.charCodeAt(i)) | 0;
  const jitter = ((h >>> 0) % 1000) / 1000; // 0..1, stable per id
  const angle = (index / Math.max(1, total)) * Math.PI * 2;
  const radius = 0.5 + jitter * 0.5;
  return { x: Math.cos(angle) * radius, y: Math.sin(angle) * radius };
}

export interface SupplyGraphResult {
  readonly graph: Graph;
  readonly communityCount: number;
}

export function buildSupplyGraph(
  nodes: ReadonlyArray<TopologyNode>,
  edges: ReadonlyArray<TopologyEdge>,
): SupplyGraphResult {
  const nodeColor: Record<SupplyNodeType, string> = {
    Supplier: hexColor(readRoleRgb(NODE_TYPE_ROLE.Supplier)),
    Warehouse: hexColor(readRoleRgb(NODE_TYPE_ROLE.Warehouse)),
    DarkStore: hexColor(readRoleRgb(NODE_TYPE_ROLE.DarkStore)),
    Rider: hexColor(readRoleRgb(NODE_TYPE_ROLE.Rider)),
  };
  const unknownNodeColor = hexColor(readRoleRgb(UNKNOWN_NODE_ROLE));
  const edgeColor = hexColorWithAlpha(readRoleRgb(EDGE_ROLE), EDGE_OPACITY);

  const graph = new Graph({ type: "directed", multi: true, allowSelfLoops: false });

  nodes.forEach((n, i) => {
    if (graph.hasNode(n.id)) return;
    const pos = seedPosition(n.id, i, nodes.length);
    graph.addNode(n.id, {
      label: n.id,
      nodeType: n.type,
      color: isSupplyNodeType(n.type) ? nodeColor[n.type] : unknownNodeColor,
      size: 4,
      x: pos.x,
      y: pos.y,
    });
  });

  for (const e of edges) {
    if (e.src === e.dst) continue;
    if (!graph.hasNode(e.src) || !graph.hasNode(e.dst)) continue;
    graph.addDirectedEdge(e.src, e.dst, {
      weight: e.weight ?? 1,
      edgeType: e.type,
      color: edgeColor,
      size: 0.6,
    });
  }

  // ForceAtlas2 layout — synchronous, bounded iterations.
  if (graph.order > 1) {
    try {
      forceAtlas2.assign(graph, {
        iterations: 100,
        settings: forceAtlas2.inferSettings(graph),
      });
    } catch {
      // Layout is best-effort; seed positions remain if it fails.
    }
  }

  // Louvain community detection — the supply network's natural zones.
  let communityCount = 0;
  if (graph.order > 1) {
    try {
      louvain.assign(graph, { nodeCommunityAttribute: "community" });
      const seen = new Set<number>();
      graph.forEachNode((_, attrs) => {
        const c = (attrs as { community?: number }).community;
        if (typeof c === "number") seen.add(c);
      });
      communityCount = seen.size;
    } catch {
      communityCount = 0;
    }
  }

  // Size nodes by degree so hubs (warehouses, key suppliers) read larger.
  graph.forEachNode((node) => {
    const degree = graph.degree(node);
    graph.setNodeAttribute(node, "size", 3 + Math.min(9, degree));
  });

  return { graph, communityCount };
}
