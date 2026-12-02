import type { WsState } from "@transport/ws-multiplex";
import fc from "fast-check";
import { describe, expect, it } from "vitest";
import {
  FEED_WINDOW_MS,
  type FeedEvidence,
  HEALTH_FRESH_MS,
  type HealthEvidence,
  type PostureReading,
  type ReviewEvidence,
  agoText,
  countdownText,
  feedSlot,
  healthSlot,
  isReceiving,
  reviewSlot,
  watchLine,
  worldSlot,
} from "../watch";

// ADR-065 stage 3, acceptance: the Feed slot is quiet only if the socket is open, an
// event or pong arrived within its window, and the gateway has not said it has no event
// stream; Health is quiet only on a fresh, healthy posture. Today's pill calls any open
// socket "Live", and the example near the end is a case where that is false.

const NOW = 1_800_000_000_000;
const DOT = "\u00b7";

/** No instant, or one from ten feed windows ago to five seconds ahead (clock skew). */
const instantArb: fc.Arbitrary<number | null> = fc.oneof(
  fc.constant(null),
  fc.integer({ min: NOW - 10 * FEED_WINDOW_MS, max: NOW + 5_000 }),
);

const socketArb: fc.Arbitrary<WsState> = fc.constantFrom(
  "idle",
  "connecting",
  "open",
  "closing",
  "closed",
);

const feedArb: fc.Arbitrary<FeedEvidence> = fc.record({
  socket: socketArb,
  lastEventAt: instantArb,
  lastDecisionAt: instantArb,
  lastPongAt: instantArb,
  noEventStream: fc.boolean(),
  retryAt: instantArb,
});

const nameArb = fc.constantFrom("pricing", "routing", "demand", "ollama");

const postureArb: fc.Arbitrary<PostureReading> = fc.record({
  degraded: fc.boolean(),
  openBreakers: fc.uniqueArray(nameArb, { maxLength: 3 }),
  brownoutCities: fc.uniqueArray(fc.constantFrom("bengaluru", "mumbai"), { maxLength: 2 }),
});

const healthArb: fc.Arbitrary<HealthEvidence> = fc.record({
  posture: fc.option(postureArb, { nil: null }),
  checkedAt: instantArb,
  failedAt: instantArb,
});

const reviewArb: fc.Arbitrary<ReviewEvidence> = fc.record({
  receiving: fc.boolean(),
  waiting: fc.nat({ max: 12 }),
  nextDeadlineAt: instantArb,
  lapsed: fc.nat({ max: 3 }),
  lastLapsedAt: instantArb,
});

function recent(at: number | null, windowMs: number): boolean {
  return at !== null && NOW - at >= 0 && NOW - at <= windowMs;
}

describe("Feed slot: never quiet when blind", () => {
  it("is quiet only with an open socket, an event stream, and a recent event or pong", () => {
    fc.assert(
      fc.property(feedArb, (feed) => {
        const slot = feedSlot(feed, NOW);
        if (slot.state === "quiet") {
          expect(feed.socket).toBe("open");
          expect(feed.noEventStream).toBe(false);
          expect(
            recent(feed.lastEventAt, FEED_WINDOW_MS) || recent(feed.lastPongAt, FEED_WINDOW_MS),
          ).toBe(true);
        }
      }),
    );
  });

  it("is quiet whenever all three hold, so receiving is never reported as blind", () => {
    fc.assert(
      fc.property(feedArb, (feed) => {
        const evidence =
          feed.socket === "open" &&
          !feed.noEventStream &&
          (recent(feed.lastEventAt, FEED_WINDOW_MS) || recent(feed.lastPongAt, FEED_WINDOW_MS));
        expect(isReceiving(feed, NOW)).toBe(evidence);
        expect(feedSlot(feed, NOW).state).toBe(evidence ? "quiet" : "blind");
      }),
    );
  });

  it("says 'Receiving' only when it is quiet", () => {
    fc.assert(
      fc.property(feedArb, (feed) => {
        const slot = feedSlot(feed, NOW);
        expect(slot.text.startsWith("Receiving")).toBe(slot.state === "quiet");
      }),
    );
  });
});

describe("Health slot: quiet only on a fresh, healthy posture", () => {
  it("is quiet only when the last read is recent, has not failed since, and shows nothing wrong", () => {
    fc.assert(
      fc.property(healthArb, (health) => {
        if (healthSlot(health, NOW).state !== "quiet") return;
        expect(health.posture).not.toBeNull();
        expect(recent(health.checkedAt, HEALTH_FRESH_MS)).toBe(true);
        if (health.failedAt !== null && health.checkedAt !== null) {
          expect(health.failedAt).toBeLessThan(health.checkedAt);
        }
        expect(health.posture?.degraded).toBe(false);
        expect(health.posture?.openBreakers).toEqual([]);
        expect(health.posture?.brownoutCities).toEqual([]);
      }),
    );
  });

  it("is blind, never normal or degraded, once a read has failed since the last success", () => {
    fc.assert(
      fc.property(healthArb, (health) => {
        fc.pre(
          health.failedAt !== null &&
            (health.checkedAt === null || health.failedAt >= health.checkedAt),
        );
        expect(healthSlot(health, NOW).state).toBe("blind");
      }),
    );
  });

  it("says 'Health normal' only when it is quiet", () => {
    fc.assert(
      fc.property(healthArb, (health) => {
        const slot = healthSlot(health, NOW);
        expect(slot.text.startsWith("Health normal")).toBe(slot.state === "quiet");
      }),
    );
  });
});

