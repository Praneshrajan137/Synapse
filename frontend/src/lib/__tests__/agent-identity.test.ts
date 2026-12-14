import { describe, expect, it } from "vitest";
import { AGENT_COLOR_VAR, AGENT_NAMES, agentColorVar } from "../agent-identity";
import { COLOR_ROLES } from "../css-tokens";

// INV-CLR-012: an agent's colour is its generated role, `--color-agent-<kebab name>`,
// so the frozen hue reaches a component only through the token file.

const ROLE_COLOUR = /^rgb\(var\((--color-[a-z0-9-]+)\)\)$/;

function kebab(name: string): string {
  return name.replaceAll("_", "-");
}

describe("agent identity colours", () => {
  it("are the frozen eight agents, in registry order", () => {
    expect(Object.keys(AGENT_COLOR_VAR)).toEqual([...AGENT_NAMES]);
  });

  it("reference each agent's generated role and nothing else", () => {
    for (const agent of AGENT_NAMES) {
      const variable = ROLE_COLOUR.exec(AGENT_COLOR_VAR[agent])?.[1];
      expect(variable, agent).toBe(`--color-agent-${kebab(agent)}`);
      expect(agentColorVar(agent)).toBe(AGENT_COLOR_VAR[agent]);
    }
  });

  it("name roles the generated token file declares", () => {
    for (const agent of AGENT_NAMES) {
      expect(COLOR_ROLES).toContain(`agent-${kebab(agent)}`);
    }
  });
});
