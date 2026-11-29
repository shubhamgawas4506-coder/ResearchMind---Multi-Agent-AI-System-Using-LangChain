
(() => {
    window.confirmResearchDelete = function(title) {
        return new Promise(resolve => {
            const dialog = document.createElement("dialog");
            dialog.className = "rm-confirm-dialog";
            dialog.setAttribute(
                "aria-labelledby", "rm-confirm-title"
            );

            dialog.innerHTML = `
                <div class="rm-confirm-top">
                    <div class="rm-confirm-icon">
                        <svg width="23" height="23"
                            viewBox="0 0 24 24"
                            fill="none"
                            stroke="currentColor"
                            stroke-width="1.6"
                            stroke-linecap="round"
                            stroke-linejoin="round">
                            <path d="M3 6h18M8 6V4h8v2M6 6l1 14h10l1-14M10 10v6M14 10v6"/>
                        </svg>
                    </div>
                    <button type="button"
                        class="rm-confirm-close"
                        aria-label="Close">
                        <svg width="18" height="18"
                            viewBox="0 0 24 24"
                            fill="none"
                            stroke="currentColor"
                            stroke-width="1.7">
                            <path d="m6 6 12 12M18 6 6 18"/>
                        </svg>
                    </button>
                </div>

                <h2 id="rm-confirm-title">
                    Delete research?
                </h2>

                <p class="rm-confirm-description">
                    This research report and its associated
                    findings will be permanently removed
                    from your history.
                </p>

                <div class="rm-confirm-record">
                    <svg width="18" height="18"
                        viewBox="0 0 24 24"
                        fill="none"
                        stroke="currentColor"
                        stroke-width="1.5">
                        <path d="M14 2H6a2 2 0 0 0-2 2v16a2 2 0 0 0 2 2h12a2 2 0 0 0 2-2V8z"/>
                        <path d="M14 2v6h6M8 13h8M8 17h6"/>
                    </svg>
                    <span></span>
                </div>

                <p class="rm-confirm-warning">
                    This action cannot be undone.
                </p>

                <div class="rm-confirm-actions">
                    <button type="button"
                        class="rm-confirm-cancel"
                        autofocus>
                        Cancel
                    </button>

                    <button type="button"
                        class="rm-confirm-delete">
                        Delete research
                    </button>
                </div>
            `;

            dialog.querySelector(
                ".rm-confirm-record span"
            ).textContent = title || "Untitled research";

            const previousFocus = document.activeElement;
            let settled = false;

            function finish(approved) {
                if (settled) return;
                settled = true;

                dialog.close();
                dialog.remove();

                if (previousFocus?.isConnected) {
                    previousFocus.focus();
                }

                resolve(approved);
            }

            dialog.querySelector(
                ".rm-confirm-cancel"
            ).onclick = () => finish(false);

            dialog.querySelector(
                ".rm-confirm-close"
            ).onclick = () => finish(false);

            dialog.querySelector(
                ".rm-confirm-delete"
            ).onclick = () => finish(true);

            dialog.addEventListener("cancel", event => {
                event.preventDefault();
                finish(false);
            });

            dialog.addEventListener("click", event => {
                if (event.target !== dialog) return;

                const rect = dialog.getBoundingClientRect();

                if (
                    event.clientX < rect.left ||
                    event.clientX > rect.right ||
                    event.clientY < rect.top ||
                    event.clientY > rect.bottom
                ) {
                    finish(false);
                }
            });

            document.body.append(dialog);
            dialog.showModal();

            dialog.querySelector(
                ".rm-confirm-cancel"
            ).focus();
        });
    };
})();
