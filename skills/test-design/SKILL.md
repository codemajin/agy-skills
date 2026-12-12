---
name: test-design
description: >
  Designs software tests (test case design and perspective enumeration) in a language- and framework-agnostic
  manner from source code or natural-language requirements. Use when asked to list test cases, organize unit
  or integration test perspectives, apply boundary value analysis or equivalence partitioning, or write a test
  design document or perspective matrix—and proactively whenever planning how to test or checking coverage gaps.
  Determines required test levels (unit, integration, or both), explicitly marks inapplicable perspectives as
  "Not Applicable + reason", and outputs a Markdown test design document (level selection, perspective matrix,
  test case table with inputs/expected outputs, and coverage strategy) rather than test code. When asked to
  implement tests, design them with this skill first before coding.
---

# test-design

A skill for creating a **test design document** (test perspective enumeration and test case list)
from source code or software requirements. It does not write language- or framework-specific test
code; instead, it organizes "what to verify, with what inputs, and what constitutes correct behavior"
as a language-agnostic design.

## Position of This Skill

### Design Only — Do Not Write Test Code

The output is a Markdown test design document. Translating it into `pytest` or JUnit code is a
downstream step and outside the scope of this skill. There are two reasons for this separation:
first, test design (which perspectives and cases are needed) and implementation (how to express them
in a specific framework) are distinct concerns, and finalizing the design first makes reviews easier
and exposes gaps earlier. Second, keeping the design language-agnostic ensures consistent quality
standards regardless of the target language or stack.

Even when the user asks you to "write tests" (including implementation), **create the test design
document with this skill first**, then proceed to implementation using that document as the
foundation.

### Automatically Determine Test Levels

Do not ask the user whether unit tests, integration tests, or both are needed — determine this from
the nature of the code or requirements (criteria are defined below). Always document the rationale
for each determination in the design document so readers can validate the judgment.

### Do Not Mechanically Apply Every Perspective

This skill covers many test perspectives (equivalence partitioning, boundary value analysis, state
transitions, idempotency, etc.), and some will inevitably not apply to a given target. State
transition testing is unnecessary for a stateless pure function, and retry perspectives are
unnecessary for logic with no external communication.

Rather than silently omitting inapplicable perspectives, record them in the design document as
**"× (Not Applicable) + reason"**. This distinguishes "forgot to consider" from "intentionally
excluded" during review and ensures accountability in the test design.

## Workflow

### Step 1: Understand the Input

Identify whether the input is source code, a requirements description (natural-language
specification), or both.

- **When source code is provided**: Read the target function, method, class, or module, and catalog
  its control flow (branches, loops, early returns, exception throw sites), external dependencies
  (DB, network, filesystem, system clock, RNG, other module calls), and side effects (field
  mutations, persistence, logging).
- **When only requirements are provided**: Extract inputs, outputs, preconditions, postconditions,
  error conditions, and numeric thresholds (expiration periods, retry limits, size limits, etc.) from
  the specification.
- Do not silently decide ambiguous specification points — explicitly document them under
  **"Assumptions & Preconditions"** in the design document, and add them to **"Open Questions"**
  where appropriate.

### Step 2: Determine Test Levels

Following the "Test Level Criteria" below, determine **whether each level is required and why** for
Unit, Integration, and Other levels. It is common for a single target to span multiple levels (e.g.,
pure calculation logic = Unit; an API using that logic = Integration). Create a separate section in
the design document for each applicable level.

### Step 3: Select Perspectives (Perspective Matrix)

Read the perspective catalog for each applicable test level:

- For unit test design: `references/unit-test.md`
- For integration test design: `references/integration-test.md`
- When E2E, performance/load, or security tests appear relevant: `references/other-levels.md`

For each perspective in the catalog, decide whether it **applies (○) or does not apply (×)** to this
target, and build a **Perspective Matrix** (Perspective | Applicable | Reason). Always provide a
concrete reason for every × (e.g., "Stateless pure function", "No external communication").

### Step 4: Derive Test Cases

For every perspective marked ○, derive concrete test cases. Present each case in a 5-column table:

| Column | Content |
|---|---|
| ID | Level prefix + sequence number, e.g., `UT-01` / `IT-01` |
| Summary / Purpose | One line stating *what* this case verifies and *why* |
| Input Design | Concrete items from "Items to Include in Input Design" below, as needed for this case |
| Expected Output | Concrete values and observable behaviors from "Items to Include in Expected Output" below |
| Perspective / Coverage | Which perspective it comes from, and which branch/boundary it covers (e.g., `Boundary value / C1: lower-bound branch true`) |

### Step 5: Assemble and Save the Output Document

Assemble the Markdown following the **Output Template** below and save it to a file:

- When the input includes a source code file: save in the same directory as
  `<target_name>_test_design.md` (e.g., `shipping_fee_test_design.md`).
- When the input is requirements only: save in the current directory as
  `test_design_<slug>.md` (e.g., `test_design_password_reset.md`).
