# Supply Chain and CI/CD

Related: OWASP A03:2025 Software Supply Chain Failures (new, #3), A08:2025 Software or Data Integrity Failures / CWE-1104, 829, 494, 1357 / NIST SSDF PS, PW.4 / SLSA

## Contents
1. Adding Dependencies
2. Lockfiles and Installation
3. Hardening GitHub Actions
4. Artifact Integrity
5. Containers

---

## 1. Adding Dependencies

### Why Care Is Required
- **LLMs hallucinate plausible-sounding package names.** A USENIX Security 2025 study of 576,000 code samples found that 19.7% of recommended packages did not exist. Because the same fabricated names recur, attackers pre-register them with malware (**slopsquatting**).
- In 2025, a self-propagating npm worm (Shai-Hulud, ~800 packages) published malicious versions from compromised legitimate maintainer accounts.

### Procedure
1. **Ask if it is truly needed.** Can the standard library, an existing dependency, or a few lines of code suffice? Adding one dependency means trusting its entire transitive dependency tree.
2. **Verify existence and identity** (never rely on memory alone):
   ```bash
   npm view <pkg> name version repository.url time.modified maintainers
   pip index versions <pkg>            # or pip download --no-deps <pkg> to confirm existence
   curl -s https://pypi.org/pypi/<pkg>/json | python3 -c 'import json,sys;d=json.load(sys.stdin)["info"];print(d["name"],d["version"],d["project_urls"])'
   cargo search <crate> --limit 1
   go list -m -versions <module>
   gem info <gem> --remote
   dotnet package search <pkg>
   ```
   In offline environments, ask the user to verify and explicitly mark the package as "unverified" in your response.
3. **Watch for lookalikes and impersonation**:
   - Typosquatting: `reqeusts`, `python-dateutil` vs `dateutil`, `colourama`, `crossenv`
   - Namespace differences: `@types/node` vs `types-node`, `@angular/core` vs `angular-core`
   - Cross-ecosystem reuse: assuming an npm package name means the same thing on PyPI
   - **Dependency confusion**: internal package names registered on public registries take precedence. Scope internal packages (`@company/`) and explicitly configure registry routing.
4. **Check package health**: last release date, maintainer count, download volume, active source repository, brand-new publication, presence of install scripts (`preinstall` / `postinstall`). Useful signals: OpenSSF Scorecard, deps.dev, Socket, Snyk Advisor.
5. **Check for known vulnerabilities**:
   | Ecosystem | Command |
   |---|---|
   | Cross-ecosystem | `osv-scanner scan -r .`, `trivy fs .`, `grype dir:.` |
   | npm / pnpm / yarn | `npm audit`, `pnpm audit`, `yarn npm audit` |
   | Python | `pip-audit`, `uv pip audit` (supported versions), `safety` |
   | Go | `govulncheck ./...` (filters to actually called code paths) |
   | Rust | `cargo audit`, `cargo deny check` |
   | Ruby | `bundle audit` |
   | Java | OWASP Dependency-Check, `mvn org.owasp:dependency-check-maven:check` |
   | .NET | `dotnet list package --vulnerable --include-transitive` |
   | PHP | `composer audit` |
6. Verify license compatibility.
7. **Add via the package manager CLI** (`npm install <pkg>`, `uv add <pkg>`, `cargo add <crate>`, `go get <module>@<version>`) rather than hand-editing manifests without updating the lockfile.

## 2. Lockfiles and Installation

- **Commit lockfiles**: `package-lock.json`, `pnpm-lock.yaml`, `yarn.lock`, `poetry.lock`, `uv.lock`, `Pipfile.lock`, `Cargo.lock` (for apps, and now recommended for libraries too), `go.sum`, `Gemfile.lock`, `composer.lock`, `packages.lock.json`.
- Never use `*`, `latest`, or unpinned URLs as version specifiers.
- Install strictly from lockfiles in CI: `npm ci`, `pnpm install --frozen-lockfile`, `yarn install --immutable`, `uv sync --frozen` (or `--locked`), `poetry install --sync`, `pip install --require-hashes -r requirements.txt`, `cargo build --locked`, `bundle install --frozen`.
- **Restrict install scripts**: `npm ci --ignore-scripts` (allowlist specific packages that need build steps). pnpm 10+ disables dependency lifecycle scripts by default and requires `onlyBuiltDependencies`.
- **Use a release cooldown**: Hijacked packages are often detected and removed within hours or days. Configure pnpm `minimumReleaseAge`, Renovate `minimumReleaseAge`, uv `exclude-newer`, or Dependabot `cooldown` to wait before adopting brand-new releases.
- Enable automated dependency updates (Dependabot / Renovate) gated by tests.
- Avoid unverified installation methods like `curl ... | sh` or `pip install git+https://...@main`. If unavoidable, pin to a commit hash and verify checksums.

## 3. Hardening GitHub Actions

In the March 2025 `tj-actions/changed-files` compromise (CVE-2025-30066), **existing version tags were repointed to a malicious commit**, dumping CI secrets to logs across many repositories.

```yaml
name: ci
on:
  pull_request:          # pull_request is safe for PRs from forks
permissions:
  contents: read         # minimal workflow-level default permissions
jobs:
  test:
    runs-on: ubuntu-latest
    permissions:
      contents: read     # grant only what each job needs
    steps:
      - uses: actions/checkout@11bd71901bbe5b1630ceea73d27597364c9af683 # v4.2.2
        with:
          persist-credentials: false
      - name: Greet
        env:
          TITLE: ${{ github.event.pull_request.title }}   # pass via env var first
        run: echo "PR title: $TITLE"                       # never interpolate ${{ }} directly in run:
```

- **Pin third-party actions to full 40-character commit SHAs**, with the version tag in a comment for readability. Keep them updated via Dependabot, Renovate, or `pinact`. Pinning official `actions/*` to SHAs is also recommended.
- **Declare minimal `permissions:` explicitly.** Set the repository's default `GITHUB_TOKEN` permission to read-only.
- **Prevent script injection**: Never interpolate `${{ github.event.issue.title }}`, `${{ github.event.pull_request.title }}`, `${{ github.event.pull_request.body }}`, `${{ github.event.comment.body }}`, `${{ github.head_ref }}`, `${{ github.event.pull_request.head.ref }}`, or `${{ github.event.commits[*].message }}` directly inside `run:` or `actions/github-script`'s `script:`. Pass them via `env:` and reference `"$VAR"`.
- **Be careful with `pull_request_target` and `workflow_run`.** They execute with the base repo's permissions and secrets. Checking out and building/testing fork PR code (`github.event.pull_request.head.sha`) inside them runs attacker code with access to secrets. Separate untrusted execution from secret-bearing jobs.
- Never use self-hosted runners on public repositories.
- Authenticate to cloud providers via **OIDC** (`permissions: id-token: write` + cloud auth action), not long-lived static keys.
- Protect deployment secrets with `environment` rules and required reviewers for production.
- Do not share `actions/cache` or artifacts across workflows of different trust levels (cache poisoning).
- Static analysis: **zizmor** (Actions security linter), `actionlint`, OpenSSF Scorecard.

The same principles apply to GitLab CI and other CI systems (pin images/includes, protected variables, no secrets in fork pipelines, least-privilege tokens).

## 4. Artifact Integrity

- Generate SBOMs (CycloneDX or SPDX via `syft`, `cdxgen`, `cargo cyclonedx`, `cyclonedx-npm`, etc.).
- Signing and provenance:
  - Sign containers and binaries with Sigstore / `cosign`
  - Use `npm publish --provenance`, PyPI Trusted Publishing + attestations, and `actions/attest-build-provenance`
  - Aim for SLSA Build L2–L3
- Publish packages using **Trusted Publishing (OIDC)** rather than long-lived tokens. Require phishing-resistant MFA (passkeys / security keys) on publishing accounts.
- Verify hashes or signatures on downloaded artifacts (binaries, scripts, models, datasets) before use.
- If building an auto-updater, verify update signatures and never fetch updates over plaintext HTTP.
- Untrusted deserialization also falls under A08 (→ `injection-and-input.md`).

## 5. Containers

```dockerfile
# Pin base images by digest
FROM python:3.13-slim@sha256:<digest> AS build
...
FROM gcr.io/distroless/python3-debian12@sha256:<digest>
COPY --from=build /app /app
USER 65532:65532          # do not run as root
```
- Pin base images by digest (`@sha256:`) and choose minimal images (distroless, slim, alpine, chainguard).
- **Do not run as root** (set `USER`).
- Never put secrets in `ENV`, `ARG`, or image layers. Use BuildKit `--mount=type=secret` if needed during build.
- Exclude `.env`, `.git`, and key files via `.dockerignore`.
- Use multi-stage builds so build tools are excluded from the final image.
- At runtime: never use `--privileged`; use `--cap-drop=ALL` and add back only required capabilities; use a read-only root filesystem; never mount `/var/run/docker.sock`.
- Kubernetes `securityContext`: `runAsNonRoot: true`, `allowPrivilegeEscalation: false`, `readOnlyRootFilesystem: true`, `capabilities: drop: ["ALL"]`.
- Scanning: Trivy, Grype, `hadolint` (Dockerfile linter), Checkov / `kube-linter` (manifests).