describe("Review slot", () => {
  it("never claims an empty queue while escalations are not received", () => {
    fc.assert(
      fc.property(reviewArb, (review) => {
        fc.pre(!review.receiving);
        const slot = reviewSlot(review, NOW);
        expect(slot.state).toBe("blind");
        expect(slot.text).not.toMatch(/Nothing waits/);
      }),
    );
  });

  it("asks for attention whenever a received decision waits", () => {
    fc.assert(
      fc.property(reviewArb, (review) => {
        fc.pre(review.receiving && review.waiting > 0);
        expect(reviewSlot(review, NOW).state).toBe("attention");
      }),
    );
  });
});

describe("the sentences of ADR-065 3.9", () => {
  const healthy: PostureReading = { degraded: false, openBreakers: [], brownoutCities: [] };

  it("words each state as the ADR does", () => {
    expect(
      feedSlot(
        {
          socket: "open",
          lastEventAt: NOW - 14_000,
          lastDecisionAt: NOW - 14_000,
          lastPongAt: null,
          noEventStream: false,
          retryAt: null,
        },
        NOW,
      ),
    ).toEqual({ state: "quiet", text: `Receiving ${DOT} last decision 14 s ago` });
    expect(
      feedSlot(
        {
          socket: "closed",
          lastEventAt: NOW - 120_000,
          lastDecisionAt: NOW - 120_000,
          lastPongAt: null,
          noEventStream: false,
          retryAt: NOW + 8_000,
        },
        NOW,
      ),
    ).toEqual({
      state: "blind",
      text: `Not receiving live data ${DOT} retrying in 8 s ${DOT} last data 2 min ago`,
    });
    expect(healthSlot({ posture: healthy, checkedAt: NOW - 10_000, failedAt: null }, NOW)).toEqual({
      state: "quiet",
      text: `Health normal ${DOT} checked 10 s ago`,
    });
    expect(
      healthSlot(
        {
          posture: { degraded: true, openBreakers: ["pricing", "routing"], brownoutCities: [] },
          checkedAt: NOW - 5_000,
          failedAt: null,
        },
        NOW,
      ),
    ).toEqual({
      state: "degraded",
      text: "Running degraded: 2 circuit breakers open (pricing, routing)",
    });
    expect(
      healthSlot({ posture: healthy, checkedAt: NOW - 200_000, failedAt: NOW - 60_000 }, NOW),
    ).toEqual({ state: "blind", text: `Health unknown ${DOT} last check failed 1 min ago` });
    expect(
      reviewSlot(
        {
          receiving: true,
          waiting: 2,
          nextDeadlineAt: NOW + 192_000,
          lapsed: 0,
          lastLapsedAt: null,
        },
        NOW,
      ),
    ).toEqual({
      state: "attention",
      text: `2 decisions wait for review ${DOT} the next window ends in 3:12`,
    });
    expect(worldSlot({ simulated: true })).toEqual({
      state: "simulated",
      text: "Simulated stores",
    });
    expect(worldSlot({ simulated: false })).toBeNull();
  });

  it("can fail: today's pill reads 'Live' for an open socket the gateway feeds only heartbeats", () => {
    // ConnectionPill maps socket state "open" to "Live", whatever arrives on it.
    const todaysPill = (socket: WsState): string => (socket === "open" ? "Live" : "Offline");
    const heartbeatOnly: FeedEvidence = {
      socket: "open",
      lastEventAt: null,
      lastDecisionAt: null,
      lastPongAt: NOW - 1_000,
      noEventStream: true,
      retryAt: null,
    };
    expect(todaysPill(heartbeatOnly.socket)).toBe("Live");
    expect(feedSlot(heartbeatOnly, NOW)).toEqual({
      state: "blind",
      text: "Connected, but the gateway reports no event stream",
    });

    // A half-open socket: open, but nothing has answered for longer than the window.
    const silent: FeedEvidence = {
      ...heartbeatOnly,
      noEventStream: false,
      lastPongAt: NOW - FEED_WINDOW_MS - 1,
    };
    expect(todaysPill(silent.socket)).toBe("Live");
    expect(feedSlot(silent, NOW).state).toBe("blind");
  });

  it("is a pure function of its evidence and instant", () => {
    const evidence = {
      feed: {
        socket: "open" as const,
        lastEventAt: NOW - 1_000,
        lastDecisionAt: NOW - 1_000,
        lastPongAt: NOW - 1_000,
        noEventStream: false,
        retryAt: null,
      },
      health: { posture: healthy, checkedAt: NOW - 1_000, failedAt: null },
      review: { receiving: true, waiting: 0, nextDeadlineAt: null, lapsed: 0, lastLapsedAt: null },
      world: { simulated: true },
    };
    expect(watchLine(evidence, NOW)).toEqual(watchLine(evidence, NOW));
    expect(watchLine(evidence, NOW).review).toEqual({
      state: "quiet",
      text: "Nothing waits for review",
    });
  });
});

describe("time words", () => {
  it("reads ages in whole units, and a future instant as no time at all", () => {
    expect(agoText(NOW - 59_999, NOW)).toBe("59 s ago");
    expect(agoText(NOW - 60_000, NOW)).toBe("1 min ago");
    expect(agoText(NOW - 3 * 3_600_000, NOW)).toBe("3 h ago");
    expect(agoText(NOW - 2 * 86_400_000, NOW)).toBe("2 d ago");
    expect(agoText(NOW + 5_000, NOW)).toBe("0 s ago");
  });

  it("counts down in m:ss and stops at zero", () => {
    expect(countdownText(NOW + 192_000, NOW)).toBe("3:12");
    expect(countdownText(NOW + 1, NOW)).toBe("0:01");
    expect(countdownText(NOW - 5_000, NOW)).toBe("0:00");
  });
});