- If the user specifies a destination path or filename, follow their instruction.

Report the saved file path and a brief summary (determined test levels with rationale, total case
count, and any open questions) in chat.

### Step 6: Self-Review

Before saving, run through the **Self-Review Checklist** below to catch gaps. Pay particular
attention to: "Does every × in the perspective matrix have a reason?", "For code inputs, does every
branch have both true and false cases?", and "Are expected outputs concrete?"

## Test Level Criteria

### Unit Tests

- The target is a single module (function, method, or class) that **has no external I/O (DB,
  network, filesystem, system clock, RNG, other services)** or whose dependencies can be **easily
  replaced with test doubles**.
- Primary focus: decision logic, calculations, data transformations, state transitions, and
  validation.
- Can verify "given input X, output (return value, exception, state change) is Y" at the smallest
  unit.

### Integration Tests

- Verifies **interactions across multiple modules or external systems**, including real
  communication, transactions, concurrency, and persistence.
- Targets risks hidden by mocking: specification interpretation mismatches (interface
  incompatibilities), poor resilience to communication failures (timeouts, 5xx, retries, fallbacks),
  and data corruption under concurrent execution (race conditions, deadlocks, idempotency).
- Rule of thumb: if the target is a repository, client, service, controller, handler, or similar
  component that calls other components or external endpoints, integration tests are needed.

### Other Levels (Lightweight Design Only When Applicable)

- **E2E**: An end-to-end user or caller business workflow is central to the specification, requiring
  verification across screens, CLI commands, or multiple APIs.
- **Performance / Load**: Response time, throughput, resource usage, or concurrency thresholds are
  explicitly specified; "being fast" or "handling the load" is itself a requirement.
- **Security**: Authentication, authorization, input sanitization, or handling of sensitive data is
  part of the requirements.

When any of these apply, limit the design to the "minimum perspectives for lightweight design" in
`references/other-levels.md` and list candidate scenarios and focus points (do not produce a full
test design for these levels).

### Multiple Applicable Levels

