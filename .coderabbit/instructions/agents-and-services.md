---
id: agents-and-services
name: Agents, orchestrator and services
paths:
  - "agents/**"
  - "orchestrator/**"
  - "packages/**"
  - "digital_twin/**"
  - "api/**"
  - "data_fabric/**"
---

CLAUDE.md's Architecture, Kafka, Testing and Code Quality Rules apply, with the 14 invariants
(I-1 to I-14) in `.claude/skills/synapse-engineer/`. Check these in particular:

- Agents call each other over A2A (HTTP JSON-RPC 2.0). Kafka is for event sourcing, audit and the
  twin's synchronisation, never for inter-agent RPC (ADR-038).
- Each agent has its own reward function (I-2). Agent outputs validate against
  `proto/domain/*.schema.json` (I-3).
- Execution below an agent's confidence threshold escalates to a human (I-5).
- The audit and the runtime context are append-only (I-4, I-14).
- Kafka goes through `synapse_common.kafka_client` only. No paid API client is imported (I-1).
- An agent's `execute()` that reports success must have changed the world. The count of stub
  `execute()` methods in `scripts/audit/agency_truth.py` only goes down (ADR-052).
- Every `spec.yaml` invariant has a test that asserts within 20 lines of its `INV-*` ID.
