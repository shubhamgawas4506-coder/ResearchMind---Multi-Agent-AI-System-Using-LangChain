const $ = id => document.getElementById(id);

let current = null;
let historySequence = 0;
let researchRunning = false;
let liveEnabled = false;

async function request(path, options = {}) {

    const response = await fetch(path, options);
    const data = await response.json();

    if (!response.ok) {
        throw new Error(
            typeof data.detail === "string"
                ? data.detail
                : "Request failed"
        );
    }

    return data;
}

function render(data) {

    current = data;

    $("results").hidden = false;

    $("sourceCount").textContent =
        data.sources?.length || 0;

    $("qualityScore").textContent =
        data.demo ? "N/A" : (data.quality?.score ?? "--");

    $("modelCalls").textContent =
        data.demo ? 0 : (data.gateway?.attempts || 0);

    renderReport(
        data.report || "Report unavailable",
        data.sources || []
    );

    $("review").textContent =
        data.feedback || "Review unavailable";


    $("reportNotice").textContent = data.demo
        ? "OFFLINE DEMO: No live API calls."
        : (
            (!data.complete ? "Incomplete research. " : "") +
            "Quality score is heuristic, not factual verification."
        );

    $("sources").replaceChildren();

    for (const source of data.sources || []) {

        const item = document.createElement("div");
        item.className = "source";
        item.id = `source-${source.id}`;

        const title = document.createElement("div");

        title.textContent =
            `[${source.id}] ${source.title}`;

        item.append(title);

        if (source.page) {
            const page = document.createElement("small");
            page.textContent = `Page ${source.page}`;
            item.append(page);
        }

        try {

            const url = new URL(source.url);

            if (["http:", "https:"].includes(url.protocol)) {

                const link = document.createElement("a");

                link.href = url.href;
                link.textContent = url.hostname;
                link.target = "_blank";
                link.rel = "noopener noreferrer";

                item.append(link);
            }

        } catch {}

        $("sources").append(item);
    }

    $("events").replaceChildren();

    for (const event of data.events || []) {

        const item = document.createElement("div");

        item.className = "event";

        item.textContent =
            `${event.agent || "System"} - ${event.event}`;

        $("events").append(item);
    }
}

async function loadHistory() {

    const sequence = ++historySequence;

    const query = encodeURIComponent(
        $("historySearch").value
    );

    const items = await request(
        `/api/history?query=${query}`
    );

    if (sequence !== historySequence) return;

    $("history").replaceChildren();

    for (const item of items) {

        const button = document.createElement("button");

        button.className = "history-item";
        button.textContent = item.topic;

        button.onclick = async () => {

            if (researchRunning) return;

            try {

                render(await request(
                    `/api/history/${encodeURIComponent(item.run_id)}`
                ));

            } catch (error) {

                $("message").textContent = error.message;
            }
        };

        $("history").append(button);
    }
}