A single target frequently requires both unit and integration tests. Create sections for both and
divide responsibilities clearly (e.g., "pure logic in unit tests, external integration in
integration tests").

## Items to Include in Input Design

In each test case's "Input Design", specify everything concrete needed to reproduce the case:

- **Arguments / Received Values**: Function arguments, request payloads. Use actual representative
  values (e.g., `n=0`, `""`, `price=999.995`).
- **Pre-existing State**: Instance field values, DB records, file contents, cache state.
- **Environment Variables / Configuration**: Feature flags, threshold settings, connection targets.
- **External Factors (affecting determinism)**: Pinned system clock, RNG seed, timezone, locale,
  character encoding.
- **Test Doubles**: Which dependency is a stub / mock / spy / fake, and what response or behavior it
  provides (e.g., "Payment API stub returns 503 on call 1, 200 on call 2", "Clock pinned to
  `2026-01-01T00:00:00Z`").
- **API Parameters** (for integration/API targets): Path, query parameters, headers (including auth
  tokens), body, `Content-Type`.

### Items to Include in Expected Output

Write "Expected Output" as concrete, observable outcomes — never vague phrases like "works
correctly":

- **Return Value**: Exact value, type, and structure.
- **Exceptions / Errors**: Thrown exception type, message, error code, HTTP status code.
- **State Changes**: Updated field values, DB record additions/updates/deletions and contents, file
  changes.
- **External Calls**: Which dependency was called how many times and with what arguments (or
  verified not called).
- **Logs / Metrics**: Expected log level and keys, incremented counters.
- **Duration / Attempt Limits** (when applicable): Number of retries, wait time until timeout.

## Output Template

Always structure the design document as follows (omit sections for inapplicable test levels):

```markdown
# Test Design: <Target Name>

## Target & Preconditions

- Target: <function / class / module / API endpoint / requirement name>
- Input Source: <source code / requirements / both> (file paths or specification source)
- Assumptions & Preconditions: <assumptions made for ambiguous points; "None" if none>
- Out of Scope: <areas not covered by this design document>

## Test Level Determination

| Level | Required | Rationale |
|---|---|---|
| Unit Test | Yes / No | <why this was decided> |
| Integration Test | Yes / No | <why this was decided> |
| Other (E2E / Performance / Load / Security) | Lightweight / No | <applicable levels and reasons> |

## Unit Test Design

### Applicable / Inapplicable Perspectives

| Perspective | Applicable | Reason |
|---|---|---|
| Equivalence Partitioning | ○ | <how it applies to this target> |
| Boundary Value Analysis | ○ | <applicable boundaries> |
| Negative / Exception Testing | ○ | <applicable invalid inputs> |
| Decision Table | × | <e.g., single condition with no combinations> |
| State Transition Testing | × | <e.g., stateless function> |
| Loop Boundary | ○ / × | <presence of loops> |
| White-Box (C0/C1/C2) | ○ | <target coverage> |
| Test Double Selection | ○ / × | <presence of dependencies> |
| Determinism & Environment Dependence | ○ / × | <dependence on clock, RNG, locale, etc.> |
| Side Effects & Invariants | ○ / × | <presence of side effects> |

(Refer to `references/unit-test.md` for details on each perspective.)

### Test Case List

| ID | Summary / Purpose | Input Design | Expected Output | Perspective / Coverage |
|---|---|---|---|---|
| UT-01 | <purpose> | Args: ... / Pre-state: ... / Mock: ... | Return: ... / Exception: ... / Side effect: ... | <perspective> / <C1: which branch true/false> |

### Coverage Strategy

- C0 (Statement Coverage): <which group of cases executes all statements>
- C1 (Branch Coverage): <for each branch, which cases cover true and false, mapped by branch name>
- C2 / MC-DC (Condition Coverage): <for compound conditions, which atomic condition combinations are covered; "No compound conditions" if none>

## Integration Test Design

### Applicable / Inapplicable Perspectives

| Perspective | Applicable | Reason |
|---|---|---|
| Interface Consistency | ○ | <data exchanged with external/peer components> |
| Data Integrity | ○ | <encoding, conversion, or overflow risk areas> |
| Error Handling & Recovery (Retry / Fallback / Rollback) | ○ | <where dependency failures can occur> |
| Execution Order & Timing (Locking / Race / Idempotency) | ○ / × | <whether concurrency or retries exist> |
| Cross-System Boundary Values | ○ / × | <payload size or record count limits> |
| Combinatorial Testing (Pairwise / Orthogonal Array) | ○ / × | <presence of multi-factor parameters> |
| Contract & Schema Compatibility | ○ / × | <external API / message schemas> |
| Partial Failure & Circuit Breaker | ○ / × | <whether dependency degradation can occur> |
| Timeout Hierarchy | ○ / × | <presence of multi-hop calls> |
| AuthN / AuthZ Boundaries | ○ / × | <whether resources are protected> |
| Cache Consistency | ○ / × | <presence of a cache layer> |

(Refer to `references/integration-test.md` for details on each perspective.)

### Test Case List

| ID | Summary / Purpose | Input Design | Expected Output | Perspective |
|---|---|---|---|---|
| IT-01 | <purpose> | API params: ... / Initial DB state: ... / Stub response: ... / Timeout config: ... | HTTP status: ... / Persisted state: ... / Retry behavior: ... / Rollback: ... | <perspective> |

## Other Levels (When Applicable)

- E2E: <bulleted candidate end-to-end scenarios>
- Performance / Load: <target metrics (latency / throughput / concurrency) and threshold criteria>
- Security: <focus points (auth bypass, input sanitization, sensitive data exposure)>

## Open Questions

- <specification items requiring clarification; "None" if none>
```

## Self-Review Checklist

Verify each item in order before saving:

1. Does every test level determination include a rationale?
2. Does every "×" in the perspective matrix have a concrete reason?
3. (For code inputs) Does every branch (`if` / `switch` / ternary / early return / `catch`) have
   both true and false (taken and not-taken) cases, with C1 mapping filled in?
4. For every boundary, are both the On point (the boundary itself) and Off points (immediately
   before/after) covered?
5. Are exception and error paths (invalid input, null, empty, wrong type, external failure) covered?
6. Is every case's "Expected Output" written as concrete values or observable behaviors (not just
   "processed normally")?
7. Can each test case be reproduced solely from its "Input Design" (including stub responses and
   pinned values)?
8. (For integration tests) Was at least one of idempotency, concurrency, or timeout/retry considered?
9. Can every test case run independently (without depending on side effects from a previous case)?
10. Even when only requirements are given, do all numeric thresholds (expiration, retry count, size
    limits) have boundary value cases?

## Perspective Quick Reference

| Perspective | Primarily Used When | Not Needed When |
|---|---|---|
| Equivalence Partitioning | Inputs fall into value ranges or categories | Input is a single boolean, or only a few discrete values that can be exhaustively listed |
| Boundary Value Analysis | Numeric, date, or length thresholds exist | Threshold-free classification or mapping |
| Decision Table | Outcome depends on combinations of multiple conditions | Only a single condition exists |
| State Transition Testing | Object has a lifecycle or status | Stateless pure function independent per call |
| Loop Boundary | Variable-length iteration exists | No loops |
| Determinism & Environment Dependence | Depends on clock, RNG, locale, or encoding | Deterministic and environment-independent |
| Idempotency | Resends, retries, or duplicate deliveries can occur | One-shot synchronous call with no resend |
| Contract & Schema Compatibility | Integrates with external APIs or message queues | In-process function calls only |
| Retry / Fallback / Rollback | Has external dependencies that can fail | No external dependencies |
| Combinatorial (Pairwise / Orthogonal Array) | Many independent multi-factor parameters | Only 1–2 parameters |
