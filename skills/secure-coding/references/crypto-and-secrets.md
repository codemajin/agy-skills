# Cryptography, Randomness, TLS, and Secrets

Related: OWASP A04:2025 Cryptographic Failures / CWE-327, 328, 330, 338, 295, 798, 321, 200 / ASVS V11, V12, V13, V14

## Contents
1. Core Cryptographic Principles
2. Primitives by Purpose
3. Randomness
4. Constant-Time Comparison
5. TLS
6. Post-Quantum Cryptography (PQC)
7. Secret Management
8. Data Protection

---

## 1. Core Cryptographic Principles

- **Never roll your own crypto algorithms or protocols.** Use high-level libraries: libsodium (PyNaCl, libsodium.js, sodiumoxide), Google Tink, Python `cryptography` (`Fernet`, `AESGCM`), Go `crypto/*` and `golang.org/x/crypto`, Node `crypto` / WebCrypto, .NET `System.Security.Cryptography`, Java JCA + Tink, Rust RustCrypto / ring / aws-lc-rs.
- "Encryption prevents tampering" is false. **Use AEAD** (provides confidentiality and integrity together).
- Never hardcode keys, IVs, nonces, or salts. Manage keys in a KMS or secret manager.
- Design for **crypto agility**: centralize algorithm names and parameters in config or a single module rather than scattering them. Store an algorithm/version identifier alongside ciphertexts and hashes.

## 2. Primitives by Purpose

| Purpose | Recommended | Avoid |
|---|---|---|
| Symmetric encryption | **AES-256-GCM**, ChaCha20-Poly1305, XChaCha20-Poly1305 (for random nonces), AES-GCM-SIV | ECB, unauthenticated CBC / CTR, DES, 3DES, RC4, Blowfish |
| Hashing (integrity / ID) | SHA-256 / 384 / 512, SHA-3, BLAKE2, BLAKE3 | MD5, SHA-1 (for security uses) |
| Message authentication | HMAC-SHA256 | `sha256(secret + message)` (vulnerable to length extension) |
| Passwords | Argon2id, scrypt, bcrypt, PBKDF2 (→ `auth-and-access-control.md`) | General-purpose hashes |
| Key derivation (from high-entropy key) | HKDF | Plain hash |
| Digital signatures | Ed25519, ECDSA P-256 (deterministic nonce), RSA-PSS (≥ 3072-bit) | RSA < 2048, DSA |
| Key exchange | X25519, ECDH P-256, moving toward hybrid X25519MLKEM768 | Static RSA key exchange, small DH groups |
| Public-key encryption | RSA-OAEP (SHA-256), HPKE | RSA PKCS#1 v1.5 encryption (Bleichenbacher attack) |

```python
# AES-GCM (Python cryptography)
import os
from cryptography.hazmat.primitives.ciphers.aead import AESGCM
key = AESGCM.generate_key(bit_length=256)    # store key in KMS / secret manager
aes = AESGCM(key)
nonce = os.urandom(12)                        # generate fresh nonce per encryption
ct = aes.encrypt(nonce, plaintext, associated_data)
stored = nonce + ct                           # nonce is not secret and can be stored with ciphertext
```
```javascript
// Node: use createCipheriv + GCM (never deprecated IV-less createCipher)
const iv = crypto.randomBytes(12);
const c = crypto.createCipheriv("aes-256-gcm", key, iv);
const ct = Buffer.concat([c.update(pt), c.final()]);
const tag = c.getAuthTag();                   // verify with setAuthTag on decryption
```
- **Never reuse a nonce with the same key in AES-GCM** (breaks both confidentiality and integrity). With random 96-bit nonces, rotate keys before ~2^32 encryptions, or use XChaCha20-Poly1305.
- In Java, `Cipher.getInstance("AES")` defaults to **ECB** on many providers — always specify the mode explicitly (`"AES/GCM/NoPadding"`).
- For tamper-evident cookies or tokens, use framework signing helpers (`itsdangerous`, Rails `MessageVerifier`, `cookie-signature`) or HMAC.

## 3. Randomness

Use a **CSPRNG** for tokens, session IDs, password reset links, API keys, nonces, keys, salts, invite codes, and OTPs.

