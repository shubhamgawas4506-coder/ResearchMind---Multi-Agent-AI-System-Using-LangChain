
(() => {
    function configureProvider() {
        const provider = document.getElementById("provider");
        const form = document.getElementById("researchForm");

        if (!provider || !form) {
            console.error("ResearchMind: provider controls missing");
            return;
        }

        const groq = Array.from(provider.options).find(
            option => option.value === "groq"
        );

        if (!groq) {
            console.error("ResearchMind: Groq option missing");
            return;
        }

        provider.replaceChildren(groq);
        provider.value = "groq";

        form.addEventListener("submit", () => {
            provider.value = "groq";
        }, true);

        console.info("ResearchMind provider:", provider.value);
    }

    if (document.readyState === "loading") {
        document.addEventListener(
            "DOMContentLoaded", configureProvider
        );
    } else {
        configureProvider();
    }
})();
