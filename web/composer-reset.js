
(() => {
    document.addEventListener("submit", (event) => {
        const input = document.getElementById("topic");

        if (!input || !event.target.contains(input)) return;

        const submitted = input.value;

        if (submitted.trim().length < 3) return;

        setTimeout(() => {
            if (input.value === submitted) {
                input.value = "";
                input.style.height = "";
                input.dispatchEvent(
                    new Event("input", { bubbles: true })
                );
            }
        }, 0);
    }, true);
})();
