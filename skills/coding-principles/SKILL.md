---
name: coding-principles
description: >
  Guides code design, implementation, refactoring, and review using SOLID (SRP, OCP, LSP, ISP, DIP),
  YAGNI, KISS, DRY, and CQS, including explicit priority rules for resolving trade-offs when principles
  conflict (e.g., OCP vs. YAGNI, DRY vs. SRP). Use when designing classes or modules, splitting
  responsibilities, deciding whether to introduce abstractions or interfaces, evaluating code
  duplication, organizing dependencies, or reviewing code in Python, Go, Rust, C, C++, C#, Java, or Ruby.
---

# coding-principles

A practical decision framework for applying software design heuristics (SOLID / YAGNI / KISS / DRY / CQS) when writing, refactoring, and reviewing code.

## Core Stance

These principles are not rules that must all be satisfied 100% simultaneously. In practice, they conflict constantly. For example:

- Pursuing OCP (open for extension) adds abstractions and interfaces, which conflicts with YAGNI and KISS (build only what is needed now, keep it simple).
- Applying DRY (eliminate duplication) mechanically can merge unrelated code that merely looks similar into one abstraction, breaking SRP (one reason to change).

Accordingly, this skill focuses less on defining each principle and more on **which principle takes precedence when they conflict**. Principles are means to an end—keeping code easy to change, hard to break, and easy to read. Never lose sight of that goal by pitting principles against one another.

## Priority Framework

When unsure how to write or refactor code, work through these tiers in order. Higher tiers take precedence over lower tiers.

### Tier 1: KISS / YAGNI — Simplicity is the default; justify complexity with real demand

Always start with the simplest implementation that satisfies the concrete requirements you have today. Abstractions, extension points, and generalization all carry real costs: more cognitive load for readers, more indirection to trace, and more paths to test.

That cost is justified only by the fact that you already know it is needed—never by speculation about what might happen in the future. Do not introduce preemptive abstractions for requirements that do not exist yet.

### Tier 2: DRY — Eliminate only "true duplication"

When you spot duplication, distinguish between **true duplication** (the same knowledge or business rule with the same reason to change) and **accidental duplication** (code that happens to look similar today, but has different reasons to change and will evolve in different directions).

Consolidate true duplication. Leaving it split invites bugs where one copy is updated and the other is forgotten.

Conversely, forcing accidental duplication into a shared function or class leads to shared code riddled with `if` branches and flags once one caller needs different behavior, destroying SRP. In that case, **leaving duplicated code is safer than introducing the wrong abstraction**. When in doubt, wait until a third occurrence appears (the Rule of Three) before consolidating.

### Tier 3: SRP — The structuring principle once you know what to build

Once simplicity and duplication are settled, use SRP to decide how to split code. Separate responsibilities by asking: *"Does this class, function, or module have only one reason to change?"*

When a unit has multiple responsibilities, changing it for one reason risks breaking unrelated behavior. On the other hand, over-splitting so that tracing a single flow requires jumping across many files violates KISS. Judge by the **number of reasons to change**, not merely by line count.

### Tier 4: OCP / LSP / ISP / DIP — Abstraction and extensibility, applied only when concrete demand arises

These four principles govern how to design extensibility and flexibility. They sit below Tier 1 (YAGNI/KISS) because applying them prematurely causes over-engineering. Apply them only when the following concrete signals appear:

- **OCP**: When a second implementation sharing the same interface is already needed (or explicitly requested), introduce an extension point (abstract class, interface, pluggable function, etc.) instead of adding more `if`/`switch` branches to existing code.
- **ISP**: When callers are actually forced to implement or depend on methods they do not use, split the interface by consumer.
- **DIP**: When a concrete need arises—such as swapping in a mock for testing or supporting multiple real implementations—make high-level modules depend on abstractions rather than concrete implementations.

**LSP is different in nature.** LSP is not an optional choice about whether to extend; it is a **correctness constraint that you must obey once you choose inheritance or subtyping**. Deciding whether to use inheritance follows YAGNI/KISS, but once an inheritance relationship exists, subtypes must never strengthen preconditions, weaken postconditions, or throw unexpected exception types. An LSP violation is not "code that might hurt later"—it is **code that is already broken**.

### Tier 5: CQS — Apply almost unconditionally at the method level

Command-Query Separation leaves much less room for design debate than the other principles. *"If a method changes state, it returns nothing; if it returns a value, it does not change state"* is an almost unconditional hygiene rule so readers can tell from a method's name and signature whether it has side effects.

However, do not dogmatically eliminate well-established idiomatic exceptions. Patterns like `stack.pop()` (returns a value while mutating state), fluent builders (return `self` while mutating internal state), and thread-safe counter `incrementAndGet` are widely accepted conventions. Treat CQS pragmatically: ask whether an exception is genuinely intuitive to the reader.

## Conflict Resolution Quick Reference

| Conflict | Which Takes Precedence | Why |
|---|---|---|
| YAGNI vs. OCP | YAGNI (implement only what is needed now; add extension points when a second implementation is needed) | Unused extensibility is dead weight that only harms readability |
| DRY vs. SRP | SRP (do not merge accidental duplication) | The wrong abstraction makes change scarier than duplication |
| KISS vs. DIP/ISP | KISS (do not add an abstraction layer until testing or multiple implementations concretely require it) | Every layer of indirection increases tracing cost for readers |
| Whether to inherit vs. LSP | Use YAGNI/KISS to decide whether to inherit; once you inherit, LSP is mandatory | LSP is not optional—it is a precondition for sound inheritance |
| CQS vs. established idioms | Allow widely established idioms (e.g., `pop()`), but avoid introducing new command/query mixtures in custom code | Matching reader expectations matters most |

## Coding Checklist

When writing, refactoring, or reviewing code, ask these questions in order:

1. Is this the simplest implementation that satisfies the concrete requirements we have today? (YAGNI/KISS)
2. Is this apparent duplication truly the same knowledge with the same reason to change, or is it merely accidental similarity? (DRY)
3. Does this class, function, or module have a single, clear reason to change? (SRP)
4. If adding an abstraction, extension point, interface split, or dependency injection, is it driven by a concrete need that has already occurred (a second implementation, test substitution, or consumer friction)? (OCP/ISP/DIP)
5. Wherever inheritance or subtyping is used, do all subtypes honor the base type's contract (preconditions, postconditions, exceptions)? (LSP)
6. Does each method either mutate state or return a value—and if it does both, is it a widely established idiom? (CQS)

## Language-Specific Guidance

SOLID principles—especially LSP and OCP—express differently in class-based OOP languages versus non-inheritance languages. Consult the relevant reference for your target language:

- Class-based OOP languages with inheritance and interfaces (Python, Java, C#, Ruby, C++) → [references/oop-languages.md](references/oop-languages.md)
- Languages without class-based inheritance (Go, Rust, C) → [references/systems-languages.md](references/systems-languages.md)