| Language | Use | Avoid |
|---|---|---|
| Python | `secrets.token_urlsafe(32)`, `secrets.token_bytes`, `secrets.choice`, `os.urandom` | `random`, `uuid.uuid1` |
| JS / Node | `crypto.randomBytes`, `crypto.randomUUID()`, `crypto.getRandomValues`, `crypto.randomInt` | `Math.random`, `Date.now()`-based |
| Java / Kotlin | `SecureRandom` | `java.util.Random`, `Math.random`, `ThreadLocalRandom` |
| Go | `crypto/rand` (Go 1.24+ also has `rand.Text()`) | `math/rand`, `math/rand/v2` |
| C# | `RandomNumberGenerator.GetBytes` / `GetInt32` | `System.Random` |
| Ruby | `SecureRandom.urlsafe_base64` | `rand`, `Random.new` |
| PHP | `random_bytes`, `random_int` | `rand`, `mt_rand`, `uniqid`, `lcg_value` |
| Rust | `rand::rngs::OsRng`, `getrandom` | Fixed-seed `StdRng` |
| C | `getrandom(2)`, `arc4random_buf`, `BCryptGenRandom` | `rand`, `random`, `srand(time(NULL))` |

- Tokens should have at least 128 bits (16 bytes) of entropy.
- UUID v4 is acceptable as a secret token if backed by a CSPRNG. UUID v1 and v7 contain predictable components (timestamps) and must not be used as secrets.
- Avoid `% n` for bounded random integers (modulo bias); use `secrets.randbelow`, `crypto.randomInt`, or `random_int`.

## 4. Constant-Time Comparison

Use **constant-time comparison** when comparing secrets (MACs, tokens, API keys, password reset tokens, webhook signatures) to prevent timing attacks.

| Language | Function |
|---|---|
| Python | `hmac.compare_digest(a, b)` |
| Node | `crypto.timingSafeEqual(a, b)` (throws if lengths differ — check lengths first or hash both values before comparing) |
| Go | `subtle.ConstantTimeCompare(a, b) == 1`, `hmac.Equal` |
| Java | `MessageDigest.isEqual(a, b)` |
| C# | `CryptographicOperations.FixedTimeEquals` |
| Ruby | `ActiveSupport::SecurityUtils.secure_compare`, `Rack::Utils.secure_compare` |
| PHP | `hash_equals($known, $user)` |
| Rust | `subtle::ConstantTimeEq`, `constant_time_eq` |

When verifying webhook signatures, compute the HMAC over the raw request body bytes (before JSON parsing), and verify the timestamp to prevent replay attacks.

## 5. TLS

