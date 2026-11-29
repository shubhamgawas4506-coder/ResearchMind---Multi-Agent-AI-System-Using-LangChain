
(() => {
    function initializeWorkspace() {
        const form = document.getElementById("researchForm");
        const topic = document.getElementById("topic");
        const mode = document.getElementById("mode");
        const provider = document.getElementById("provider");
        const submit = document.getElementById("submitButton");
        const demo = document.getElementById("demo");

        if (!form || !topic || !mode || !provider || !submit || !demo) {
            console.warn("ResearchMind: expected controls missing.");
            return;
        }

        if (document.querySelector(".rm-toolbar")) return;

        const welcome = document.createElement("section");
        welcome.className = "rm-welcome";
        welcome.innerHTML = `
            <img src="/static/researchmind-logo.svg" alt="ResearchMind">
            <h1>What are we exploring today?</h1>
            <p>Curiosity, backed by evidence.</p>
        `;

        form.before(welcome);

        const toolbar = document.createElement("div");
        toolbar.className = "rm-toolbar";

        const oldSettings = form.querySelector(".settings");
        const oldFooter = form.querySelector(".form-footer");

        const options = document.createElement("details");
        options.className = "rm-options";

        const summary = document.createElement("summary");
        summary.setAttribute("aria-label", "Research options");
        summary.innerHTML = `
            <svg width="18" height="18" viewBox="0 0 24 24"
                fill="none" stroke="currentColor" stroke-width="1.6">
                <path d="M12 5v14M5 12h14"/>
            </svg>
        `;

        const menu = document.createElement("div");
        menu.className = "rm-options-menu";

        const demoLabel = document.createElement("label");
        demoLabel.append(demo, document.createTextNode("Offline demo"));
        menu.append(demoLabel);
        options.append(summary, menu);

        mode.setAttribute("aria-label", "Research mode");
        provider.setAttribute("aria-label", "Model provider");
        submit.setAttribute("aria-label", "Start research");
        submit.title = "Start research";

        const spacer = document.createElement("span");
        spacer.className = "rm-toolbar-spacer";

        toolbar.append(options, mode, provider, spacer, submit);
        form.append(toolbar);

        // Hide old containers only if no other form controls remain.
        for (const container of [oldSettings, oldFooter]) {
            if (container &&
                !container.querySelector("input,select,textarea,button")) {
                container.hidden = true;
            }
        }

        topic.placeholder = "Ask anything you want to research...";

        const resize = () => {
            topic.style.height = "46px";
            topic.style.height =
                Math.min(Math.max(topic.scrollHeight, 46), 180) + "px";
        };

        topic.addEventListener("input", resize);

        form.addEventListener("reset", () => {
            requestAnimationFrame(resize);
        });

        const disclaimer = document.createElement("p");
        disclaimer.className = "rm-disclaimer";
        disclaimer.textContent =
            "AI-generated research may contain errors. Verify important information.";

        form.after(disclaimer);

        document.querySelectorAll(".brand").forEach(brand => {
            const oldLogo = brand.querySelector(".logo");

            const img = document.createElement("img");
            img.className = "rm-brand-logo";
            img.src = "/static/researchmind-logo.svg";
            img.alt = "";

            if (oldLogo) oldLogo.replaceWith(img);
            else brand.prepend(img);
        });

        document.addEventListener("click", event => {
            if (!options.contains(event.target)) options.open = false;
        });

        const analytics = document.getElementById("analyticsPanel");

        if (analytics && analytics.tagName === "DETAILS") {
            analytics.open = false;
        }

        console.info("ResearchMind V6 initialized.");
    }

    if (document.readyState === "loading") {
        document.addEventListener(
            "DOMContentLoaded", initializeWorkspace
        );
    } else {
        initializeWorkspace();
    }
})();
