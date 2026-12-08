(() => {
    const find = id => document.getElementById(id);
    const issue = find("issueInvite");
    const status = find("registrationStatus");

    async function request(url, options) {
        const response = await fetch(url, options);
        const data = await response.json();
        if (!response.ok) {
            throw new Error(typeof data.detail === "string" ? data.detail : "Request failed");
        }
        return data;
    }

    async function refresh() {
        const overview = await request("/api/admin/overview");
        for (const id of ["accounts", "accounts_with_sessions", "active_invites",
            "demo_runs_today", "live_runs_today"]) {
            find(id).textContent = overview[id].toLocaleString();
        }
        find("overviewStatus").textContent = `Research usage for ${overview.usage_date_utc} UTC`;
        find("overviewMetrics").hidden = false;
        const stats = find("providerMetrics");
        stats.replaceChildren();
        for (const item of overview.provider_usage) {
            const row = document.createElement("li");
            const input = item.reported_input_tokens || 0;
            const output = item.reported_output_tokens || 0;
            const tokens = input || output ? `, ${input} input and ${output} output tokens reported` : "";
            row.textContent = `${item.provider} (${item.period} UTC) · ${item.attempts} attempts${tokens}`;
            stats.append(row);
        }
        find("providerStats").hidden = !overview.provider_usage.length;
        issue.hidden = !overview.registration_open;
        status.textContent = overview.registration_open
            ? "Registration is open by invitation."
            : "Registration is closed.";
    }

    refresh().catch(error => {
        find("overviewStatus").textContent = error.message;
    });

    issue.addEventListener("click", async () => {
        issue.disabled = true;
        try {
            const data = await request("/api/admin/invites", {method: "POST"});
            find("inviteCode").value = data.invite;
            find("inviteExpiry").textContent =
                `Expires ${new Date(data.expires_at).toLocaleString()}`;
            find("inviteResult").hidden = false;
            find("active_invites").textContent = (
                Number(find("active_invites").textContent.replace(/[^0-9]/g, "")) + 1
            ).toLocaleString();
            status.textContent = "Invitation created.";
        } catch (error) {
            status.textContent = error.message;
        } finally {
            issue.disabled = false;
        }
    });

    find("copyInvite").addEventListener("click", async () => {
        try {
            await navigator.clipboard.writeText(find("inviteCode").value);
            status.textContent = "Invitation copied.";
        } catch {
            find("inviteCode").select();
            status.textContent = "Copy the selected invitation code.";
        }
    });
})();
