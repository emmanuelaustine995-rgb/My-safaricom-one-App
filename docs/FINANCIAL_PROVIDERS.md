# Financial provider directory

The web prototype includes a browse-only directory of Kenyan financial providers to guide future integrations.

Current entries include:
- Mobile money: M-PESA, Airtel Money
- Banks: KCB, Equity, Co-operative Bank, NCBA, Absa, Stanbic, DTB, I&M, Family Bank
- Savings and credit: M-Shwari, KCB M-PESA, Fuliza
- Investments: Ziidi
- Business: Pochi la Biashara

The directory uses text monograms as temporary visual identifiers, not official brand artwork. Provider listings are not proof of a commercial relationship or API connection.

## Integration status

No listed provider is currently connected. Do not accept deposits, withdrawals, bank transfers, or merchant payments through these directory cards. A real integration requires:
1. An approved commercial/provider account and API credentials.
2. Sandbox implementation and end-to-end testing.
3. Server-side credential storage; never put secrets in browser JavaScript.
4. Verified, authenticated callbacks and idempotency.
5. Reconciliation, audit logging, limits, fraud controls, and independent security review.
6. Explicit user confirmation and clear transaction status handling.

The internal wallet transfer endpoint is a closed-loop demo ledger transfer between registered prototype accounts. It does not contact banks, M-PESA, or Airtel Money.
