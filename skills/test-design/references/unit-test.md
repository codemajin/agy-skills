# Unit Test Perspective Catalog

A catalog of test perspectives for verifying that an individual module (function, method, or class)
satisfies its specification in internal logic and input/output behavior at the smallest unit. Each
perspective is structured into **Purpose / Focus Points / Verification Approach / Input Design &
Expected Output Examples**.

During design, evaluate whether each perspective applies to the target code or requirements, and
record inapplicable perspectives in the `SKILL.md` perspective matrix as "× + reason".

## Contents

1. Equivalence Partitioning
2. Boundary Value Analysis
3. Negative / Exception Testing
4. Decision Table
5. State Transition Testing
6. Loop Boundary
7. Black-Box / White-Box
8. Code Coverage (C0 / C1 / C2 / MC-DC)
9. Test Double Selection (stub / mock / spy / fake)
10. Determinism & Environment Dependence (clock / RNG / locale / encoding / floating-point)
11. Side Effects & Invariants

---

## 1. Equivalence Partitioning

**Purpose**: Partition the input space into groups that produce the same result and follow the same
execution flow, then pick one representative value per group to cover the specification with fewer
test cases.

**Focus Points**:
- Valid equivalence classes: Input groups processed normally and yielding the same result category.
- Invalid equivalence classes: Input groups triggering validation or error handling. Split invalid
  classes by the *reason* they are invalid (out of range, wrong format, null, empty, etc.).
- Output equivalence classes: Also consider outputs (if results fall into "discount / no discount" or
  "shipping tier A / B / C", include at least one input producing each).

**Verification Approach**:
- List all classification conditions from the specification and assign an ID to each class.
- Choose one representative value per class and create one test case for it.
- When a single input matches multiple invalid classes simultaneously, add a separate case to verify
  which error takes precedence according to the specification.

**Input Design & Expected Output Examples**:
- Input design: `quantity=50` (valid equivalence class EQ-1: representative of standard quantity 1–99)
- Expected output: returns `unit_price * 50`, discount flag `false`
- Input design: `quantity=-3` (invalid equivalence class EQ-4: negative integer)
- Expected output: raises `ValueError("quantity must be positive")`, no persistence

---

## 2. Boundary Value Analysis

**Purpose**: Bugs cluster at boundaries. Target each branch boundary itself and its immediate
neighbors to catch `<` vs. `<=` mistakes and off-by-one errors.

**Focus Points**:
- For every branch condition (`<`, `<=`, `>`, `>=`, `==`), test the **On point** (exact boundary) and
  **Off points** (1 unit inside and outside the boundary).
- What "1 unit" means depends on the type: ±1 for integers, ±1 second or ±1 day for dates (matching
  specification granularity), or the smallest defined step for floating-point values.
- Domain extremes: min/max values, 0, empty (length 0), 1 item, max count.
- Overflow boundaries: near type maximums, sums that could overflow.

**Verification Approach**:
- For a range specification "1–100", use the 6-point baseline set: `0, 1, 2` and `99, 100, 101`.
- When multiple boundaries exist (lower and upper bounds), prepare On/Off points independently for
  each.
- In each boundary case's "Perspective / Coverage" column, specify which side of which branch is
  exercised (e.g., `Boundary value / C1: lower-bound check (n >= 1) false`).

**Input Design & Expected Output Examples**:
- Input design: `n=0` (Off point just outside lower On point)
- Expected output: raises `ValueError`, branch `n >= 1` evaluates false
- Input design: `n=1` (lower On point)
- Expected output: normal processing, returns `...`

---

## 3. Negative / Exception Testing

**Purpose**: Verify that invalid inputs and unexpected conditions return appropriate errors without
corrupting internal state or leaking resources.

**Focus Points**:
- Invalid argument values, `null` / `undefined` / `None` / `nil`, empty strings, empty arrays, empty
  maps.
- Type mismatches (e.g., string passed where number expected in dynamically typed languages),
  unexpected enum values.
- Excessive length or digit counts; embedded control characters, newlines, or delimiters.
- Resource cleanup after an exception (file descriptors, DB connections, locks, memory released via
  `finally` / `with` / `defer`).
- Exception type, message, and error code match the specification (providing enough information for
  callers to branch on).

**Verification Approach**:
- Start from a valid input and invalidate one field at a time, creating a case per invalid pattern.
- Include not only the exception type but also the message/code in expected outputs.
- Verify no resource leaks by asserting that the mock's `close()` / release method was called.

**Input Design & Expected Output Examples**:
- Input design: `path=None`, file reader mocked
- Expected output: raises `TypeError("path is required")`, `reader.open()` is not called
- Input design: mock reader raises an I/O exception mid-read
- Expected output: exception propagates to caller, `reader.close()` is called once (no leak)

---

## 4. Decision Table

**Purpose**: For logic whose outcome depends on combinations of multiple conditions, systematically
enumerate truth combinations to uncover missing cases or contradictions.

**Focus Points**:
- Place conditions (atomic propositions) as rows and combinations (rules) as columns.
- With *n* conditions there are theoretically 2^n combinations. Collapse impossible combinations and
  "don't care" conditions (where other conditions already determine the outcome) to get the
  effective rule set.
