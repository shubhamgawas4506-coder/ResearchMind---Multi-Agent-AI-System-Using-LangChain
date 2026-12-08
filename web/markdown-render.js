
(() => {
    const escape = value => String(value)
        .replace(/&/g, "&amp;")
        .replace(/</g, "&lt;")
        .replace(/>/g, "&gt;")
        .replace(/"/g, "&quot;")
        .replace(/'/g, "&#39;");

    function inline(value) {
        return escape(value)
            .replace(/\*\*(.+?)\*\*/g, "<strong>$1</strong>")
            .replace(/__(.+?)__/g, "<strong>$1</strong>")
            .replace(/(?<!\*)\*([^*\n]+)\*(?!\*)/g, "<em>$1</em>")
            .replace(/`([^`\n]+)`/g, "<code>$1</code>")
            .replace(/\[(S\d+)\]/g,
                '<a class="rm-citation" href="#source-$1">[$1]</a>');
    }

    function markdown(value) {
        const lines = String(value).replace(/\r\n/g, "\n").split("\n");
        let html = "";
        let list = "";
        let paragraph = [];
        let code = null;

        function flush() {
            if (paragraph.length) {
                html += "<p>" + inline(paragraph.join(" ")) + "</p>";
                paragraph = [];
            }
            if (list) {
                html += "</" + list + ">";
                list = "";
            }
        }

        for (let i = 0; i < lines.length; i++) {
            const line = lines[i].trim();

            if (line.startsWith("```")) {
                flush();
                if (code === null) {
                    code = [];
                } else {
                    html += "<pre><code>" +
                        escape(code.join("\n")) +
                        "</code></pre>";
                    code = null;
                }
                continue;
            }

            if (code !== null) {
                code.push(lines[i]);
                continue;
            }

            if (!line) {
                flush();
                continue;
            }

            if (
                line.includes("|") &&
                i + 1 < lines.length &&
                /^\s*\|?\s*:?-{3,}/.test(lines[i + 1])
            ) {
                flush();

                const cells = row => row.trim()
                    .replace(/^\||\|$/g, "")
                    .split("|")
                    .map(cell => cell.trim());

                html += '<div class="rm-table-wrap"><table><thead><tr>';
                html += cells(line).map(cell =>
                    "<th>" + inline(cell) + "</th>"
                ).join("");
                html += "</tr></thead><tbody>";

                i++;

                while (
                    i + 1 < lines.length &&
                    lines[i + 1].includes("|") &&
                    lines[i + 1].trim()
                ) {
                    i++;
                    html += "<tr>" + cells(lines[i]).map(cell =>
                        "<td>" + inline(cell) + "</td>"
                    ).join("") + "</tr>";
                }

                html += "</tbody></table></div>";
                continue;
            }

            const heading = line.match(/^(#{1,6})\s+(.+)$/);
            const boldHeading = line.match(/^\*\*(.+?)\*\*$/);

            if (heading || boldHeading) {
                flush();
                const level = heading
                    ? Math.min(heading[1].length + 1, 4)
                    : 3;
                html += "<h" + level + ">" +
                    inline(heading ? heading[2] : boldHeading[1]) +
                    "</h" + level + ">";
                continue;
            }

            const bullet = line.match(/^[-*+]\s+(.+)$/);
            const ordered = line.match(/^\d+\.\s+(.+)$/);

            if (bullet || ordered) {
                const type = bullet ? "ul" : "ol";

                if (list !== type) {
                    flush();
                    html += "<" + type + ">";
                    list = type;
                }

                html += "<li>" +
                    inline((bullet || ordered)[1]) +
                    "</li>";
                continue;
            }

            if (/^[-*_]{3,}$/.test(line)) {
                flush();
                html += "<hr>";
                continue;
            }

            if (list) flush();
            paragraph.push(line);
        }

        if (code !== null) {
            html += "<pre><code>" +
                escape(code.join("\n")) +
                "</code></pre>";
        }

        flush();
        return html;
    }

    function install() {
        const report = document.getElementById("report");

        if (!report) return;

        const observer = new MutationObserver(() => {
            observer.disconnect();

            try {
                const raw = report.innerText || report.textContent;

                if (raw && raw.trim()) {
                    report.innerHTML = markdown(raw);
                    report.classList.add("rm-markdown");
                }
            } finally {
                observer.observe(report, {
                    childList: true,
                    subtree: true,
                    characterData: true
                });
            }
        });

        observer.observe(report, {
            childList: true,
            subtree: true,
            characterData: true
        });
    }

    window.researchMindMarkdown = markdown;

    if (document.readyState === "loading") {
        document.addEventListener("DOMContentLoaded", install);
    } else {
        install();
    }
})();
