# TEF cost operations

## Closed alpha

Apply Alembic revision `0069_operations` through the normal deployment process. Run the API, worker and one Celery Beat scheduler against the same database. The migration seeds closed alpha, Stripe test mode and the 30-day review clock. Check **Accès et utilisateurs** before admitting students. Existing invitation flags, cohorts and codes are preserved. Review students without a previous invitation before rollout. In staging and production they need admission to use the platform during the invitation phases. Development and automated tests retain their local authentication exception.

Use these server settings for the closed alpha.

- Set `PAYMENT_PROVIDER=stripe`, `STRIPE_TEST_MODE_ONLY=true`, `BILLING_PRODUCTION_ENABLED=false` and `LEARNING_PAID_PACKAGES_ENABLED=true`. Configure a sandbox Stripe key and matching webhook signing secret. Supply `STRIPE_LEARNING_PRICE_IDS` as a JSON object keyed by `tef-essentiel`, `tef-intensif` and `tef-vip-examen` with the sandbox monthly EUR prices.
- Enable `AI_WRITING_ENABLED` and `AI_SPEAKING_ENABLED`. Supply `GEMINI_API_KEY` through secret management on the API and worker. A Stripe test transaction can lead to real Gemini charges. Keep the project dedicated to TEF.
- Verify the [Stripe sandbox](https://docs.stripe.com/testing) checkout and signed webhook for each paid plan before inviting users. Check the student balance before use, after correction and speech, at exhaustion and after renewal. The server uses the existing catalog entitlements. The forecast uses these baseline values.

| Plan | EUR per month | Oral minutes | Writing corrections |
| --- | ---: | ---: | ---: |
| Free | 0 | 3 once | 1 once, section A |
| Essentiel | 19 | 30 | 5 |
| Intensif | 39 | 90 | 20 |
| VIP Examen | 69 | 200 | 45 |

The headcounts of 10 for alpha and 25 for invitation beta are review points. A stage change requires an administrator. Stripe live mode becomes available in invitation beta and is required for paid launch. Verify live price IDs, secret and webhook, review active subscriptions of unknown origin and pause checkout during the cutover. Live activation expires simulated subscriptions and excludes test packs. It retains payment and usage history. There is no automatic promotion back to a paid plan. Stage advances and the live switch are one-way in the console.

## Measure spending

**Consommation IA** shows each attempt, grouped by operation. Retries can cost money. Metered calls include internal generation, listening assets, tests and student activity. Prompt and audio contents are excluded from this ledger. The ledger stores usage metadata and the rate applied to that attempt. Unpriced calls, missing receipts and incomplete Live streams need review. Prices come from the [Gemini pricing schedule](https://aistudio.google.com/docs/pricing). Check model names, discounts and effective dates in `app/modules/costs/meter.py` whenever the provider changes pricing. Historical activity before instrumentation cannot be reliably assigned to individual users.

**Dépenses et facturation** uses UTC usage days. Enter the opening prepaid amount as a recharge on the first measured day, then record subsequent recharges. Confirm the estimated balance against Google. Add monthly and one-time expenses with a unique reference, original currency and USD per currency unit. Enter a dated exchange rate for sales in each non-USD currency. Missing rates and unclassified orders remain outside revenue. Renewals use processed Stripe invoice receipts. Sandbox sales do not fund the platform.

Use either source for the Google total.

1. **Manual daily statements**. Import a UTF-8 CSV with header `day,amount,currency,rate` and up to 500 daily rows. A USD example is `2026-12-18,0.0628,USD,1`. Import only complete days for the same project and Gemini SKUs. Duplicate days are rejected. A credit adjustment can be negative.
2. **BigQuery**. Enable the [Cloud Billing export](https://cloud.google.com/billing/docs/how-to/export-data-bigquery). Give the worker service account query-job access in the table project and read access to the export dataset. Mount its credentials privately and set `GOOGLE_BILLING_CREDENTIALS` to that file path. Set `GOOGLE_BILLING_TABLE` to `project.dataset.table`, `GOOGLE_TEF_PROJECT` to the TEF project ID, and `GOOGLE_BILLING_SKUS` to a JSON array of verified Gemini SKU IDs. The worker refreshes the previous 62 UTC days every six hours, excludes tax, includes credits and limits each query to 1 GB billed. Use the manual import for non-USD billing.

A BigQuery day takes precedence over a manual day. The daily provider amount replaces calculated cost for covered days. Other days use the priced calls available. Export data may arrive late. Check scope and compare the monthly sum with the provider statement before closing the month. Per-user and feature costs remain calculated allocations. Top-ups never count twice as operating costs.

## Controls and forecasting

If `CELERY_BEAT_TASKS` is restricted, include `tasks.monitor_operations` and `tasks.import_google_billing`. The monitor runs every five minutes. Initial monthly targets are USD 25 and 60. Alerts at 50%, 80%, 95% and 100% are advisory. Configure SMTP and `OPERATIONS_EMAILS` as a JSON array for critical email alerts. Confirm a heartbeat in **Services et tâches**. Use manual feature pauses or the student controls to stop new work. In-flight calls may still be billed.

After 30 days, review the receipt gaps, statement coverage, plan sample sizes, usage per active student and inactive share. In **Prévisions**, set the EUR exchange rate, active mix, acquisition, churn and utilization. Review shared internal AI and fixed costs separately. Compare the observed baseline with expected and full allowance use over 12 months. The free allowance applies only once per intake. The LiveKit indicator is a planning threshold. Verify participant usage and actual infrastructure invoices separately. Scenarios are temporary and do not change entitlements or prices.