- Define the corresponding action (return value, exception, side effect) in one row per rule.
- Rules yielding the same action may be merged, except keep conditions tied to boundaries separate.

**Verification Approach**:
- Include the condition/action table in the design document and map one test case per rule.
- Express each test case's "Input Design" as concrete values that satisfy that rule's truth
  combination.
- If short-circuit evaluation of compound conditions (`A && B` skipping `B` when `A` is false)
  affects behavior, add a case for it.

**Input Design & Expected Output Examples**:
- Conditions: C1 = is member, C2 = purchase amount >= 5000, C3 = has coupon
- Rule R3 (C1=T, C2=T, C3=F): Input design `member=true, amount=6000, coupon=None`
- Expected output: 10% discount (member + high amount), no coupon discount added

---

## 5. State Transition Testing

**Purpose**: For objects with a lifecycle or status, verify that permitted transitions succeed and
forbidden transitions are rejected.

**Focus Points**:
- List all states, events (method calls) accepted in each state, and resulting target states.
- Valid transition paths: traverse at least one representative path from initial state to terminal
  state.
- Invalid transitions: calling an unsupported event in each state leaves the state unchanged and
  returns an appropriate error (e.g., an unpaid order cannot jump directly to `SHIPPED`).
- Guarded transitions: when the same event transitions differently depending on a guard condition,
  test both true and false guard outcomes.
- Self-transitions and idempotent operations (e.g., canceling an already-canceled order).
- All operations from terminal states are rejected.

**Verification Approach**:
- Include a state transition diagram or table (Current State × Event → Next State) in the design
  document.
- Group cases into "Valid Transitions", "Invalid Transitions", and "Guarded Transitions", ensuring
  every cell in the transition table is exercised (0-switch coverage).
- Record both the post-transition state and side effects (timestamps, notifications) in expected
  outputs.

**Input Design & Expected Output Examples**:
- Input design: pre-state = `CREATED` instance, event `ship()`
- Expected output: raises `IllegalStateError("cannot ship unpaid order")`, state remains `CREATED`
- Input design: pre-state = `PAID`, event `ship()`
- Expected output: state becomes `SHIPPED`, `shipped_at` set to current timestamp

---

## 6. Loop Boundary

**Purpose**: Exercise iterative logic at 0, 1, multiple, and maximum iterations to detect missing
initialization, termination bugs, and off-by-one errors.

**Focus Points**:
- 0 iterations (empty collection or initially false condition): return value when the loop body
  never runs.
- 1 iteration: verifies initial accumulator/aggregation values.
- Multiple iterations (representative *n*): verifies accumulation progresses properly.
- Upper limit (max iterations, last pagination page, full buffer) and limit + 1.
- Early exit via `break`, `continue`, or exception mid-loop: verifies resulting state.

**Verification Approach**:
- Vary input collection sizes across `0, 1, 2, max, max+1`.
- Specify aggregated results (sum, count, last element) as expected outputs.
- For interrupted loops, specify partial results or side effects up to the interruption point.

**Input Design & Expected Output Examples**:
- Input design: `items=[]`
- Expected output: returns `0` (initial sum), callback is not invoked
- Input design: `items=[a]` (1 item)
- Expected output: returns `price(a)`, callback invoked once

---

## 7. Black-Box / White-Box

**Purpose**: Combine both perspectives to achieve thorough coverage.

- **Black-Box**: Design cases from the specification and interface (inputs and expected outputs/side
  effects) without looking at internal implementation. Equivalence partitioning, boundary values,
  decision tables, and state transitions primarily use this view. It surfaces specification gaps and
  awkward interfaces.
- **White-Box**: Inspect source control flow, branches, and condition expressions to derive inputs
  that reach uncovered code or specific branches. Used to fill coverage gaps (next section).

**Focus Points**:
- Exhaust black-box cases first, then use white-box inspection to find unreached branches or
  statements — keeping spec-driven cases primary and code-driven cases supplementary.
- When white-box inspection reveals a branch not mentioned in the specification, note it under "Open
  Questions" (is it missing from the spec or dead code?).

**Example**:
- "UT-01 through UT-08 are specification-derived (equivalence/boundary). UT-09 is a code-derived
  case to cover `else if (config.legacyMode)`. Clarify the specification status of `legacyMode`."

---

## 8. Code Coverage (C0 / C1 / C2 / MC-DC)

**Purpose**: State explicitly how much of the code the test suite is designed to exercise. Use
coverage as a tool to find gaps, not as an end in itself.

**Focus Points**:
- **C0 (Statement Coverage)**: Every executable statement runs at least once.
- **C1 (Branch Coverage)**: Every decision (`if`, `switch`, ternary, loop condition, `catch`) takes
  both true and false outcomes at least once. Stronger than C0.
- **C2 (Condition Coverage)**: Every atomic condition in a compound expression `A && B || C` takes
  both true and false values.
- **MC-DC (Modified Condition/Decision Coverage)**: Includes combinations where each atomic
  condition independently flips the overall decision outcome. Used for safety-critical logic.

