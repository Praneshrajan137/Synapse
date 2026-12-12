import fc from "fast-check";
import { afterEach, describe, expect, it } from "vitest";
import { AGENT_NAMES } from "../agent-identity";
import {
  COLOR_ROLES,
  TokenUnavailableError,
  hexColor,
  hexColorWithAlpha,
  onThemeChange,
  readRoleRgb,
  roleVariable,
} from "../css-tokens";

// The bridge from the generated roles to WebGL and MapLibre (ADR-066 3.2). jsdom
// loads no stylesheet, so each test sets the role variables on <html> itself, the
// same place the generated theme blocks set them in a browser.

const root = document.documentElement;

afterEach(() => {
  root.style.cssText = "";
  root.removeAttribute("data-theme");
  root.removeAttribute("data-probe");
});

/** Waits until queued MutationObserver callbacks have run. */
function flushMutations(): Promise<void> {
  return new Promise((resolve) => setTimeout(resolve, 0));
}

function caught(run: () => unknown): unknown {
  try {
    run();
  } catch (error) {
    return error;
  }
  throw new Error("expected the call to throw");
}

describe("readRoleRgb", () => {
  it("reads a role's channels from <html> at the moment it is called", () => {
    root.style.setProperty(roleVariable("surface-canvas"), "12 34 56");
    expect(readRoleRgb("surface-canvas")).toEqual([12, 34, 56]);

    // A theme change rewrites the variable; the next read sees the new value.
    root.style.setProperty(roleVariable("surface-canvas"), "200 201 202");
    expect(readRoleRgb("surface-canvas")).toEqual([200, 201, 202]);
  });

  it("accepts fractional channels and surrounding whitespace", () => {
    root.style.setProperty(roleVariable("attention-base"), " 12.5 0 255 ");
    expect(readRoleRgb("attention-base")).toEqual([12.5, 0, 255]);
  });

  it("refuses a role that is not set, naming its variable, and invents no colour (I-7)", () => {
    const error = caught(() => readRoleRgb("fault-base"));
    expect(error).toBeInstanceOf(TokenUnavailableError);
    expect(error).toBeInstanceOf(Error);
    if (!(error instanceof TokenUnavailableError)) return;
    expect(error.name).toBe("TokenUnavailableError");
    expect(error.failure).toBe("missing");
    expect(error.variable).toBe("--color-fault-base");
    expect(error.message).toContain("--color-fault-base");
  });

  it("refuses a value that is not three channels in [0, 255]", () => {
    for (const value of ["12, 34, 56", "12 34", "12 34 56 78", "12 34 fifty", "256 0 0"]) {
      root.style.setProperty(roleVariable("text-primary"), value);
      const error = caught(() => readRoleRgb("text-primary"));
      expect(error, value).toBeInstanceOf(TokenUnavailableError);
      if (!(error instanceof TokenUnavailableError)) continue;
      expect(error.failure, value).toBe("unparseable");
      expect(error.value, value).toBe(value);
    }
  });
});

describe("COLOR_ROLES", () => {
  it("lists each role once", () => {
    expect(new Set(COLOR_ROLES).size).toBe(COLOR_ROLES.length);
  });

  it("names one identity role per frozen agent, plus the agent-rest base", () => {
    const agentRoles = COLOR_ROLES.filter((role) => role.startsWith("agent-"));
    expect(agentRoles).toEqual([
      ...AGENT_NAMES.map((name) => `agent-${name.replaceAll("_", "-")}`),
      "agent-rest",
    ]);
  });
});

describe("hexColor and hexColorWithAlpha: colour strings for renderers that cannot read CSS", () => {
  const channel = fc.integer({ min: 0, max: 255 });

  it("write channels as six hex digits that read back as the same channels", () => {
    fc.assert(
      fc.property(channel, channel, channel, (r, g, b) => {
        const hex = hexColor([r, g, b]);
        expect(hex).toMatch(/^#[0-9a-f]{6}$/);
        const back = [1, 3, 5].map((at) => Number.parseInt(hex.slice(at, at + 2), 16));
        expect(back).toEqual([r, g, b]);
      }),
    );
  });

  it("append the opacity as a seventh and eighth digit", () => {
    expect(hexColorWithAlpha([0, 0, 0], 0).slice(7)).toBe("00");
    expect(hexColorWithAlpha([0, 0, 0], 1).slice(7)).toBe("ff");
    fc.assert(
      fc.property(fc.double({ min: 0, max: 1, noNaN: true }), (alpha) => {
        const hex = hexColorWithAlpha([10, 20, 30], alpha);
        expect(hex).toMatch(/^#[0-9a-f]{8}$/);
        expect(Number.parseInt(hex.slice(7), 16)).toBe(Math.round(alpha * 255));
      }),
    );
  });

  it("refuse a channel or an opacity out of range rather than wrapping it", () => {
    expect(() => hexColor([0, 0, 256])).toThrow(RangeError);
    expect(() => hexColor([Number.NaN, 0, 0])).toThrow(RangeError);
    expect(() => hexColorWithAlpha([0, 0, 0], 1.5)).toThrow(RangeError);
  });
});

describe("onThemeChange", () => {
  it("calls back once for each change of <html data-theme>, with the new value", async () => {
    root.setAttribute("data-theme", "light");
    const seen: Array<string | null> = [];
    const stop = onThemeChange((theme) => seen.push(theme));

    root.setAttribute("data-theme", "dark-hc");
    await flushMutations();
    root.setAttribute("data-theme", "dark-hc");
    await flushMutations();
    root.setAttribute("data-theme", "light-hc");
    await flushMutations();

    // Setting the value it already had is not a change.
    expect(seen).toEqual(["dark-hc", "light-hc"]);
    stop();
  });

  it("stops calling back once stopped", async () => {
    root.setAttribute("data-theme", "light");
    const seen: Array<string | null> = [];
    const stop = onThemeChange((theme) => seen.push(theme));
    stop();

    root.setAttribute("data-theme", "dark");
    await flushMutations();
    expect(seen).toEqual([]);
  });

  it("ignores changes to other attributes", async () => {
    const seen: Array<string | null> = [];
    const stop = onThemeChange((theme) => seen.push(theme));
    root.setAttribute("data-probe", "changed");
    await flushMutations();
    expect(seen).toEqual([]);
    stop();
  });
});
