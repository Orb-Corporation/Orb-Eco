# Orb Eco — Commercial Core Strategy

**Status:** Internal product strategy draft  
**Owner:** Orb Corporation  
**Product model:** Proprietary platform; free core access; paid products and optional services.

This document is a decision framework, not a claim that payments, subscriptions, advertising, hosting, or app integrations are already operational.

## 1. Commercial thesis

Orb Eco should become the distribution and account layer through which people discover, launch, manage, and eventually buy useful software.

The platform itself should remain easy to enter. Revenue should come from value delivered on top of the free foundation—not from blocking basic navigation, identity, or access to a user's own data.

The commercial loop is:

1. A user arrives for a concrete application or workflow.
2. Eco helps them discover and use it with minimal setup.
3. The user returns because their workspace, identity, and connected tools save time.
4. A paid product or optional service solves a problem valuable enough to justify payment.
5. Orb earns from Orb-owned products first, then from approved third-party products when the marketplace is mature.

## 2. Revenue streams, in priority order

### A. Paid Marketplace products — primary long-term revenue

Sell useful applications, extensions, templates, and premium capabilities through the Store.

- Start with Orb-owned products. This avoids launching an empty two-sided marketplace.
- Each paid listing must state exactly what is included, supported platforms, update policy, publisher, and refund/support route.
- The Store must distinguish free, one-time purchase, and recurring subscription products.
- A purchase must create a durable entitlement tied to Eco ID; uninstalling an app must not erase ownership.
- Third-party seller submissions remain disabled until seller verification, review, payment settlement, refund handling, and abuse processes exist.
- Never imply that a catalog link is a purchase or that an external app is installed by Eco.

### B. Optional paid Eco services — later revenue

Potential services include secure sync, hosted storage, team workspaces, managed deployment, and priority support.

Do not sell these until the service exists, has measurable limits, and has operational monitoring, backup/restore, support, and a clear data-retention policy. BYOI configuration is not hosting.

### C. Advertising — secondary revenue

Ads must not undermine trust or make the free workspace unusable.

- When AdGuard is not detected, standard clearly identified ads may be shown.
- When AdGuard is detected, show promotions for Orb products instead of attempting to bypass or defeat the blocker.
- Do not disguise ads as recommendations, system notices, or security warnings.
- Do not create fake ad placeholders or fabricate impressions.
- Do not sell personal data or use sensitive account data for ad targeting.
- Provide a clear way to distinguish sponsored placement from organic ranking.

## 3. What must be built before taking money

The current repository has catalog browsing, reviews, submissions, and workspace state. It does **not** yet have payment processing, orders, licenses, seller payouts, subscription management, or purchase entitlements.

Build these in this order:

1. **Commercial catalog contract:** product type, price/currency, billing interval, tax display policy, availability, support policy, and publisher identity.
2. **Entitlement service:** authoritative server-side record of what an Eco ID owns or may use. UI visibility is not authorization.
3. **Order ledger:** immutable order events and idempotent payment references; never store raw card details.
4. **Payment adapter:** provider-neutral interface, signed webhook verification, idempotency, replay protection, and reconciliation.
5. **Access enforcement:** paid features check entitlements on the server for every protected operation.
6. **Customer operations:** receipts, cancellation, refunds, chargebacks, support, and account deletion/data export.
7. **Seller operations:** only after the first-party flow works—publisher verification, moderation, revenue share, payout reconciliation, tax documentation, and dispute handling.

Do not implement a fake checkout or mark a purchase successful from a browser callback. A verified provider event or server-side provider confirmation must be the source of truth.

## 4. Pricing strategy

Do not invent a universal price before observing demand.

For each product, test:
- the problem's frequency and cost to the user;
- the value of the paid capability compared with the free alternative;
- one-time purchase versus recurring value;
- support and maintenance cost;
- refund and conversion rates.

Keep the base platform free. Charge for discrete products and genuinely recurring services. Avoid charging a subscription for a feature that has no ongoing operating cost or continuing value.

## 5. First commercial launch: narrow, not broad

Do not launch as a giant empty app store.

The first release should have:
- one clearly useful Orb-owned paid product;
- a small number of polished free products that make the ecosystem useful;
- transparent product pages and support links;
- a working entitlement and refund path;
- no third-party seller payouts yet.

OrbOffice is currently cataloged as an external application. Eco only links to its official release page; it does not install it, manage its license, or access its local documents. It is therefore not yet a native Eco Marketplace product.

## 6. Metrics that decide whether the business works

Track privacy-respecting aggregate metrics:

| Funnel stage | Metric | What it diagnoses |
|---|---|---|
| Discovery | Store visit → product detail rate | Whether catalog discovery works |
| Activation | New account → first useful action | Whether onboarding creates value |
| Retention | Weekly active users / returning users | Whether Eco earns repeat use |
| Purchase | Product detail → paid conversion | Whether value and price match |
| Quality | Refund rate, failed installs, support tickets | Whether products meet expectations |
| Economics | Gross margin per product/service | Whether revenue exceeds delivery and support cost |

Do not optimize downloads or signups as vanity metrics. Retention and paid conversion matter only when users are receiving real value.

## 7. Hard launch gates

Do not accept public payments until all are true:

- [ ] The repository and release process protect proprietary code and secrets.
- [ ] Privacy notice, terms, refund policy, support route, and data deletion process are published.
- [ ] Payment provider, merchant eligibility, tax, invoicing, and consumer-law obligations are reviewed for the actual operating country and legal entity.
- [ ] Entitlements are enforced server-side and tested against account switching and revoked purchases.
- [ ] Webhook signatures, replay protection, idempotency, and reconciliation are tested.
- [ ] Refunds and chargebacks revoke or adjust entitlements correctly without destroying unrelated account data.
- [ ] Backups and restore drills are operational.
- [ ] An independent security review has examined the payment and entitlement paths.

## 8. Immediate engineering priorities

1. Design and implement the entitlement domain before connecting a payment provider.
2. Keep payment-provider details behind an adapter; never couple business logic to one vendor's webhook format.
3. Add product lifecycle states: draft, review, published, suspended, retired.
4. Keep paid third-party submissions disabled until seller operations are real.
5. Inspect and resolve repository visibility before placing additional proprietary implementation details in a public repository.

## 9. Current repository risk

The README identifies Orb Eco as proprietary, but also states that the GitHub repository is public. A public repository makes committed source code publicly viewable; a proprietary license notice does not make it secret. Before adding commercially sensitive implementation, the owner should decide whether to make the repository private and review its history, forks, releases, and exposed secrets. This strategy change does not alter repository visibility.

---

**Decision principle:** Build the smallest complete paid transaction that users genuinely want. Do not build a large billing system around products that nobody has proven they want.
