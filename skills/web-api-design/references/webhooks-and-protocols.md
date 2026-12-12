# Webhooks and Protocol Selection

## Contents
1. Sending Webhooks
2. Receiving Webhooks
3. Choosing Between REST, GraphQL, and gRPC

Default to the Standard Webhooks specification for webhook formats (unless you already have a published custom format).

## 1. Sending Webhooks

**Headers and Signatures**
```
webhook-id: msg_2KWPBgLlAfxdpx2AI54pPJ85f4W      # unique ID preserved across retries
webhook-timestamp: 1762335000                  # Unix seconds
webhook-signature: v1,K5oZfzN95Z9UVu1EsfQmfVNQhnkZ2pj9o9NDN/H/pI4=
```
- Signed content: `{webhook-id}.{webhook-timestamp}.{raw body}`.
- Symmetric keys: HMAC-SHA256, `v1,` + base64. Keys are 24–64 random bytes distributed as `whsec_` + base64.
- Asymmetric keys: Ed25519, `v1a,`. Preferred when feasible because receivers only need the public key.
- Issue a distinct secret per webhook endpoint. During key rotation, include multiple space-delimited signatures.

**Payload**
```json
{"type": "order.shipped", "timestamp": "2026-11-05T09:30:00Z", "data": {"id": "ord_123"}}
```
- Use dot-delimited `type` names. Keep payloads around 20 KB or smaller; link to large data instead.
- Thin (ID only; receiver fetches latest state via API) vs. full (entire object): thin is better for access control and freshness, and can later expand to full (going from full to thin is breaking).

**Delivery**
- Retry failures with exponential backoff + jitter over several days.
- Handling receiver responses: `2xx` = success; `3xx` = failure (do not follow redirects); `410` = disable endpoint; `429` / `502` / `504` = throttle delivery; honor `Retry-After`. Set timeouts to 15–30 seconds.
- **SSRF protection**: Because users register destination URLs, route outbound requests through a proxy that blocks private IPs, metadata endpoints (`169.254.169.254`, etc.), and `localhost`, and place delivery workers in an isolated network without access to internal services. Validate resolved IPs at *delivery* time, not just registration time (DNS rebinding).
- Enforce owner authorization on webhook registration endpoints so callers cannot register or view other users' endpoints.

## 2. Receiving Webhooks

1. Read the **raw request body** (parsing JSON and re-serializing will break signature verification).
2. Reject if `webhook-timestamp` is outside the allowed tolerance window (e.g., 5 minutes) to prevent replay attacks.
3. Compute the expected signature and compare against each entry in `webhook-signature` using **constant-time comparison**.
4. Persist `webhook-id` as an idempotency key; if already processed, return `2xx` and do nothing (senders retry, so assume duplicate deliveries).
5. Enqueue heavy processing and return `2xx` immediately to avoid sender timeouts.
6. For thin payloads, do not trust body fields—fetch the current state from the sender's API.

```python
import base64, hashlib, hmac, time

def verify(secret: str, msg_id: str, ts: str, body: bytes, sig_header: str, tolerance=300) -> bool:
    if abs(time.time() - int(ts)) > tolerance:
        return False
    key = base64.b64decode(secret.removeprefix("whsec_"))
    expected = base64.b64encode(
        hmac.new(key, f"{msg_id}.{ts}.".encode() + body, hashlib.sha256).digest()
    ).decode()
    for part in sig_header.split():
        version, _, sig = part.partition(",")
        if version == "v1" and hmac.compare_digest(sig, expected):
            return True
    return False
```
Key encoding conventions (such as stripping `whsec_` and base64-decoding) vary by provider—verify against the provider's documentation, and prefer official SDKs when available.

## 3. Choosing Between REST, GraphQL, and gRPC

| Option | Best Fit | Key Considerations |
|---|---|---|
| REST (HTTP + JSON + OpenAPI) | Public APIs, partner integrations, HTTP caching, heterogeneous client ecosystems | Default choice |
| GraphQL | BFFs where screens need different field sets, fetching many relations in one round-trip | Depth/cost limits, per-resolver authorization, disable introspection (`api-security.md` Section 6); harder to leverage HTTP caching |
| gRPC / Protobuf | Internal service-to-service communication, low latency, bidirectional streaming, strict typing | Browsers need gRPC-Web or similar; compatibility principles from `evolution.md` (Google AIP-180) still apply |
| SSE / WebSocket | Continuous server-to-client push notifications | Connection caps, token refresh; OpenAPI 3.2 supports describing SSE |

- When in doubt, choose REST. If selecting GraphQL or gRPC, document the specific problem it solves in the design doc.
- Detailed GraphQL and gRPC schema design is outside the scope of this skill; apply the security essentials in `api-security.md`.

## References
- Standard Webhooks: https://github.com/standard-webhooks/standard-webhooks/blob/main/spec/standard-webhooks.md
- OWASP API7:2023 SSRF: https://api-security.owasp.org/editions/2023/en/0xa7-server-side-request-forgery
- OWASP GraphQL Cheat Sheet: https://cheatsheetseries.owasp.org/cheatsheets/GraphQL_Cheat_Sheet.html
- Google AIP-121 (Resource-Oriented Design for RPC): https://google.aip.dev/121
