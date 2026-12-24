# Why two topics?

**smarty-document-provider** knows files, not claims. **smarty-claims** adds what it knows, the claim's status, and passes the message on:

```mermaid
flowchart LR
  D[document-provider] -- document-added --> C[claims]
  C -- document-modified --> I[integration]
```

What goes in:

```json
{
  "claimNumber": "CL-2026-112001",
  "documentType": "POLICE_REPORT",
  "fileName": "police-report.txt"
}
```

Where it is passed on, in `claims/DocumentsListener.kt`:

```kotlin
val claim = claims.findByClaimNumber(added.claimNumber)
if (claim == null) {
    log.warn("… unknown claim {}: ignored", …)
    return
}
```

- An unknown claim is **logged and dropped**, not retried
- `claims` stores nothing about the document

| Topic | From | To |
|---|---|---|
| `document-added` | document-provider | claims |
| `document-modified` | claims | integration |
