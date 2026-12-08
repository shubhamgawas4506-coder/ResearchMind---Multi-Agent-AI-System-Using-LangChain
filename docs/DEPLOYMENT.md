# Deployment

The upgrade targets a single free Render Docker web service and a free MongoDB Atlas database. `render.yaml` keeps manual deploys, live research, the assistant, public registration and deletion disabled for the initial release. The dashboard may override repository defaults.

## Local run

Use Python 3.12. Install the dependencies and run FastAPI from the repository root.

```bash
python -m venv .venv
source .venv/bin/activate
python -m pip install -r requirements.txt
python -m uvicorn researchmind.api.main:app --host 127.0.0.1 --port 8000 --no-proxy-headers
```

On Windows PowerShell, activate with `.\.venv\Scripts\Activate.ps1`. Open [the local workspace](http://127.0.0.1:8000/). Local registration works without a cloud account. To enable chat locally, set `RESEARCH_CHAT_ENABLED=1` and run `ollama pull qwen2.5:3b` with Ollama listening on loopback. The model uses the [Qwen license](https://ollama.com/library/qwen2.5:3b). Ollama runs on the local machine.

## Hosted activation

1. Run CI and build the Docker image. For staging use a separate disposable MongoDB database and private credentials. Confirm account export and deletion, session revocation, invitation consumption and quotas through the real HTTP routes.
2. Configure `RESEARCH_PUBLIC_ACCESS=1`, `RESEARCH_SECURE_COOKIES=1`, `RESEARCH_MEMORY_BACKEND=mongodb`, the exact HTTPS `RESEARCH_PUBLIC_ORIGIN`, `MONGODB_URI` and `MONGODB_DATABASE`. Use a database-scoped account. Keep the MongoDB URI private.
3. Verify Render workspace billing and verify the model/search keys belong to free-only accounts with no overage billing. Only then set `RESEARCH_SHARED_FREE_KEYS_CONFIRMED=1` for approved external use. Use `RESEARCH_LIVE_USERS` to scope live access for the beta. Keep `RESEARCH_LIVE_PUBLIC=0`.
4. Verify signed-out HTTP 401 on history, login over HTTPS, streaming with a disposable account, new data and export behavior, and signed-out behavior after sign-out. A public `/api/health` response verifies process availability. It performs no end-to-end provider test.
5. Provision an existing administrator by setting its `role` field to `admin` in `users` using restricted operator database access. Verify both ordinary-user denial and administrator access at `/admin`. Review the registration capacity and storage allowances against actual database usage.
6. After the controlled launch checks, enabling `RESEARCH_PUBLIC_REGISTRATION=1` together with `RESEARCH_ATOMIC_REGISTRATION=1` opens invitation-based registration. With either flag off, registration stays closed. Invitations are issued at `/admin`. Enable `RESEARCH_ACCOUNT_DELETION_ENABLED=1` only after validation. Leave the flags off when rolling back or reverting across a session-version change.

## Provider and hosting constraints

| Service | Budget or data condition | Operator check |
|---|---|---|
| Groq | The public setting is restricted to `openai/gpt-oss-20b`. The shared default is 100 attempted calls per UTC day. Groq enforces its own request and token limits and may retain data under account settings. | Verify permitted model and end-user use, free plan, provider budget and applicable data controls. See [rate limits](https://console.groq.com/docs/rate-limits), [services agreement](https://console.groq.com/docs/legal/services-agreement) and [retention](https://trust.groq.com/faq). |
| Tavily | The provider documents 1,000 free credits monthly and one per basic search. The app reserves up to 800 UTC calendar month credits by default, before basic requests. | Disable pay-as-you-go and publish applicable downstream use and privacy terms. Confirm the provider’s billing cycle. See [credits](https://docs.tavily.com/documentation/api-credits) and [permitted use](https://help.tavily.com/articles/5880393096-permitted-use-customer-applications). |
| OpenRouter | Optional assistant integration. Requests use `openrouter/free` with a zero maximum price, ZDR and data collection denied. The shared default is 40 attempts per UTC day. Availability can be zero for the permitted routes. | Keep the account’s prompt logging off. Verify terms and model provider restrictions before enabling `RESEARCH_OPENROUTER_ENABLED=1` with an `OPENROUTER_API_KEY`. See [free routing](https://openrouter.ai/collections/free-models) and [terms](https://openrouter.ai/terms). |
| Gemini | Unavailable. The API terms include restrictions covering services likely to be accessed by under-18 users, and data handling differs between paid and unpaid access. | Review the [official terms](https://ai.google.dev/gemini-api/terms) before considering a compatible integration. |
| arXiv and Crossref | Existing academic sources provide metadata and abstracts. Access and redistribution have provider-specific conditions. | Review applicable licenses and public rate limits before expanding traffic. See [arXiv API terms](https://info.arxiv.org/help/api/tou.html) and [Crossref access](https://www.crossref.org/documentation/retrieve-metadata/rest-api/access-and-authentication/). |
| Atlas | Free clusters cap storage at 0.5 GB and throttle throughput. | Monitor database and index usage, tune account and report caps, and use an isolated replica set for tests. See [Atlas limits](https://www.mongodb.com/docs/atlas/reference/free-shared-limitations/). |
| Render | Free services sleep, use ephemeral storage and have bandwidth and build limits. Render can charge for outbound bandwidth when a payment method is linked. | Verify the workspace has no payment method or paid services for a strict ₹0 deployment. See [Render free service limits](https://render.com/docs/free). |
| GitHub Actions | Standard hosted runners in public repositories are free. Scheduled jobs can be delayed. | Keep workloads within the [standard-runner terms](https://docs.github.com/en/actions/concepts/billing-and-usage). |

The UI indicates when no model is available and never switches to a paid model. Live credentials, usage and billing are validated separately from offline and replica-set suites.

## Personal OpenRouter keys

Enable the assistant and set `RESEARCH_BYOK_ENABLED=1`. Configure a stable, private `RESEARCH_BYOK_ENCRYPTION_KEY` containing 32 random bytes encoded as URL-safe Base64. Generate it on an authorized machine with the following command and place the output directly in your secret manager.

```bash
python -c "import secrets; print(secrets.token_urlsafe(32) + '=')"
```

Each approved user can validate, replace or disconnect their own key in the assistant. Personal requests are explicit and use the same zero-price OpenRouter routing constraints. The operator’s shared key is optional. Changing the encryption key without a migration requires users to reconnect their keys. Keep provider-side prompt logging disabled for the intended accounts.
