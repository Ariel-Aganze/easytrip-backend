# External integrations

Status of every outside service, what is needed to switch it on, and how it was
verified. Nothing here needs code changes to go live: set the environment
variables and set `NOTIFICATIONS_FORCE_CONSOLE=False`.

| Service | Status | Switch on with |
|---|---|---|
| **SMS – Africa's Talking** | Ready. Request format taken from the official SDK; tested with mocked HTTP. | `SMS_PROVIDER=africastalking`, `AT_USERNAME`, `AT_API_KEY`, optional `AT_SENDER_ID` |
| **Push – Firebase (FCM HTTP v1)** | Ready. Endpoint, body, OAuth scope and service-account JWT flow from Google's docs; tested with a real RS256 key and mocked HTTP. Unregistered device tokens are deactivated automatically. | `PUSH_PROVIDER=fcm`, `FCM_SERVICE_ACCOUNT` (path or JSON). Mobile app: add Firebase config + `firebase_messaging`, call `NotificationsRepository.registerDevice`. |
| **Email – any SMTP** | Ready. | `EMAIL_URL=smtp+tls://user:pass@host:587`, `DEFAULT_FROM_EMAIL` |
| **Payments – Onafriq** | **Provisional.** Interface, auth header, idempotency key, webhook signature check and status polling are in place, but paths and field names are guesses until Onafriq shares its API. | `PAYMENT_PROVIDER=onafriq`, `ONAFRIQ_BASE_URL`, `ONAFRIQ_API_KEY`, `ONAFRIQ_API_SECRET` |
| **WhatsApp** | Not started (generic HTTP placeholder). Meta's Cloud API needs pre-approved message templates. | — |

Local development keeps `NOTIFICATIONS_FORCE_CONSOLE=True`: every SMS / push /
WhatsApp is printed in the runserver console (that's where OTP codes appear).

## Payment safety nets (provider-independent)
- Webhooks are signature-checked and de-duplicated.
- Every collect/payout request carries `Idempotency-Key: <our reference>`.
- `reconcile_pending_payments` (every 10 min) asks the provider about payments
  with no webhook after `PAYMENT_STALE_MINUTES`; gives up after
  `PAYMENT_TIMEOUT_HOURS`. A webhook that arrives later still settles or refunds.
- `reconcile_payouts` (every 10 min) and `retry_failed_refunds` (every 15 min).
- `/admin/reconciliation/` checks the books balance.

## Questions to settle with Onafriq before go-live
1. Exact endpoints and fields for collection (USSD push), payout (B2C) and
   status query; sandbox base URL and test numbers per network.
2. Webhook: signature header name and algorithm, event payload, retry policy.
3. Do they honour an idempotency key? If not, how are duplicate requests detected?
4. Settlement model: can a collection be **split** at source (commission to
   EASYTRIP, operator share to the operator's wallet) — SRS §14 — or do we
   collect everything and pay operators out (what the code does today)?
5. Refunds: a dedicated reversal API, or a payout back to the payer?
6. Fees per network and who bears them; FX if a customer pays in another currency.
7. Settlement reports / statements API, to reconcile against our ledger.
