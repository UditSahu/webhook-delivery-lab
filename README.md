# Webhook Delivery Lab

A Python and SQLite lab for verifying the gap between accepting a webhook, queuing work and confirming a destination write. Useful when designing or reviewing a CRM, order or support integration. The destination is a second local SQLite database. The sample creates its databases inside a temporary directory and removes them on exit.

## Run the lab

Use Python 3.10 or later with the standard SQLite module.

```sh
python lab.py
python -B -m unittest -v
```

The only identifiers in the demo are fictional. Expected output:

```text
Rollback: missing
Intake: pending duplicate
Known failure before write: pending
Lost acknowledgement: awaiting_confirmation
After restart: delivered
Destination receipts: 1
No lookup available: manual_review
```

## What to review

1. Open the intake database and confirm that the inbox and pending task commit together. Repeat the reference and verify the task remains unique.
2. Compare the known failure before any destination write with a lost acknowledgement after a write. The first case returns to pending. The second requires a receipt lookup.
3. Run the recovery logic with lookup unavailable. The record moves to manual review and a subsequent delivery call holds that state.

The lab contains no HTTP endpoint, credentials or network calls. It uses one fictional source and demonstrates policy in a local process. For deployment, authenticate the provider, scope references by source, treat transport errors as ambiguous by default, and coordinate lookup with workers. Real destinations can be eventually consistent. Agree on a reliable query, a supported idempotency key or a manual escalation path before enabling retries.

## Companion material

The [durable webhook intake tutorial](https://www.adfasten.com/blog/webhook-intake-outbox) explains the transaction. Projects that need scoped connector or backend work can use the [AdFasten integration brief](https://www.adfasten.com/services#api-backend).

AdFasten maintains this example. The project is available under the [MIT License](LICENSE).
