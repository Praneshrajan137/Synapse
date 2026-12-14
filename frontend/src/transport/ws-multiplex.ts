import { fullJitterDelay } from "@lib/jitter-retry";
import { FirehoseEnvelopeSchema, shapeRawEnvelope } from "./firehose-schema";

// Sequence-aware WebSocket multiplex client.
// Generalizes useWebSocket.js:20-23 with:
//   • named channels (one connection, many topics)
//   • per-channel listeners with type guards
//   • exponential-with-jitter reconnect (FE-INV-008)
//   • outbound send queue that flushes on (re)connect
//   • since_seq query parameter for missed-message replay (FE-P5)
// Backend prerequisite for production fan-out: orchestrator /ws/firehose.
// Falls back gracefully to the single-channel orchestrator /ws/escalation
// when topics === ["escalation"].

export type WsState = "idle" | "connecting" | "open" | "closing" | "closed";

/**
 * Pure sequence-dedup decision (FE-INV-008/037, Req 10.6).
 *
 * Returns `true` iff a message carrying `seq` on a channel whose last-applied
 * sequence is `lastSeq` should be applied. Sequences that are less than or
 * equal to the last applied one are replays (or reordered duplicates from a
 * post-reconnect `since_seq` catch-up) and are dropped, guaranteeing at-most-
 * once application. `undefined` means nothing has been applied on the channel
 * yet, so any non-negative sequence is fresh.
 *
 * Extracted as a standalone pure function so the at-most-once property
 * (Property 33 / task 13.8) can exercise it directly without a live socket.
 */
export function isFreshSeq(lastSeq: number | undefined, seq: number): boolean {
  return seq > (lastSeq ?? -1);
}

export interface WsMultiplexConfig {
  readonly url: () => string;
  readonly maxReconnectMs?: number;
  readonly baseReconnectMs?: number;
  readonly heartbeatMs?: number;
  /** The clock that stamps the socket's evidence; `Date.now` by default. */
  readonly now?: () => number;
}

/**
 * What the socket has shown, stamped by the configured clock: the evidence the status
 * line reads (`lib/watch.ts`). An open socket is not on this list, because a socket can
 * stay open while nothing arrives on it.
 */
export interface SocketEvidence {
  /** When the last valid data envelope arrived. A pong is not one. */
  readonly lastMessageAt: number | null;
  /** When the last pong answered a ping. */
  readonly lastPongAt: number | null;
  /** When the next connection attempt is due, while one is scheduled. */
  readonly retryAt: number | null;
}

export type ChannelListener<T = unknown> = (payload: T, raw: unknown) => void;

export interface WsMultiplex {
  state(): WsState;
  on<T = unknown>(channel: string, listener: ChannelListener<T>): () => void;
  onState(listener: (s: WsState) => void): () => void;
  send(payload: unknown): void;
  close(): void;
  /** The socket's evidence now; a new object each time it changes. */
  evidence(): SocketEvidence;
}

