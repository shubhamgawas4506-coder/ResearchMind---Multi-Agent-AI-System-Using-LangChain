(() => {

    const originalFetch = window.fetch.bind(window);

    function csrfToken() {

        const cookie = document.cookie
            .split("; ")
            .find(value => value.startsWith("rm_csrf="));

        return cookie
            ? decodeURIComponent(cookie.slice(8))
            : "";
    }

    window.fetch = async (input, options = {}) => {

        const url = new URL(
            typeof input === "string" ? input : input.url,
            location.origin
        );

        if (url.origin !== location.origin) {
            return originalFetch(input, options);
        }

        const method = (
            options.method ||
            input.method ||
            "GET"
        ).toUpperCase();

        const headers = new Headers(
            options.headers || input.headers || {}
        );

        if (!["GET", "HEAD", "OPTIONS"].includes(method)) {
            headers.set("X-CSRF-Token", csrfToken());
        }

        const response = await originalFetch(input, {
            ...options,
            headers,
            credentials: "same-origin"
        });

        if (response.status === 401) {
            location.replace("/login");
        }

        return response;
    };

    document.addEventListener("DOMContentLoaded", async () => {

        const account = document.getElementById("accountName");
        const logout = document.getElementById("logoutButton");

        try {

            const response = await fetch("/api/auth/me");

            if (!response.ok) return;

            const data = await response.json();

            account.textContent = data.user.username;

        } catch {

            account.textContent = "Account unavailable";
        }

        logout.onclick = async () => {

            logout.disabled = true;

            try {

                const response = await fetch(
                    "/api/auth/logout",
                    {method: "POST"}
                );

                if (!response.ok) {
                    throw new Error("Logout failed");
                }

                location.replace("/login");

            } catch (error) {

                alert(error.message);
                logout.disabled = false;
            }
        };
    });

})();
