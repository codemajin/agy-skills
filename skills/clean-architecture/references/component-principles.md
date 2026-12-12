# Component Principles

Source: *Clean Architecture* (2017), Chapters 12–14. A *component* is a unit of deployment (JAR, DLL, Go module/package, Rust crate, npm/PyPI package, etc.; also applies by analogy to modules inside a single repository).

## Cohesion: Which Classes Belong in the Same Component
| Principle | Summary | Corresponding SOLID |
|---|---|---|
| **REP** (Reuse/Release Equivalence) | The granule of reuse is the granule of release. Classes grouped together must be releasable together with a shared version and release notes | — |
| **CCP** (Common Closure) | Gather classes that change for the same reasons and at the same times; separate classes that change for different reasons | SRP |
| **CRP** (Common Reuse) | Do not force users of a component to depend on things they do not need; do not group classes that are not used together | ISP |

- Tension: REP and CCP tend to make components larger; CRP tends to make them smaller.
- **Early in development, prioritize CCP** (ease of development). As the system matures and others reuse components, shift weight toward REP and CRP. The right balance evolves over time.

## Coupling: Relationships Between Components

### ADP (Acyclic Dependencies Principle)
- Allow no cycles in the component dependency graph (keep it a DAG). A cycle collapses all participating components into one giant unit that cannot be built, released, or tested independently.
- How to break a cycle:
  1. **DIP**: Place an interface on the depended-upon side and invert the dependency so the implementation depends on the interface.
  2. **Extract a new component**: Move the classes both components depend on into a new shared component.
- Component structure cannot be designed strictly top-down on day one; it evolves with the system to preserve buildability and maintainability.

### SDP (Stable Dependencies Principle)
- Depend in the direction of stability. Never let a hard-to-change component (depended on by many) depend on a volatile component meant to change easily.
- **Instability `I = Fan-out / (Fan-in + Fan-out)`**
  - `Fan-in`: Number of external classes that depend on this component
  - `Fan-out`: Number of external classes this component depends on
  - `I = 0` is maximally stable (heavy responsibility, hard to change); `I = 1` is maximally unstable
- Rule: **`I(dependent) > I(dependency)`**. When violated, extract an interface via DIP to invert the arrow.

### SAP (Stable Abstractions Principle)
- A component should be as abstract as it is stable (so it remains extensible despite being hard to change). Unstable components may be concrete.
- **Abstractness `A = Na / Nc`** (`Na`: number of abstract classes/interfaces, `Nc`: total classes)
- SDP + SAP = DIP at the component level.

### The Main Sequence and Distance
- The line connecting `(I, A) = (0, 1)` and `(1, 0)` is the **Main Sequence**.
- **Distance `D = |A + I − 1|`** (range 0 to 1; 0 is ideal).
- **Zone of Pain near `(0, 0)`**: Stable and concrete—hard to change yet impossible to extend (e.g., DB schemas, concrete utility libraries). Harmless for truly unchanging types (like standard-library `String`), problematic for volatile code.
- **Zone of Uselessness near `(1, 1)`**: Abstract yet depended on by nothing—leftover unused abstractions.
- Usage: Identify components with high `D` and track their trend across releases.

## Computation Steps (During Reviews)
1. Aggregate imports by module/package to build the dependency graph (language tools: Go `go list -deps` / `goda`, Java `jdeps`, Python `pydeps` / `import-linter`, JS/TS `dependency-cruiser` / `madge`, Rust `cargo-modules`, .NET `NDepend`).
2. Detect cycles (ADP).
3. Compute `I` from Fan-in / Fan-out for each module and verify dependencies point from higher `I` to lower `I` (SDP).
4. Verify that stable modules (low `I`) are sufficiently abstract (SAP, compute `D`).
5. Cross-check against Clean Architecture circles: Entity and Use Case modules should have low `I`, while Adapter, Framework, and `main` modules should have high `I`.
