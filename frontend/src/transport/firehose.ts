import { type AgentMetric, AgentMetricSchema } from "@domain/agent-metric";
import { type CognitionEvent, CognitionEventSchema } from "@domain/cognition-event";
import { type DecisionEnvelope, DecisionEnvelopeSchema } from "@domain/decision-envelope";
import { type DemandForecast, DemandForecastSchema } from "@domain/demand-forecast";
import { type DisruptionAlert, DisruptionAlertSchema } from "@domain/disruption-alert";
import { type EscalationMessage, EscalationMessageSchema } from "@domain/escalation";
import { type FreshnessAlert, FreshnessAlertSchema } from "@domain/freshness-alert";
import { type PricingUpdate, PricingUpdateSchema } from "@domain/pricing-update";
import type { City } from "@domain/primitives";
import { type RoutePlan, RoutePlanSchema } from "@domain/route-plan";
import { type TwinDivergenceEvent, TwinDivergenceEventSchema } from "@domain/twin-state";
import type { ZodIssue } from "zod";
import { type SocketEvidence, type WsMultiplex, createWsMultiplex } from "./ws-multiplex";

// Typed wrapper around the WS multiplex pointed at /ws/firehose.
// Server envelope: { topic, seq, ts, payload }. We unwrap and Zod-validate
// per-channel payloads before dispatching to listeners.
//
// ADR-044: `decision` validates against the LEAN DecisionEnvelopeSchema (the
// outbox payload that actually flows — the previous strict ConsensusDecision
// schema rejected every live envelope), and the new `escalation` channel
// carries HITL escalations through the same multiplexed socket.

export type FirehoseChannel =
  | "decision"
  | "disruption"
  | "routing"
  | "demand"
  | "twin"
  | "freshness"
  | "pricing"
  | "escalation"
  | "cognition"
  | "metric";

interface ChannelPayloadMap {
  decision: DecisionEnvelope;
  disruption: DisruptionAlert;
  routing: RoutePlan;
  demand: DemandForecast;
  twin: TwinDivergenceEvent;
  freshness: FreshnessAlert;
  pricing: PricingUpdate;
  escalation: EscalationMessage;
  cognition: CognitionEvent;
  metric: AgentMetric;
}

const SCHEMAS = {
  decision: DecisionEnvelopeSchema,
  disruption: DisruptionAlertSchema,
  routing: RoutePlanSchema,
  demand: DemandForecastSchema,
  // Union: the DivergenceMonitor's alert shape (the real producer) OR a full
  // TwinState snapshot — alerts previously failed the snapshot schema and
  // the twin channel was silently dead (same defect class as `decision`).
  twin: TwinDivergenceEventSchema,
  freshness: FreshnessAlertSchema,
  pricing: PricingUpdateSchema,
  escalation: EscalationMessageSchema,
  cognition: CognitionEventSchema,
  // ADR-053: was `null` (open-shape/dead) — now a real producer emits this,
  // so it validates against the agent-metric schema like every other channel.
  metric: AgentMetricSchema,
} as const;

/** A validated payload on channel `C`, with the envelope it arrived in. */
export type FirehoseListener<C extends FirehoseChannel> = (
  payload: ChannelPayloadMap[C],
  envelope: { seq: number; ts: string },
) => void;

/**
 * A frame whose envelope was well-formed but whose payload FAILED its channel's
 * Domain_Schema, so it never reached app code (Req 8.2). It is reported to
 * {@link FirehoseClient.onRejection} subscribers instead of staying a console
 * line, so a surface can render the schema-violation state rather than keep
 * presenting its last good data as a healthy live feed.
 */
export interface FirehoseRejection {
  readonly channel: FirehoseChannel;
  /** Envelope sequence number of the rejected frame. */
  readonly seq: number;
  /** The first schema issue as `path: message`, for diagnosis. */
  readonly reason: string;
}

/**
 * The feed's evidence for the status line (`lib/watch.ts`): the socket's, plus what
 * the envelopes said. The gateway sends a heartbeat metric only on the paths where its
 * Kafka consumer is missing or failed to start (`api/routers/firehose.py`), so one is
 * the gateway saying it has no event stream; the next data event says it has one again.
 */
interface FeedEvidence {
  /** When the last data event arrived that is not the gateway's heartbeat. */
  readonly lastEventAt: number | null;
  /** When the last decision arrived. */
  readonly lastDecisionAt: number | null;
  /** A gateway heartbeat has arrived since the last data event. */
  readonly noEventStream: boolean;
}

export interface FirehoseEvidence extends SocketEvidence, FeedEvidence {}

/** The gateway's heartbeat metric: `{ city, type: "heartbeat" }`. */
export function isGatewayHeartbeat(payload: unknown): boolean {
  return (
    typeof payload === "object" &&
    payload !== null &&
    "type" in payload &&
    payload.type === "heartbeat"
  );
}