function renderReport(report, sources) {

    const container = $("report");
    const valid = new Set(sources.map(s => s.id));

    container.replaceChildren();

    for (const line of report.split(/\r?\n/)) {

        if (!line.trim()) continue;

        const heading = line.match(/^#{1,6}\s+(.+)/);
        const element = document.createElement(
            heading ? "h4" : "p"
        );

        const text = heading ? heading[1] : line;

        for (const part of text.split(/(\[S\d+\])/g)) {

            const match = part.match(/^\[(S\d+)\]$/);

            if (match && valid.has(match[1])) {

                const link = document.createElement("a");

                link.href = `#source-${match[1]}`;
                link.textContent = part;
                link.className = "citation";

                element.append(link);

            } else {

                element.append(
                    document.createTextNode(part)
                );
            }
        }

        container.append(element);
    }
}

async function loadAnalytics() {

    const data = await request("/api/analytics");

    $("analyticsSummary").textContent =
        `Actual research: ${data.actual_runs} | ` +
        `Completed: ${data.completed_runs} | ` +
        `Demonstrations: ${data.demo_runs} | ` +
        `Average heuristic quality: ${data.average_quality ?? "N/A"}`;
}

function readPDF(file) {

    return new Promise((resolve, reject) => {

        if (!file) return resolve("");

        if (file.size > 5 * 1024 * 1024) {
            return reject(new Error("PDF exceeds 5 MB"));
        }

        const reader = new FileReader();

        reader.onload = () => resolve(
            String(reader.result).split(",")[1]
        );

        reader.onerror = () => reject(
            new Error("Could not read PDF")
        );

        reader.readAsDataURL(file);
    });
}

async function streamResearch(payload) {

    const response = await fetch("/api/research/stream", {

        method: "POST",

        headers: {
            "Content-Type": "application/json"
        },

        body: JSON.stringify(payload)
    });

    if (!response.ok) {

        const data = await response.json();

        throw new Error(
            typeof data.detail === "string"
                ? data.detail
                : "Research request rejected"
        );
    }

    const reader = response.body.getReader();
    const decoder = new TextDecoder();

    let buffer = "";
    let result = null;

    function handleLine(line) {

        if (!line.trim()) return;

        const item = JSON.parse(line);

        if (item.type === "event") {

            const row = document.createElement("div");

            row.className = "event";

            row.textContent =
                `${item.data.agent} - ${item.data.event}`;

            $("progressEvents").append(row);

        } else if (item.type === "result") {

            result = item.data;

        } else if (item.type === "error") {

            throw new Error(item.message);
        }
    }

    try {

        while (true) {

            const {done, value} = await reader.read();

            if (done) break;

            buffer += decoder.decode(
                value,
                {stream: true}
            );

            const lines = buffer.split("\n");

            buffer = lines.pop();

            for (const line of lines) {
                handleLine(line);
            }
        }

        buffer += decoder.decode();

        if (buffer.trim()) {
            handleLine(buffer);
        }

    } finally {

        await reader.cancel().catch(() => {});
        reader.releaseLock();
    }

    if (!result) {
        throw new Error("Research stream ended without a result");
    }

    return result;
}

$("mode").onchange = () => {

    const documentMode = $("mode").value === "document";

    $("documentText").hidden = !documentMode;
    $("documentOptions").hidden = !documentMode;
};

$("researchForm").onsubmit = async event => {

    event.preventDefault();

    if (researchRunning) return;

    researchRunning = true;

    $("submitButton").disabled = true;
    $("newResearch").disabled = true;
    $("results").hidden = true;
    $("liveProgress").hidden = false;
    $("progressEvents").replaceChildren();

    $("message").textContent = "Research engine running...";

    try {

        const documentMode = $("mode").value === "document";

        const result = await streamResearch({

            topic: $("topic").value.trim(),
            mode: $("mode").value,
            provider: $("provider").value,
            demo: !liveEnabled || $("demo").checked,

            document_text: documentMode
                ? $("documentText").value
                : "",

            pdf_base64: documentMode
                ? await readPDF($("pdfFile").files[0])
                : "",

            allow_external_document:
                $("externalConsent").checked,

            max_calls: 5,
            max_revisions: 1
        });

        render(result);

        $("message").textContent = result.demo
            ? "Offline demonstration finished."
            : result.complete
                ? "Research completed."
                : "Partial research saved.";

        await loadHistory();
        await loadAnalytics();

    } catch (error) {

        $("message").textContent = error.message;

    } finally {

        researchRunning = false;

        $("submitButton").disabled = false;
        $("newResearch").disabled = false;
    }
};

$("newResearch").onclick = () => {

    current = null;

    $("researchForm").reset();
    $("results").hidden = true;
    $("documentText").hidden = true;
    $("documentOptions").hidden = true;
    $("liveProgress").hidden = true;
    $("progressEvents").replaceChildren();
    $("message").textContent = "";

    $("topic").focus();
};

$("historySearch").oninput = () => {

    loadHistory().catch(error => {
        $("message").textContent = error.message;
    });
};


$("download").onclick = () => {

    if (!current) return;

    const run = encodeURIComponent(current.run_id);
    const format = $("exportFormat").value;

    const link = document.createElement("a");

    link.href = `/api/export/${run}/${format}`;
    link.download = `research-report.${format}`;
    link.click();
};

request("/api/health").then(data => {

    $("health").textContent =
        data.live_enabled
            ? "Live engine enabled"
            : "Offline demo mode";

    liveEnabled = data.live_enabled === true;

    $("demo").disabled = !liveEnabled;

    if (!liveEnabled) {
        $("demo").checked = true;
    }

}).catch(() => {

    $("health").textContent = "Engine unavailable";
});

loadHistory().catch(error => {

    $("message").textContent = error.message;
});


loadAnalytics().catch(() => {

    $("analyticsSummary").textContent =
        "Analytics unavailable";
});
