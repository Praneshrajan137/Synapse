import type { WsState } from "@transport/ws-multiplex";

// The status line (ADR-065 3.9 and stage 3): one pure function turns what the console
// knows about its own inputs into four slots, Feed, Health, Review and World. Each slot
// is one sentence plus the state that colours it.
//
// The rule is "quiet when verified normal, never quiet when blind". A slot is quiet only
// while fresh evidence says nothing is wrong. Missing, stale or failed evidence makes it
// blind, which is neutral text on a hatched ground, and its sentence says what is missing
// and how old the last evidence is. A socket that is open is not evidence of receiving:
// the gateway keeps a socket open, and sends heartbeats, when it has no event stream at
// all (api/routers/firehose.py sends a heartbeat metric only on the paths where its Kafka
// consumer is missing or failed to start).

/** How a slot is drawn. `blind` is neutral text on a hatched ground. */
export type SlotState = "quiet" | "blind" | "degraded" | "attention" | "simulated";

export interface Slot {
  readonly state: SlotState;
  /** The slot's one sentence, in ADR-065 3.9's words. */
  readonly text: string;
}

/**
 * An event or a pong within this long keeps the feed receiving. The firehose pings
 * every 20 s (`transport/firehose.ts`), so a live socket answers at least twice in it.
 */
export const FEED_WINDOW_MS = 45_000;

/** A posture read stays fresh this long: three missed 15 s polls (`usePosture`). */
export const HEALTH_FRESH_MS = 45_000;

export interface FeedEvidence {
  /** The firehose socket's state. */
  readonly socket: WsState;
  /** When the last data event arrived, on any channel; a heartbeat or pong is not one. */
  readonly lastEventAt: number | null;
  /** When the last decision arrived, for the sentence. */
  readonly lastDecisionAt: number | null;
  /** When the last pong answered a ping. */
  readonly lastPongAt: number | null;
  /** The gateway has said it has no event stream (a heartbeat metric) since the last event. */
  readonly noEventStream: boolean;
  /** When the transport will try to connect again, if it is waiting to. */
  readonly retryAt: number | null;
}

export interface PostureReading {
  readonly degraded: boolean;
  readonly openBreakers: ReadonlyArray<string>;
  readonly brownoutCities: ReadonlyArray<string>;
}

export interface HealthEvidence {
  /** The last posture read that succeeded, or null before one has. */
  readonly posture: PostureReading | null;
  /** When that read succeeded. */
  readonly checkedAt: number | null;
  /** When the last read failed, if one has. */
  readonly failedAt: number | null;
}

export interface ReviewEvidence {
  /** Whether escalations are being received. When they are not, the count is not known. */
  readonly receiving: boolean;
  readonly waiting: number;
  /** When the soonest review window ends, if a decision is waiting. */
  readonly nextDeadlineAt: number | null;
  /** Review windows that ended unreviewed, and when the last one ended. */
  readonly lapsed: number;
  readonly lastLapsedAt: number | null;
}

export interface WorldEvidence {
  /** Whether the stores are a simulation; null when the autonomy read has not said. */
  readonly simulated: boolean | null;
}

export interface WatchEvidence {
  readonly feed: FeedEvidence;
  readonly health: HealthEvidence;
  readonly review: ReviewEvidence;
  readonly world: WorldEvidence;
}

export interface WatchLine {
  readonly feed: Slot;
  readonly health: Slot;
  readonly review: Slot;
  /** Null for real stores: the unmarked case says nothing. */
  readonly world: Slot | null;
}

function within(at: number | null, now: number, windowMs: number): boolean {
  return at !== null && Number.isFinite(at) && now - at >= 0 && now - at <= windowMs;
}

/** "14 s ago", "2 min ago", "3 h ago" or "2 d ago". A future instant reads "0 s ago". */
export function agoText(at: number, now: number): string {
  const seconds = Math.floor(Math.max(0, now - at) / 1000);
  if (seconds < 60) return `${seconds} s ago`;
  const minutes = Math.floor(seconds / 60);
  if (minutes < 60) return `${minutes} min ago`;
  const hours = Math.floor(minutes / 60);
  if (hours < 24) return `${hours} h ago`;
  return `${Math.floor(hours / 24)} d ago`;
}

/** A countdown as "m:ss", never below zero. */
export function countdownText(until: number, now: number): string {
  const seconds = Math.max(0, Math.ceil((until - now) / 1000));
  return `${Math.floor(seconds / 60)}:${String(seconds % 60).padStart(2, "0")}`;
}

function plural(count: number, one: string, many: string): string {
  return `${count} ${count === 1 ? one : many}`;
}