- Require TLS 1.2+ (prefer TLS 1.3). Never transmit credentials or personal data over plaintext HTTP.
- **Never disable certificate verification.** The following are classic "just make it work" incidents (→ see SKILL.md's Protocol for Disabling Security Mechanisms):
  - Python: `requests.get(url, verify=False)`, `ssl._create_unverified_context()`, `ssl.CERT_NONE`, `check_hostname = False`, `httpx.Client(verify=False)`, `urllib3.disable_warnings()`
  - Node: `rejectUnauthorized: false`, `NODE_TLS_REJECT_UNAUTHORIZED=0`
  - Go: `tls.Config{InsecureSkipVerify: true}`
  - Java: trust-all `X509TrustManager`, always-true `HostnameVerifier`, `NoopHostnameVerifier`
  - .NET: `ServerCertificateCustomValidationCallback = (...) => true`, `DangerousAcceptAnyServerCertificateValidator`
  - curl / wget: `-k`, `--insecure`, `--no-check-certificate`
  - Ruby: `OpenSSL::SSL::VERIFY_NONE`
  - PHP: `CURLOPT_SSL_VERIFYPEER => false`, `CURLOPT_SSL_VERIFYHOST => 0`
- **For internal CAs or self-signed certificates, trust the specific CA instead**:
  - Python `requests`: `verify="/path/to/ca.pem"` or `REQUESTS_CA_BUNDLE`
  - Node: `NODE_EXTRA_CA_CERTS=/path/to/ca.pem`, `ca: fs.readFileSync(...)`
  - Go: add to `x509.CertPool` and pass via `tls.Config{RootCAs: pool}`
  - Java: import into the truststore with `keytool -importcert`
  - General: `SSL_CERT_FILE`, OS trust store (`update-ca-certificates`)
- Enable HSTS (→ `web-frontend.md`).
- For server TLS config, target Mozilla SSL Configuration Generator "Intermediate" or stricter.

## 6. Post-Quantum Cryptography (PQC)

- NIST finalized FIPS 203 (ML-KEM), FIPS 204 (ML-DSA), and FIPS 205 (SLH-DSA) in August 2024, and selected HQC as an additional KEM in March 2025.
- NIST IR 8547 (draft) outlines deprecating 112-bit RSA/ECC (e.g., RSA-2048, P-256) by 2030 and disallowing RSA/ECC altogether by 2035.
- Hybrid TLS key exchange `X25519MLKEM768` is already supported in major browsers and libraries (OpenSSL 3.5, Go 1.24+, BoringSSL, rustls, etc.).
- Because of "harvest now, decrypt later" attacks, prioritize migrating **key exchange for long-lived confidential data** first.
- Practical steps in application code today: avoid handling raw RSA/ECDH directly, delegate to TLS and high-level libraries, keep algorithms configurable (crypto agility), and maintain visibility into where cryptographic primitives are used.

## 7. Secret Management

- **Never put secrets** (passwords, API keys, tokens, private keys, connection strings, signing keys) in: source code, config files, Dockerfiles (`ENV` and `ARG` persist in image history), `docker-compose.yml`, IaC (`.tf` files — also protect Terraform state), CI configs, test code, notebook outputs, logs, error messages, or **client-side code** (JS bundles, mobile apps, desktop apps can all be reverse-engineered).
- Load secrets at runtime from environment variables or a secret manager (AWS Secrets Manager / Parameter Store, GCP Secret Manager, Azure Key Vault, HashiCorp Vault, Doppler, 1Password, Kubernetes Secrets + External Secrets / Sealed Secrets).
- **Fail at startup if required secrets are missing.** Never fall back to a default value:
  ```python
  # BAD
  SECRET_KEY = os.environ.get("SECRET_KEY", "dev-secret-key")
  # GOOD
  SECRET_KEY = os.environ["SECRET_KEY"]      # raises KeyError on startup if unset
  ```
- For examples, put empty values (`API_KEY=`) or obvious placeholders (`<your-api-key>`) in `.env.example`, and add `.env` to `.gitignore`.
- Frontend build-time variables (`NEXT_PUBLIC_*`, `VITE_*`, `REACT_APP_*`, `EXPO_PUBLIC_*`, `NUXT_PUBLIC_*`) are **public** — never store secrets in them. Call third-party APIs requiring secret keys from the server (BFF, API Route, Server Action).
- **If a secret is committed, scrubbing git history is not enough — rotate it immediately** (revoke and reissue). Assume secrets pushed to public repos are scraped within minutes.
- Detection: use `gitleaks`, `trufflehog`, `detect-secrets`, and GitHub Secret Scanning + Push Protection in pre-commit and CI.
- Eliminate long-lived credentials: use OIDC federation from CI to cloud providers (GitHub Actions → AWS / GCP / Azure), workload identities, IAM roles, and short-lived tokens.
- Redact secrets from logs, exception messages, and traces (→ `errors-logging-resources.md`).

## 8. Data Protection

- Minimize personal data collection and enforce retention limits.
- Encrypt sensitive data at rest (disk/DB encryption plus field-level encryption where needed, with keys in KMS).
- Never put sensitive data in URL query parameters (logged in access logs, `Referer`, and browser history).
- Add `Cache-Control: no-store` to sensitive responses.
- Never return unnecessary fields in API or error responses (→ DTOs in `auth-and-access-control.md`).
- Never copy production personal data into test or staging environments.
- Secrets in memory: wipe after use where supported (`explicit_bzero` / `SecureZeroMemory` in C/C++, `zeroize` in Rust), noting that garbage-collected languages cannot guarantee complete erasure.