**Verification Approach**:
- In the design document's "Coverage Strategy" section, name each branch and map it to cases (e.g.,
  "True: UT-03, False: UT-04").
- Document C2 / MC-DC only when compound conditions exist; otherwise state "No compound conditions".
- Do not chase 100% blindly. Document unreachable branches with a reason (e.g., "Defensive code —
  excluded from C1").

**Example**:
- C1: Branch `amount >= THRESHOLD` — True: UT-05 / False: UT-06
- C2: `is_member && amount >= THRESHOLD` — all 4 combinations of `is_member` (T/F) ×
  `amount >= THRESHOLD` (T/F) covered by UT-05 through UT-08

---

## 9. Test Double Selection (stub / mock / spy / fake)

**Purpose**: Deliberately choose the right test double when replacing dependencies so tests verify
*behavior* rather than *implementation details*.

**Focus Points**:
- **stub**: Returns canned responses only. Used to supply inputs to the unit under test.
- **mock**: Pre-configured with call expectations; verifies how it was called.
- **spy**: Wraps a real object or stub and records call history (count, arguments) for post-hoc
  verification.
- **fake**: Lightweight working implementation (in-memory DB, in-memory queue).
- Prefer stub or fake when verifying state (return values, state changes) is sufficient. Reserve
  mocks that constrain call sequences for cases where the *side effect itself is the specification*
  (e.g., sending an email, charging a card).

**Verification Approach**:
- In each case's "Input Design", specify which dependency uses which double and what response or
  behavior it returns.
- In "Expected Output", specify the call count and arguments verified via mock or spy.

**Example**:
- Input design: Email gateway as spy. User repository as fake (in-memory) seeded with
  `{id: 1, email: "a@example.com"}`.
- Expected output: `gateway.send` called once with recipient `a@example.com` and subject
  `Password Reset`.

---

## 10. Determinism & Environment Dependence (clock / RNG / locale / encoding / floating-point)

**Purpose**: Pin non-deterministic factors so tests are repeatable, while verifying that environment
differences (timezone, locale, character encoding) do not break behavior.

**Focus Points**:
- **System clock**: Inject or pin the clock for logic using `now()`. Test expiration at "exact
  expiration", "1 second before", and "1 second after" with a pinned clock.
- **Randomness (RNG)**: Pin the seed or inject the random source. For generated tokens, verify
  properties (length, character set, uniqueness) rather than hardcoded values.
- **Timezone / Locale**: Run UTC-assuming logic under `Asia/Tokyo`; test date formatting/parsing and
  case conversion under locales like `tr_TR` (where uppercase `i` is dotted `İ`).
- **Character encoding / Multibyte**: Verify length calculation, truncation, and comparison with
  multibyte characters, combining marks, surrogate pairs (emoji), BOM, and Unicode normalization
  forms (NFC vs. NFD).
- **Floating-point**: Account for binary representation error (`0.1 + 0.2`), rounding modes, and
  epsilon-based comparison. Also check whether monetary amounts should use integers (minor currency
  units) or decimals.

**Verification Approach**:
- Specify pinned clock and RNG values in "Input Design" (e.g., clock = `2026-01-01T12:00:00Z`).
- Treat locale, timezone, and encoding as explicit test parameters.
- Express floating-point expected outputs with tolerance (e.g., "within 1e-9 of `0.3`").

**Example**:
- Input design: Clock pinned to `2026-01-01T00:15:00Z`, token issued at `00:00:00Z`, TTL = 15 min
- Expected output: `expired()` returns `true` (exact boundary, assuming spec says "expires after 15
  minutes")
- Input design: Display name `"👨‍👩‍👧"` (ZWJ emoji: 5 code points, 1 grapheme cluster), max length = 1
  grapheme
- Expected output: passes validation (when specification counts grapheme clusters)

---

## 11. Side Effects & Invariants

**Purpose**: Verify not only return values, but also that properties the target must *always* uphold
remain intact before and after every operation.

**Focus Points**:
- Examples of invariants: "balance is never negative", "total equals the sum of line items", "a
  sorted array remains sorted after mutation", "reference count >= 0".
- Complete side-effect enumeration: list every field or external state modified by the call (and
  explicitly note what must *not* change).
- Exception atomicity: when an operation throws midway, no partial changes remain (either rolled
  back or validated completely before mutating).
- Command-query separation: query methods that return values do not mutate state; command methods
  that mutate state do not return values (barring idiomatic exceptions).

**Verification Approach**:
- Structure cases as "operation → assert invariant". Where property-based testing is available, you
  may list "invariant holds under random inputs" as a candidate (state the property in the design
  document; leave implementation details to the downstream stage).
- Verify exception atomicity with cases like "batch insert containing one invalid item → 0 items
  persisted".

**Example**:
- Input design: Account with balance 100, call `withdraw(150)`
- Expected output: raises `InsufficientFundsError`, balance remains 100 (invariant `balance >= 0`
  preserved, no side effects)
- Input design: Batch create request of 3 items where item 2 is invalid
- Expected output: raises `ValidationError`, repository contains 0 saved records (atomicity)