/** Whether the feed is receiving: the only condition under which its slot is quiet. */
export function isReceiving(feed: FeedEvidence, now: number): boolean {
  return (
    feed.socket === "open" &&
    !feed.noEventStream &&
    (within(feed.lastEventAt, now, FEED_WINDOW_MS) || within(feed.lastPongAt, now, FEED_WINDOW_MS))
  );
}

export function feedSlot(feed: FeedEvidence, now: number): Slot {
  if (isReceiving(feed, now)) {
    const last =
      feed.lastDecisionAt === null
        ? "no decision yet"
        : `last decision ${agoText(feed.lastDecisionAt, now)}`;
    return { state: "quiet", text: `Receiving \u00b7 ${last}` };
  }
  if (feed.socket === "open" && feed.noEventStream) {
    return { state: "blind", text: "Connected, but the gateway reports no event stream" };
  }
  const parts = ["Not receiving live data"];
  if (feed.retryAt !== null && feed.retryAt > now) {
    parts.push(`retrying in ${Math.ceil((feed.retryAt - now) / 1000)} s`);
  }
  parts.push(
    feed.lastEventAt === null ? "no data yet" : `last data ${agoText(feed.lastEventAt, now)}`,
  );
  return { state: "blind", text: parts.join(" \u00b7 ") };
}

/** Whether the posture read is fresh: recent, and not failed since. */
export function isHealthFresh(health: HealthEvidence, now: number): boolean {
  return (
    health.posture !== null &&
    within(health.checkedAt, now, HEALTH_FRESH_MS) &&
    (health.failedAt === null || health.checkedAt === null || health.failedAt < health.checkedAt)
  );
}

function degradedText(posture: PostureReading): string {
  if (posture.openBreakers.length > 0) {
    const breakers = plural(posture.openBreakers.length, "circuit breaker", "circuit breakers");
    return `Running degraded: ${breakers} open (${posture.openBreakers.join(", ")})`;
  }
  if (posture.brownoutCities.length > 0) {
    return `Running degraded: load shedding in ${posture.brownoutCities.join(", ")}`;
  }
  return "Running degraded";
}

function isHealthy(posture: PostureReading): boolean {
  return (
    !posture.degraded && posture.openBreakers.length === 0 && posture.brownoutCities.length === 0
  );
}

export function healthSlot(health: HealthEvidence, now: number): Slot {
  if (!isHealthFresh(health, now) || health.posture === null || health.checkedAt === null) {
    if (
      health.failedAt !== null &&
      (health.checkedAt === null || health.failedAt >= health.checkedAt)
    ) {
      return {
        state: "blind",
        text: `Health unknown \u00b7 last check failed ${agoText(health.failedAt, now)}`,
      };
    }
    return {
      state: "blind",
      text:
        health.checkedAt === null
          ? "Health unknown \u00b7 not checked yet"
          : `Health unknown \u00b7 last checked ${agoText(health.checkedAt, now)}`,
    };
  }
  if (!isHealthy(health.posture)) return { state: "degraded", text: degradedText(health.posture) };
  return { state: "quiet", text: `Health normal \u00b7 checked ${agoText(health.checkedAt, now)}` };
}

export function reviewSlot(review: ReviewEvidence, now: number): Slot {
  if (!review.receiving) {
    return { state: "blind", text: "Review queue unknown \u00b7 not receiving escalations" };
  }
  if (review.waiting > 0) {
    const waiting = `${plural(review.waiting, "decision waits", "decisions wait")} for review`;
    const next =
      review.nextDeadlineAt === null
        ? null
        : `the next window ends in ${countdownText(review.nextDeadlineAt, now)}`;
    return { state: "attention", text: next === null ? waiting : `${waiting} \u00b7 ${next}` };
  }
  if (review.lapsed > 0) {
    const when = review.lastLapsedAt === null ? "" : ` ${agoText(review.lastLapsedAt, now)}`;
    const windows = plural(review.lapsed, "review window", "review windows");
    return {
      state: "attention",
      text: `${windows} ended unreviewed${when} \u00b7 expected: deferred by policy`,
    };
  }
  return { state: "quiet", text: "Nothing waits for review" };
}

export function worldSlot(world: WorldEvidence): Slot | null {
  if (world.simulated === true) return { state: "simulated", text: "Simulated stores" };
  if (world.simulated === null) return { state: "blind", text: "Store source unknown" };
  return null;
}

/** The whole status line at `now`. Pure: the same evidence and instant give the same line. */
export function watchLine(evidence: WatchEvidence, now: number): WatchLine {
  return {
    feed: feedSlot(evidence.feed, now),
    health: healthSlot(evidence.health, now),
    review: reviewSlot(evidence.review, now),
    world: worldSlot(evidence.world),
  };
}