export interface FirehoseClient {
  state: WsMultiplex["state"];
  onState: WsMultiplex["onState"];
  close: WsMultiplex["close"];
  /** The feed's evidence now; a new object each time it changes. */
  evidence(): FirehoseEvidence;
  on<C extends FirehoseChannel>(channel: C, listener: FirehoseListener<C>): () => void;
  /**
   * Subscribe to payload rejections; returns the unsubscribe. A rejected frame
   * is reported once per `on()` subscription that received it.
   */
  onRejection(listener: (rejection: FirehoseRejection) => void): () => void;
}

export interface CreateFirehoseOptions {
  readonly host?: string | undefined;
  readonly topics: ReadonlyArray<FirehoseChannel>;
  readonly city: City;
  readonly sinceSeq?: number | undefined;
  /** The clock that stamps the evidence; `Date.now` by default. */
  readonly now?: (() => number) | undefined;
}

/** The first schema issue as `path: message`, which is what a rejection reports. */
function describeIssue(issue: ZodIssue | undefined): string {
  if (issue === undefined) return "payload: failed schema validation";
  const where = issue.path.length > 0 ? issue.path.join(".") : "payload";
  return `${where}: ${issue.message}`;
}

export function createFirehose(opts: CreateFirehoseOptions): FirehoseClient {
  const proto = window.location.protocol === "https:" ? "wss" : "ws";
  const host = opts.host ?? window.location.host;
  const url = () => {
    const params = new URLSearchParams({
      topics: opts.topics.join(","),
      city: opts.city,
    });
    if (opts.sinceSeq) params.set("since_seq", String(opts.sinceSeq));
    return `${proto}://${host}/ws/firehose?${params.toString()}`;
  };
  const now = opts.now ?? (() => Date.now());
  const mux = createWsMultiplex({ url, heartbeatMs: 20_000, now });
  const rejectionListeners = new Set<(rejection: FirehoseRejection) => void>();

  // What the envelopes said, recorded once per envelope rather than once per listener.
  // The wildcard sees only envelopes that passed dedupe.
  let feed: FeedEvidence = { lastEventAt: null, lastDecisionAt: null, noEventStream: false };
  mux.on("*", (parsedEnvelope) => {
    const envelope = parsedEnvelope as { kind?: string; topic?: string; payload?: unknown };
    if (envelope.kind !== "envelope") return;
    if (envelope.topic === "metric" && isGatewayHeartbeat(envelope.payload)) {
      if (!feed.noEventStream) feed = { ...feed, noEventStream: true };
      return;
    }
    const at = now();
    feed = {
      lastEventAt: at,
      lastDecisionAt: envelope.topic === "decision" ? at : feed.lastDecisionAt,
      noEventStream: false,
    };
  });
  // One object per change, so a reader can compare snapshots by identity.
  let snapshot: FirehoseEvidence | null = null;
  let snapshotSocket: SocketEvidence | null = null;
  let snapshotFeed: FeedEvidence | null = null;

  return {
    state: mux.state.bind(mux),
    evidence() {
      const socket = mux.evidence();
      if (snapshot === null || snapshotSocket !== socket || snapshotFeed !== feed) {
        snapshot = { ...socket, ...feed };
        snapshotSocket = socket;
        snapshotFeed = feed;
      }
      return snapshot;
    },
    onState: mux.onState.bind(mux),
    close: mux.close.bind(mux),
    on(channel, listener) {
      return mux.on(channel, (rawEnvelope) => {
        const envelope = rawEnvelope as { seq?: number; ts?: string; payload?: unknown };
        if (typeof envelope.seq !== "number" || typeof envelope.ts !== "string") return;
        // Every channel now has a Zod schema (ADR-053 gave `metric` a real
        // producer + payload contract) — validate before dispatching so a
        // poison message never reaches app code.
        const parsed = SCHEMAS[channel].safeParse(envelope.payload);
        if (!parsed.success) {
          // eslint-disable-next-line no-console
          console.warn(`firehose_${channel}_rejected`, parsed.error.issues);
          // The payload still never reaches app code, but the rejection is
          // reported, not swallowed: a silent drop is what let a surface keep
          // rendering its last good rows as if the feed were healthy.
          const rejection: FirehoseRejection = {
            channel,
            seq: envelope.seq,
            reason: describeIssue(parsed.error.issues[0]),
          };
          for (const notify of rejectionListeners) notify(rejection);
          return;
        }
        listener(parsed.data as ChannelPayloadMap[typeof channel], {
          seq: envelope.seq,
          ts: envelope.ts,
        });
      });
    },
    onRejection(listener) {
      rejectionListeners.add(listener);
      return () => {
        rejectionListeners.delete(listener);
      };
    },
  };
}
