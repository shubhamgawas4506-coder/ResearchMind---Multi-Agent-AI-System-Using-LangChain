const $ = id => document.getElementById(id);

let registering = false;
let invitationRequired = false;

fetch("/api/auth/config").then(async response => {
    if (!response.ok) return;
    const config = await response.json();
    invitationRequired = config.invitation_required;
    $("switchAuth").hidden = !config.registration_open;
}).catch(() => {});

$("switchAuth").onclick = () => {

    registering = !registering;

    $("authTitle").textContent = registering
        ? "Create your workspace."
        : "Welcome back.";

    $("authSubmit").textContent = registering
        ? "Create account"
        : "Sign in";

    $("switchAuth").textContent = registering
        ? "Already registered? Sign in"
        : "Create an account";

    $("password").minLength = registering ? 12 : 1;
    $("inviteField").hidden = !registering || !invitationRequired;
    $("invite").required = registering && invitationRequired;
    if (!registering) $("invite").value = "";

    $("password").autocomplete = registering
        ? "new-password"
        : "current-password";

    $("authMessage").textContent = registering
        ? "Use a password of at least 12 characters."
        : "";
};

$("authForm").onsubmit = async event => {

    event.preventDefault();

    $("authSubmit").disabled = true;
    $("authMessage").textContent = "Please wait...";

    try {

        const endpoint = registering
            ? "/api/auth/register"
            : "/api/auth/login";

        const credentials = {
            username: $("username").value.trim(),
            password: $("password").value
        };
        if (registering && invitationRequired) credentials.invite = $("invite").value.trim();

        const response = await fetch(endpoint, {

            method: "POST",

            headers: {
                "Content-Type": "application/json"
            },

            body: JSON.stringify(credentials)
        });

        const data = await response.json();

        if (!response.ok) {

            throw new Error(
                typeof data.detail === "string"
                    ? data.detail
                    : "Authentication failed"
            );
        }

        location.replace("/");

    } catch (error) {

        $("authMessage").textContent = error.message;

    } finally {

        $("authSubmit").disabled = false;
    }
};
