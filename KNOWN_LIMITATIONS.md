# Known limitations

- Phase 0 and the initial platform, assistant and memory work are on the upgrade branch. [The roadmap](DEVELOPMENT_ROADMAP.md) tracks remaining product features.
- Live Groq, Tavily and OpenRouter requests require approved credentials and account settings. Automated provider tests use controlled responses. The hosted deployment still serves the existing release.
- The shared budgets count attempted requests and record tokens only where the provider reports them. Provider rate limits, upstream traffic from other apps using the same key and short bursts can exhaust capacity earlier. Circuit cooldown runs within one app process.
- Free Render has cold starts, an ephemeral filesystem, and no guarantee of continuous background execution. Requests may fail during restarts. MongoDB Atlas free storage is 0.5 GB including indexes. Set a conservative account capacity and report retention policy before expanding the beta.
- Public account recovery currently requires an administrator-led operational process. There is no email-based password reset or email verification.
- Temporary chat history stays in the current tab. An explicitly selected external provider still processes submitted content. Saved personal memory uses keyword matching and never runs for temporary chat.
- Text assistant supports bounded contexts. When older turns exceed the context budget, they stay in history but the provider receives only the newest fitting turns. Generation tool calls, attachments, executable code, equations, web routing and multimodal features are not part of the assistant release.
- Data profiling handles UTF-8 CSV and the first worksheet of XLSX, up to 2 MiB, 5,000 data rows and 60 columns. Blank cells count as missing, profile results are held in the tab and notebook execution takes place on the user's machine. Conversational data analysis, durable dataset storage and forecasting remain pending.
- The existing evidence verifier is heuristic. Partial or completed reports may still contain factual errors, and citations require review.
- Existing MCP is limited to local stdio. Career discovery, visual workflows, scheduling and external actions are pending.
- Independent review of the hosted deployment is pending.
