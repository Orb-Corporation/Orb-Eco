# Eco ID Entitlements and Commerce Ledger

**Status:** Architecture proposal — not a payment implementation  
**Scope:** First-party paid products only. Third-party sellers are explicitly out of scope.

## Objective

Create one server-authoritative answer to the question: "May this Eco ID use this product or capability?"

The browser must never be able to grant itself access by changing UI state, replaying a success redirect, or editing a local entitlement cache.

## Core invariants

1. An entitlement belongs to one Eco ID and one product/feature.
2. The database is authoritative; client state is a display cache only.
3. An entitlement is not created by a checkout redirect. It is created only after a verified payment-provider event or an explicitly audited administrative grant.
4. Every payment event is idempotent. Replaying the same provider event cannot duplicate an order or extend access twice.
5. Refunds, disputes, cancellations, and expiration change entitlement state through an auditable transition.
6. Uninstalling an app never deletes ownership.
7. A user cannot read or mutate another user's orders or entitlements.
8. Raw card data and payment credentials never enter Eco's database.
9. Provider secrets stay server-side. Webhook signatures are verified against the raw request body.
10. No third-party seller balances or payouts exist in this phase.

## Domain model

### Product

A purchasable item is not the same thing as an AppRow. A product may unlock an app, a feature, a content pack, or a time-bounded service.

Required fields:
- stable product ID;
- publisher (Orb Corporation in phase one);
- display name and description;
- lifecycle state: draft, published, suspended, retired;
- product kind: app, feature, content, service;
- price amount in integer minor units (never floating point);
- ISO 4217 currency code;
- billing mode: one_time or recurring;
- recurring interval only when billing mode is recurring;
- entitlement key and optional duration;
- support/refund policy reference.

Catalog metadata is public. Internal provider price IDs and fulfillment controls are not.

### Order

An order is the durable commercial record:
- opaque order ID;
- Eco user ID;
- product ID and immutable product/price snapshot;
- amount and currency;
- state: pending, paid, partially_refunded, refunded, disputed, failed;
- provider name and provider payment reference;
- created/updated timestamps.

Do not overwrite the original amount after a refund. Record refunds as separate ledger events.

### Provider event inbox

Store provider event ID, provider, received timestamp, signature verification result, processing status, and a digest of the raw body. Unique(provider, event_id) is mandatory.

The event inbox must be persisted before business processing. A retry can safely resume an unprocessed event. Never mark an event processed before its transaction commits.

### Entitlement

- opaque entitlement ID;
- Eco user ID;
- entitlement key;
- source order ID (nullable only for audited grants);
- state: active, expired, revoked;
- starts_at and ends_at;
- created_at and updated_at.

A unique active grant is not sufficient by itself for subscriptions: multiple purchases and renewals must be represented by immutable ledger events, then projected into the current entitlement state.

### Ledger event

Append-only events: payment_confirmed, entitlement_granted, renewal_confirmed, refund_recorded, dispute_opened, entitlement_revoked, entitlement_expired, admin_grant, admin_revoke.

Each event records actor/source, reference ID, timestamp, and minimal structured metadata. No event is silently edited or deleted.

## State transitions

| Current state | Event | Result |
|---|---|---|
| pending order | verified payment success | paid + grant/extend entitlement |
| pending order | provider failure | failed |
| paid order | partial refund | partially_refunded; apply product policy |
| paid/partially refunded | full refund | refunded; revoke or reduce entitlement |
| paid order | dispute opened | disputed; apply risk policy and flag for review |
| active entitlement | time reached ends_at | expired |
| active entitlement | confirmed full refund/admin revoke | revoked |

A redirect parameter, browser message, or client-submitted "payment succeeded" value is never a valid event.

## API boundary

Initial customer endpoints:
- GET /api/me/entitlements — current user's effective entitlements only.
- GET /api/me/orders — current user's order history only.
- GET /api/store/products — published products and public prices only.

Provider endpoints:
- POST /api/webhooks/{provider} — raw body, signature verification, event inbox, idempotent processing.
- No public endpoint accepts arbitrary entitlement grants.

Admin endpoints, if introduced, require a dedicated permission and audit record. Do not reuse a generic is_admin check as the only long-term authorization model.

## Authorization contract

Protected operations call a server-side helper such as `require_entitlement(user_id, entitlement_key)`.

- Check active state and time bounds in the database.
- Deny by default when no record exists or storage is unavailable.
- Do not trust an entitlement key supplied by an untrusted client without validating it against the protected operation.
- Cache only with explicit invalidation on refund, revoke, expiry, and account suspension.
- Ensure account switching cannot reuse another user's cached entitlement.

## Transaction and reliability design

For a verified provider event:
1. Verify signature over the exact raw body.
2. Validate provider event shape and supported event type.
3. Insert event inbox row under unique(provider, event_id).
4. If already present and processed, return success without repeating side effects.
5. Lock the relevant order/subscription rows.
6. Apply the order transition and append ledger event.
7. Project entitlement state.
8. Mark inbox event processed in the same database transaction.
9. Commit.
10. Return provider acknowledgement.

Use database uniqueness and row locks for concurrency. Do not rely on in-process locks. External email/notification work belongs in an outbox after commit.

## Security and abuse cases to test

- forged browser success redirect;
- invalid webhook signature;
- valid signature with malformed or unsupported payload;
- duplicate webhook delivery;
- concurrent duplicate delivery;
- event replay after refund;
- cross-account order/entitlement access;
- account switching in one browser;
- expired entitlement;
- refund after uninstall;
- provider timeout after payment capture;
- database failure during event processing;
- amount/currency mismatch against immutable order snapshot;
- provider event arriving out of order.

## Implementation sequence

1. Add product and entitlement domain models plus migrations.
2. Add customer read-only endpoints and cross-account tests.
3. Add entitlement enforcement helper and apply it to one real paid capability.
4. Add append-only order/ledger and provider event inbox.
5. Add one provider adapter in sandbox mode and webhook verification tests.
6. Add refund/reconciliation operations.
7. Only then enable public checkout.

## Explicit non-goals

- No fake checkout.
- No client-side purchase confirmation.
- No card storage.
- No seller onboarding, revenue sharing, or payouts.
- No recurring billing until cancellation, renewal, failed payment, grace period, and proration behavior are fully specified.
- No paid access gate on basic Eco ID, workspace navigation, or user-owned data.
