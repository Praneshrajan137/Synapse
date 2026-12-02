import {
  COLOR_ROLES,
  type ColorRole,
  type Rgb,
  TokenUnavailableError,
  hexColor,
  hexColorWithAlpha,
  roleVariable,
} from "@lib/css-tokens";
import {
  EDGE_OPACITY,
  EDGE_ROLE,
  NODE_TYPE_ROLE,
  SUPPLY_NODE_TYPES,
  UNKNOWN_NODE_ROLE,
  buildSupplyGraph,
} from "@lib/supply-graph";
import type { TopologyEdge, TopologyNode } from "@surfaces/twin-lab/useTopology";
import { afterEach, beforeEach, describe, expect, it } from "vitest";

// Node and link colours come from the generated roles, read when the graph is built
// (ADR-065 3.2, 3.7). jsdom loads no stylesheet, so the roles are set on <html>, each
// to its own channels, so a colour read from the wrong role shows.

const root = document.documentElement;

function channelsFor(role: ColorRole): Rgb {
  const i = COLOR_ROLES.indexOf(role);
  return [i, 100 + i, 200 + i];
}

function setRoles(roles: ReadonlyArray<ColorRole>): void {
  for (const role of roles) {
    root.style.setProperty(roleVariable(role), channelsFor(role).join(" "));
  }
}

const nodes: TopologyNode[] = [
  { id: "wh-1", type: "Warehouse" },
  { id: "store-1", type: "DarkStore" },
  { id: "store-2", type: "DarkStore" },
  { id: "sup-1", type: "Supplier" },
];

const edges: TopologyEdge[] = [
  { src: "sup-1", dst: "wh-1", type: "SUPPLIES", weight: 0.8 },
  { src: "wh-1", dst: "store-1", type: "SERVES", weight: 0.5 },
  { src: "wh-1", dst: "store-2", type: "SERVES", weight: 0.6 },
  { src: "store-1", dst: "store-1", type: "SELF", weight: 1 }, // self-loop — skipped
  { src: "wh-1", dst: "ghost", type: "SERVES", weight: 1 }, // missing endpoint — skipped
];

beforeEach(() => setRoles(COLOR_ROLES));

afterEach(() => {
  root.style.cssText = "";
});

describe("buildSupplyGraph", () => {
  it("builds a graph with one node per topology node and only valid edges", () => {
    const { graph } = buildSupplyGraph(nodes, edges);
    expect(graph.order).toBe(4); // 4 nodes
    expect(graph.size).toBe(3); // 3 valid edges (self-loop + dangling skipped)
  });

  it("colours each node by its type's role and records the type attribute", () => {
    const { graph } = buildSupplyGraph(nodes, edges);
    expect(graph.getNodeAttribute("wh-1", "color")).toBe(
      hexColor(channelsFor(NODE_TYPE_ROLE.Warehouse)),
    );
    expect(graph.getNodeAttribute("store-1", "color")).toBe(
      hexColor(channelsFor(NODE_TYPE_ROLE.DarkStore)),
    );
    expect(graph.getNodeAttribute("sup-1", "nodeType")).toBe("Supplier");
  });

  it("gives a node of a type the topology does not name the role that marks unknown", () => {
    const { graph } = buildSupplyGraph([{ id: "x-1", type: "Drone" }], []);
    expect(graph.getNodeAttribute("x-1", "color")).toBe(hexColor(channelsFor(UNKNOWN_NODE_ROLE)));
  });

  it("draws links in the edge role at the edge opacity", () => {
    const { graph } = buildSupplyGraph(nodes, edges);
    const link = graph.edges("sup-1", "wh-1")[0];
    expect(link).toBeDefined();
    if (link === undefined) return;
    expect(graph.getEdgeAttribute(link, "color")).toBe(
      hexColorWithAlpha(channelsFor(EDGE_ROLE), EDGE_OPACITY),
    );
  });

  it("puts the node types on the neutral tier ramp, in supply-chain order", () => {
    expect(SUPPLY_NODE_TYPES.map((type) => NODE_TYPE_ROLE[type])).toEqual([
      "tier-1",
      "tier-2",
      "tier-3",
      "tier-4",
    ]);
  });

  it("throws TokenUnavailableError for a missing role rather than painting an invented colour", () => {
    root.style.cssText = "";
    setRoles(COLOR_ROLES.filter((role) => role !== NODE_TYPE_ROLE.Rider));
    expect(() => buildSupplyGraph(nodes, edges)).toThrow(TokenUnavailableError);
  });

  it("assigns deterministic positions (reproducible renders)", () => {
    const a = buildSupplyGraph(nodes, edges).graph;
    const b = buildSupplyGraph(nodes, edges).graph;
    expect(a.getNodeAttribute("wh-1", "x")).toBe(b.getNodeAttribute("wh-1", "x"));
    expect(a.getNodeAttribute("wh-1", "y")).toBe(b.getNodeAttribute("wh-1", "y"));
  });

  it("detects communities on a connected supply network", () => {
    const { communityCount } = buildSupplyGraph(nodes, edges);
    expect(communityCount).toBeGreaterThanOrEqual(1);
  });

  it("sizes nodes by degree (hubs read larger)", () => {
    const { graph } = buildSupplyGraph(nodes, edges);
    // wh-1 has degree 3 (1 in, 2 out); store-2 has degree 1.
    const hub = graph.getNodeAttribute("wh-1", "size") as number;
    const leaf = graph.getNodeAttribute("store-2", "size") as number;
    expect(hub).toBeGreaterThan(leaf);
  });

  it("handles an empty topology without throwing", () => {
    const { graph, communityCount } = buildSupplyGraph([], []);
    expect(graph.order).toBe(0);
    expect(communityCount).toBe(0);
  });

  it("dedupes repeated node ids", () => {
    const dupNodes: TopologyNode[] = [
      { id: "x", type: "Warehouse" },
      { id: "x", type: "Warehouse" },
    ];
    expect(buildSupplyGraph(dupNodes, []).graph.order).toBe(1);
  });
});
