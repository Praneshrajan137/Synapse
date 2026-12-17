import {
  COLOR_ROLES,
  type ColorRole,
  type Rgb,
  TokenUnavailableError,
  hexColor,
  roleVariable,
} from "@lib/css-tokens";
import { afterEach, describe, expect, it, vi } from "vitest";
import { BASEMAP_ROLE, buildBasemapStyle } from "../basemap";

// The basemap style is coloured from the generated roles at the moment it is built
// (ADR-066 3.2), because MapLibre's paint JSON cannot read CSS variables. jsdom loads
// no stylesheet, so each test sets the roles on <html>, each to its own channels.
// maplibre-gl itself is not needed to build a style object.
vi.mock("maplibre-gl", () => ({
  setWorkerUrl: (): void => undefined,
  addProtocol: (): void => undefined,
}));

const root = document.documentElement;
const TILES = "/tiles/india.pmtiles";

function channelsFor(role: ColorRole): Rgb {
  const i = COLOR_ROLES.indexOf(role);
  return [i, 100 + i, 200 + i];
}

function setRoles(roles: ReadonlyArray<ColorRole>): void {
  for (const role of roles) {
    root.style.setProperty(roleVariable(role), channelsFor(role).join(" "));
  }
}

/** The `*-color` paint values of each layer, by layer id. */
function paintColours(style: ReturnType<typeof buildBasemapStyle>): Map<string, string[]> {
  const colours = new Map<string, string[]>();
  for (const layer of style.layers) {
    const paint: object = "paint" in layer && layer.paint ? layer.paint : {};
    const values = Object.entries(paint)
      .filter(([property]) => property.endsWith("-color"))
      .map(([, value]) => String(value));
    colours.set(layer.id, values);
  }
  return colours;
}

afterEach(() => {
  root.style.cssText = "";
});

describe("buildBasemapStyle", () => {
  it("paints each layer in its role's colour under the current theme", () => {
    setRoles(COLOR_ROLES);
    const colours = paintColours(buildBasemapStyle(TILES));
    for (const [layer, role] of Object.entries(BASEMAP_ROLE)) {
      expect(colours.get(layer), layer).toEqual([hexColor(channelsFor(role))]);
    }
  });

  it("paints no colour that is not a role's: every layer is listed in BASEMAP_ROLE", () => {
    setRoles(COLOR_ROLES);
    const colours = paintColours(buildBasemapStyle(TILES));
    expect([...colours.keys()].sort()).toEqual(Object.keys(BASEMAP_ROLE).sort());
  });

  it("keeps the map a neutral ground: every layer takes a surface or border role", () => {
    for (const role of Object.values(BASEMAP_ROLE)) {
      expect(role.startsWith("surface-") || role.startsWith("border-"), role).toBe(true);
    }
  });

  it("reads the roles when built, so a style built after a theme change follows it", () => {
    setRoles(COLOR_ROLES);
    const before = paintColours(buildBasemapStyle(TILES)).get("background");
    root.style.setProperty(roleVariable("surface-canvas"), "1 2 3");
    const after = paintColours(buildBasemapStyle(TILES)).get("background");
    expect(after).toEqual([hexColor([1, 2, 3])]);
    expect(after).not.toEqual(before);
  });

  it("throws TokenUnavailableError for a missing role rather than painting an invented colour", () => {
    setRoles(COLOR_ROLES.filter((role) => role !== BASEMAP_ROLE.water));
    expect(() => buildBasemapStyle(TILES)).toThrow(TokenUnavailableError);
    expect(() => buildBasemapStyle(TILES)).toThrow(roleVariable(BASEMAP_ROLE.water));
  });

  it("draws only the self-hosted PMTiles source (FE-INV-024)", () => {
    setRoles(COLOR_ROLES);
    const { sources } = buildBasemapStyle(TILES);
    expect(Object.keys(sources)).toEqual(["synapse_tiles"]);
    const source = sources.synapse_tiles;
    expect(source && "url" in source ? source.url : undefined).toBe(`pmtiles://${TILES}`);
  });
});
