
(() => {
    function initialize() {
        const history = document.getElementById("history");
        if (!history || document.querySelector(".rm-history-manager")) return;

        const analytics = document.getElementById("analyticsPanel");

        if (analytics && analytics.tagName === "DETAILS") {
            analytics.open = false;
        }

        const trashIcon = `
            <svg width="17" height="17" viewBox="0 0 24 24"
                fill="none" stroke="currentColor" stroke-width="1.6"
                stroke-linecap="round" stroke-linejoin="round">
                <path d="M3 6h18M8 6V4h8v2M6 6l1 14h10l1-14M10 10v6M14 10v6"/>
            </svg>
        `;

        const manage = document.createElement("button");
        manage.type = "button";
        manage.className = "rm-history-manager";
        manage.textContent = "Manage research history";
        history.before(manage);

        const dialog = document.createElement("dialog");
        dialog.className = "rm-history-dialog";

        const heading = document.createElement("h2");
        heading.textContent = "Research history";

        const list = document.createElement("div");
        const status = document.createElement("p");
        status.setAttribute("role", "status");

        const close = document.createElement("button");
        close.type = "button";
        close.className = "rm-history-close";
        close.textContent = "Done";
        close.onclick = () => dialog.close();

        dialog.append(heading, status, list, close);
        document.body.append(dialog);

        function csrfToken() {
            const cookie = document.cookie.split("; ")
                .find(item => item.startsWith("rm_csrf="));

            return cookie
                ? decodeURIComponent(cookie.slice("rm_csrf=".length))
                : "";
        }

        async function refreshHistory() {
            list.replaceChildren();
            status.textContent = "Loading history...";

            try {
                const response = await fetch("/api/history");

                if (!response.ok) {
                    throw new Error("Could not load history.");
                }

                const data = await response.json();

                const records = Array.isArray(data)
                    ? data
                    : [data.history, data.records, data.items,
                       data.runs, data.results].find(Array.isArray);

                if (!records) {
                    throw new Error("Unrecognized history response.");
                }

                status.textContent = records.length
                    ? ""
                    : "No research history yet.";

                for (const record of records) {
                    if (!record.run_id) continue;

                    const row = document.createElement("div");
                    row.className = "rm-delete-row";

                    const label = document.createElement("span");
                    label.textContent = record.topic || "Untitled research";

                    const remove = document.createElement("button");
                    remove.type = "button";
                    remove.className = "rm-delete-button";
                    remove.innerHTML = trashIcon;
                    remove.title = "Delete research";
                    remove.setAttribute(
                        "aria-label",
                        "Delete " + label.textContent
                    );

                    remove.onclick = async () => {
                        if (!confirm(
                            "Permanently delete this research report?"
                        )) return;

                        remove.disabled = true;

                        try {
                            const result = await fetch(
                                "/api/history/" +
                                encodeURIComponent(record.run_id),
                                {
                                    method: "DELETE",
                                    headers: {
                                        "X-CSRF-Token": csrfToken()
                                    }
                                }
                            );

                            if (!result.ok) {
                                throw new Error("Deletion failed.");
                            }

                            row.remove();
                            status.textContent = "Research deleted.";

                            if (typeof loadHistory === "function") {
                                await loadHistory();
                            }

                            if (typeof loadAnalytics === "function") {
                                await loadAnalytics();
                            }
                        } catch (error) {
                            status.textContent = error.message;
                        } finally {
                            remove.disabled = false;
                        }
                    };

                    row.append(label, remove);
                    list.append(row);
                }
            } catch (error) {
                status.textContent = error.message;
            }
        }

        manage.onclick = () => {
            dialog.showModal();
            refreshHistory();
        };

        const topic = document.getElementById("topic");
        const form = document.getElementById("researchForm");
        const submit = document.getElementById("submitButton");

        if (topic && form && submit) {
            topic.addEventListener("keydown", event => {
                if (
                    event.key === "Enter" &&
                    !event.shiftKey &&
                    !event.isComposing
                ) {
                    event.preventDefault();

                    if (!submit.disabled &&
                        topic.value.trim().length >= 3) {
                        form.requestSubmit(submit);
                    }
                }
            });
        }

        console.info("ResearchMind Premium V7 ready.");
    }

    if (document.readyState === "loading") {
        document.addEventListener("DOMContentLoaded", initialize);
    } else {
        initialize();
    }
})();