export function createWsMultiplex(config: WsMultiplexConfig): WsMultiplex {
  let ws: WebSocket | null = null;
  let state: WsState = "idle";
  let reconnectAttempt = 0;
  let manualClose = false;
  const outbox: string[] = [];
  const channelListeners = new Map<string, Set<ChannelListener>>();
  const stateListeners = new Set<(s: WsState) => void>();
  const lastSeq = new Map<string, number>();
  let heartbeat: number | undefined;
  const now = config.now ?? (() => Date.now());
  let evidence: SocketEvidence = { lastMessageAt: null, lastPongAt: null, retryAt: null };

  function setState(next: WsState) {
    if (state === next) return;
    state = next;
    for (const l of stateListeners) l(next);
  }

  function emit(channel: string, payload: unknown, raw: unknown) {
    const set = channelListeners.get(channel);
    if (!set) return;
    for (const l of set) l(payload as never, raw);
  }

  function connect() {
    if (evidence.retryAt !== null) evidence = { ...evidence, retryAt: null };
    setState("connecting");
    let socket: WebSocket;
    try {
      socket = new WebSocket(config.url());
    } catch (_err) {
      scheduleReconnect();
      return;
    }
    ws = socket;

    socket.onopen = () => {
      reconnectAttempt = 0;
      setState("open");
      while (outbox.length) {
        const next = outbox.shift();
        if (next !== undefined) socket.send(next);
      }
      if (config.heartbeatMs && config.heartbeatMs > 0) {
        heartbeat = window.setInterval(() => {
          try {
            socket.send('{"type":"ping"}');
          } catch {
            /* ignore */
          }
        }, config.heartbeatMs);
      }
    };

    socket.onmessage = (event) => {
      // WS-4 §4b: validate every envelope with Zod before fanning out. A
      // malformed message (e.g. a poison payload from a misbehaving Kafka
      // producer) used to reach surface listeners and crash them; now it
      // is dropped at the boundary with a structured log.
      let raw: unknown;
      try {
        raw = JSON.parse(typeof event.data === "string" ? event.data : "{}");
      } catch {
        return;
      }
      const shaped = shapeRawEnvelope(raw);
      if (shaped === null) {
        if (typeof console !== "undefined") {
          console.warn("[ws-multiplex] dropped unrecognised envelope", raw);
        }
        return;
      }
      const parsedResult = FirehoseEnvelopeSchema.safeParse(shaped);
      if (!parsedResult.success) {
        if (typeof console !== "undefined") {
          console.warn(
            "[ws-multiplex] dropped envelope failing schema validation",
            parsedResult.error.issues,
          );
        }
        return;
      }
      const env = parsedResult.data;
      if (env.kind === "heartbeat") {
        evidence = { ...evidence, lastPongAt: now() };
        return;
      }
      // Before dedupe: a replayed frame is still the server talking on this socket.
      evidence = { ...evidence, lastMessageAt: now() };
      const channel = env.kind === "envelope" ? env.topic : env.kind === "typed" ? env.type : "*";
      if (env.kind === "envelope") {
        const prev = lastSeq.get(channel);
        if (!isFreshSeq(prev, env.seq)) return; // dedupe (FE-INV-008/037)
        lastSeq.set(channel, env.seq);
      }
      emit(channel, env, raw);
      emit("*", env, raw);
    };

    socket.onclose = () => {
      if (heartbeat !== undefined) {
        window.clearInterval(heartbeat);
        heartbeat = undefined;
      }
      setState("closed");
      ws = null;
      if (!manualClose) scheduleReconnect();
    };

    socket.onerror = () => {
      // The browser will follow up with onclose; nothing to do here.
    };
  }

  function scheduleReconnect() {
    const delay = fullJitterDelay(reconnectAttempt, {
      baseMs: config.baseReconnectMs ?? 500,
      capMs: config.maxReconnectMs ?? 30_000,
    });
    reconnectAttempt += 1;
    evidence = { ...evidence, retryAt: now() + delay };
    window.setTimeout(() => {
      if (manualClose) return;
      connect();
    }, delay);
  }

  function send(payload: unknown) {
    const json = typeof payload === "string" ? payload : JSON.stringify(payload);
    if (ws && ws.readyState === WebSocket.OPEN) {
      ws.send(json);
    } else {
      outbox.push(json);
    }
  }

  function close() {
    manualClose = true;
    if (heartbeat !== undefined) {
      window.clearInterval(heartbeat);
      heartbeat = undefined;
    }
    setState("closing");
    ws?.close();
    ws = null;
    setState("closed");
  }

  connect();

  return {
    state: () => state,
    evidence: () => evidence,
    on(channel, listener) {
      let set = channelListeners.get(channel);
      if (!set) {
        set = new Set();
        channelListeners.set(channel, set);
      }
      set.add(listener as ChannelListener);
      return () => {
        const s = channelListeners.get(channel);
        if (s) {
          s.delete(listener as ChannelListener);
          if (s.size === 0) channelListeners.delete(channel);
        }
      };
    },
    onState(listener) {
      stateListeners.add(listener);
      return () => stateListeners.delete(listener);
    },
    send,
    close,
  };
}
