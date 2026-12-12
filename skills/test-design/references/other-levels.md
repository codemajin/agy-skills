# Other Test Levels (Lightweight Design)

Summarizes the "signals that a level is needed" and the "minimum perspectives for lightweight
design" for test levels beyond unit and integration testing that must still be noted when
requirements call for them.

This skill does not produce full test designs for these levels. Limit the "Other Levels (When
Applicable)" section of the design document to brief candidate scenarios, focus points, and
threshold criteria. If a full test design is needed for one of these levels, note that under "Open
Questions".

---

## E2E (End-to-End) Testing

**Signals That It Is Needed**:
- Requirements are expressed as a full user workflow ("A user does X, then Y, and achieves Z").
- Business value can only be verified across multiple screens, APIs, or services.
- Integration tests verify individual links, but "does it work end-to-end including UI rendering?"
  is also in question.

**Minimum Perspectives for Lightweight Design**:
- **Primary scenarios (happy paths)**: 1–3 representative end-to-end success flows written as
  preconditions → sequence of actions → checkpoints at each step → final outcome.
- **Representative failure flows**: 1–2 business-critical branches such as invalid user input,
  missing permissions, or out-of-stock mid-flow.
- **Data setup and teardown**: Master data and account state required at start, and state left
  behind at completion.
- **Verification layers**: Specify where outcomes are verified — UI display, API responses, final DB
  state, sent emails, etc.
- Identify a **smoke test candidate** (one minimal flow to run after every deployment).

**Example**:
- Scenario E2E-01 "New user purchases an item": Sign up → log in → search product → add to cart →
  pay (test card) → order confirmation screen displays order ID → 1 entry in order history →
  confirmation email received.

---

## Performance & Load Testing

**Signals That It Is Needed**:
- Numeric targets exist for response time, throughput (RPS/TPS), concurrent connections, or batch
  processing time.
- "Handles peak traffic" or "processes N records within M minutes" is itself a requirement.
- SLAs or SLOs are defined.

**Minimum Perspectives for Lightweight Design**:
- **Target metrics**: Latency (p95 / p99 rather than averages), throughput, error rate, resource
  utilization (CPU, memory, connection pool usage).
- **Load patterns**: Baseline load, peak load, spike (sudden surge), soak (sustained load to detect
  memory leaks and resource exhaustion), stress (finding the breaking point).
- **Threshold criteria**: Always specify the triple of metric × target × load condition (e.g.,
  "maintain p95 latency < 300ms and error rate < 0.1% at 200 RPS").
- **Preconditions**: Production-scale data volume, warm vs. cold cache state, target environment
  specs.
- **Bottleneck candidates**: N+1 queries, external API calls, lock contention, GC pauses.

**Example**:
- PERF-01 "Search API peak load": 200 RPS for 10 minutes against production-scale DB (5M records);
  pass criteria = p95 < 300ms, p99 < 800ms, error rate < 0.1%, no DB connection exhaustion.

---

## Security Testing

**Signals That It Is Needed**:
- Requirements involve authentication, authorization, PII/sensitive data, or untrusted external
  input.
- Includes public endpoints, file uploads, payments, or administrative features.

**Minimum Perspectives for Lightweight Design**:
- **AuthN/AuthZ bypass**: Missing authorization checks (may overlap with integration testing's
  "AuthN/AuthZ Boundaries"), insecure direct object references (IDOR), privilege escalation.
- **Input sanitization**: SQL injection, command injection, cross-site scripting (XSS), path
  traversal, SSRF, XXE. Feed one representative payload per vector and verify escaping,
  parameterization, or rejection.
- **Sensitive data exposure**: No stack traces or SQL in error responses; no passwords, tokens, or
  card numbers in logs; no unnecessary internal fields in API responses.
- **Data in transit & at rest**: No plaintext transmission; encryption/hashing at rest (passwords
  hashed with a salted KDF).
- **Rate limiting & brute-force resistance**: Login attempt throttling, account lockout.
- **Dependencies**: Known vulnerable libraries (in the design document, noting "run SCA" is
  sufficient).

**Example**:
- SEC-01 "SQL injection in search parameter": Send `q=' OR '1'='1` → Expected: treated as literal
  search or returns 400; no DB error or stack trace leaked; does not return all records.
- SEC-02 "Accessing another user's order (IDOR)": Pass another user's `order_id` with own token →
  HTTP 403/404; zero bytes of the other user's data returned.

---

## Level Selection Cheat Sheet

| How the Requirement Is Phrased | Primary Level |
|---|---|
| "Calculate ...", "Determine ...", "Convert ..." | Unit |
| "Persist ...", "Integrate with ...", "Call ...", "On failure, ..." | Integration |
| "A user can do X to achieve Y", "End-to-end flow of ..." | E2E (+ lower layers via Unit/Integration) |
| "Within X ms", "X requests/sec", "X concurrent users" | Performance / Load |
| "Authentication", "Permissions", "Encryption", "PII", "External input" | Security (+ Integration AuthZ perspective) |
