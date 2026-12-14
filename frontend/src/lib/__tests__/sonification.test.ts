import {
  PulseSonifier,
  confidenceToFrequency,
  rateToIntervalMs,
  sonificationSupported,
} from "@lib/sonification";
import { describe, expect, it } from "vitest";

describe("confidenceToFrequency", () => {
  it("maps [0,1] to a calm low–mid pitch range", () => {
    expect(confidenceToFrequency(0)).toBe(200);
    expect(confidenceToFrequency(1)).toBe(600);
    expect(confidenceToFrequency(0.5)).toBe(400);
  });

  it("clamps out-of-range / non-finite input", () => {
    expect(confidenceToFrequency(-1)).toBe(200);
    expect(confidenceToFrequency(2)).toBe(600);
    expect(confidenceToFrequency(Number.NaN)).toBe(200);
  });
});

describe("rateToIntervalMs: a calm, bounded cadence", () => {
  it("rests slowly at zero, and at a rate it cannot read", () => {
    expect(rateToIntervalMs(0)).toBe(2600);
    expect(rateToIntervalMs(-5)).toBe(2600);
    expect(rateToIntervalMs(Number.NaN)).toBe(2600);
  });

  it("speeds up with load but never strobes: 900 ms at 120 a minute and beyond", () => {
    expect(rateToIntervalMs(120)).toBe(900);
    expect(rateToIntervalMs(1000)).toBe(900);
    expect(rateToIntervalMs(60)).toBeGreaterThan(900);
    expect(rateToIntervalMs(60)).toBeLessThan(2600);
  });

  it("never slows down as the rate rises", () => {
    let previous = Number.POSITIVE_INFINITY;
    for (let rate = 0; rate <= 120; rate += 10) {
      const interval = rateToIntervalMs(rate);
      expect(interval).toBeLessThanOrEqual(previous);
      previous = interval;
    }
  });
});

describe("PulseSonifier (guarded; jsdom has no Web Audio)", () => {
  it("reports unsupported in jsdom and start/stop are safe no-ops", () => {
    expect(sonificationSupported()).toBe(false);
    const s = new PulseSonifier();
    expect(() => {
      s.update({ rate: 30, confidence: 0.8 });
      s.start();
      s.stop();
    }).not.toThrow();
    expect(s.isRunning).toBe(false); // never started without an AudioContext
  });
});
