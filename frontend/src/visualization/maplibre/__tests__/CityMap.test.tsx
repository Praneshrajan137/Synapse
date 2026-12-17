import { COLOR_ROLES, hexColor, roleVariable } from "@lib/css-tokens";
import { render, waitFor } from "@testing-library/react";
import workerUrl from "maplibre-gl/dist/maplibre-gl-worker.mjs?worker&url";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";
import { BASEMAP_ROLE } from "../basemap";

// What maplibre-gl was asked to do, in order. jsdom has no WebGL2, so the
// library is a recorder: the claim is the order and count of the process-wide
// set-up calls relative to map construction, not anything a map renders.
interface MapLibreLog {
  readonly calls: string[];
  readonly workerUrls: string[];
  readonly protocols: string[];
  /** The style each map was built with, then each style handed to `setStyle`. */
  readonly built: unknown[];
  readonly restyled: unknown[];
}

const maplibre = vi.hoisted(
  (): MapLibreLog => ({ calls: [], workerUrls: [], protocols: [], built: [], restyled: [] }),
);

vi.mock("maplibre-gl", () => {
  class MockMap {
    constructor(options: { readonly style: unknown }) {
      maplibre.calls.push("Map");
      maplibre.built.push(options.style);
    }
    addControl(): this {
      return this;
    }
    setStyle(style: unknown): this {
      maplibre.restyled.push(style);
      return this;
    }
    flyTo(): this {
      return this;
    }
    remove(): void {}
  }
  class MockNavigationControl {
    readonly options: unknown;
    constructor(options: unknown) {
      this.options = options;
    }
  }
  return {
    Map: MockMap,
    NavigationControl: MockNavigationControl,
    setWorkerUrl: (url: string): void => {
      maplibre.calls.push("setWorkerUrl");
      maplibre.workerUrls.push(url);
    },
    addProtocol: (name: string, handler: unknown): void => {
      maplibre.calls.push("addProtocol");
      maplibre.protocols.push(`${name}:${typeof handler}`);
    },
  };
});
// The deck.gl overlay needs a WebGL2 context jsdom cannot give it.
vi.mock("@deck.gl/react", () => ({ DeckGL: (): null => null }));

const root = document.documentElement;

/** The basemap background colour a style paints. */
function backgroundOf(style: unknown): unknown {
  if (typeof style !== "object" || style === null || !("layers" in style)) return undefined;
  const { layers } = style;
  if (!Array.isArray(layers)) return undefined;
  const background: unknown = layers.find(
    (layer: unknown) =>
      typeof layer === "object" && layer !== null && "id" in layer && layer.id === "background",
  );
  if (typeof background !== "object" || background === null || !("paint" in background)) {
    return undefined;
  }
  const { paint } = background;
  return typeof paint === "object" && paint !== null && "background-color" in paint
    ? paint["background-color"]
    : undefined;
}

// maplibre-gl v6 cannot find its own worker inside a bundle: without the URL
// Vite emitted, the map mounts and no vector tile is ever decoded.
describe("CityMap", () => {
  beforeEach(() => {
    maplibre.calls.length = 0;
    maplibre.workerUrls.length = 0;
    maplibre.protocols.length = 0;
    maplibre.built.length = 0;
    maplibre.restyled.length = 0;
    // jsdom loads no stylesheet; the basemap style is built from these roles.
    for (const role of COLOR_ROLES) root.style.setProperty(roleVariable(role), "10 20 30");
    root.setAttribute("data-theme", "light");
  });

  afterEach(() => {
    root.style.cssText = "";
    root.removeAttribute("data-theme");
  });

  it("sets the bundled worker URL and pmtiles protocol once, before the first map", async () => {
    // A fresh module graph: the set-up runs once per page, and this claim is
    // about the first map that page builds.
    vi.resetModules();
    const { CityMap } = await import("../CityMap");

    const first = render(<CityMap />);
    first.unmount();
    render(<CityMap />);

    // Two maps were built; the set-up ran once, ahead of both.
    expect(maplibre.calls).toEqual(["setWorkerUrl", "addProtocol", "Map", "Map"]);
    // The URL is the one Vite's worker pipeline produced for maplibre's worker entry.
    expect(maplibre.workerUrls).toEqual([workerUrl]);
    expect(workerUrl).toMatch(/maplibre-gl-worker/);
    expect(maplibre.protocols).toEqual(["pmtiles:function"]);
  });

  it("repaints the basemap in the new theme's colours when the theme changes", async () => {
    const { CityMap } = await import("../CityMap");
    render(<CityMap />);
    expect(maplibre.built.map(backgroundOf)).toEqual([hexColor([10, 20, 30])]);
    expect(maplibre.restyled).toHaveLength(0);

    root.style.setProperty(roleVariable(BASEMAP_ROLE.background), "1 2 3");
    root.setAttribute("data-theme", "dark");

    // The map is restyled in place, never rebuilt, in the colour the new theme declares.
    await waitFor(() => expect(maplibre.restyled).toHaveLength(1));
    expect(maplibre.restyled.map(backgroundOf)).toEqual([hexColor([1, 2, 3])]);
    expect(maplibre.built).toHaveLength(1);
  });
});
