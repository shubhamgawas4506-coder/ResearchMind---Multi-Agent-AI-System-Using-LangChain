(() => {
    const find = id => document.getElementById(id);
    const list = find("conversationList");
    const view = find("messages");
    const prompt = find("prompt");
    const model = find("model");
    const status = find("chatStatus");
    const dialog = find("manageDialog");
    const memoryDialog = find("memoryDialog");
    const keyDialog = find("keyDialog");
    const labels = {
        groq: "Groq · shared", openrouter: "OpenRouter · shared",
        gemini: "Gemini - shared",
        ollama: "Local Ollama",
        "openrouter-personal": "OpenRouter - personal key",
        "groq-personal": "Groq - personal key",
        "gemini-personal": "Gemini - personal key"
    };
    const api = "/api/chat";
    let models = [];
    let personalProviders = [];

    const providerInfo = {
        openrouter: {
            name: "OpenRouter",
            url: "https://openrouter.ai/settings/keys",
            notice: "Uses the configured zero-price router with privacy restrictions."
        },
        groq: {
            name: "Groq",
            url: "https://console.groq.com/keys",
            notice: "Uses your Groq account and its applicable limits and billing settings."
        },
        gemini: {
            name: "Google Gemini",
            url: "https://aistudio.google.com/apikey",
            notice: "Google's data handling depends on your account and service tier. Unpaid services may use submitted content to improve products. Avoid sensitive information."
        }
    };
    let current = null;
    let temporary = false;
    let temporaryHistory = [];
    let editIndex = null;
    let controller = null;
    let listVersion = 0;
    let selection = 0;
    let searchTimer;
    let reading = false;
    let memoryRevision = 0;

    async function request(path, {method = "GET", data, signal} = {}) {
        const response = await fetch(path, {
            method,
            signal,
            headers: data === undefined ? {} : {"Content-Type": "application/json"},
            body: data === undefined ? undefined : JSON.stringify(data)
        });
        if (!response.ok) {
            const failure = await response.json().catch(() => null);
            throw new Error(typeof failure?.detail === "string" ? failure.detail : "Request failed.");
        }
        return response;
    }

    async function readJson(path, options) {
        return (await request(path, options)).json();
    }

    const conversationUrl = () => `${api}/conversations/${current.id}`;
    const report = promise => promise.catch(error => { status.textContent = error.message; });

    function button(label, action) {
        const control = document.createElement("button");
        control.type = "button";
        control.textContent = label;
        control.addEventListener("click", action);
        return control;
    }

    function modelConsent() {
        const selected = model.value;

        const externalProviders = selected === "auto"
            ? models.filter(item =>
                ["groq", "gemini", "openrouter"].includes(item.id)
            ).map(item => item.id)
            : selected && selected !== "ollama"
                ? [selected.replace(/-personal$/, "")]
                : [];

        const external = externalProviders.length > 0;
        const personal = selected.endsWith("-personal");

        const names = externalProviders.map(
            name => providerInfo[name]?.name || name
        ).join(", ");

        let notice = external
            ? "I agree to send recent messages and relevant enabled memory notes to " + names + "."
            : "";

        if (externalProviders.includes("gemini")) {
            notice += " Google may use content submitted through unpaid services to improve its products.";
        }

        if (personal) {
            notice += " My personal provider account may incur charges.";
        }

        find("consentText").textContent = notice;
        find("consentField").hidden = !external;
        find("externalConsent").required = external;

        const billable = ["groq-personal", "gemini-personal"].includes(selected);
        find("billingConsentField").hidden = !billable;
        find("billingConsent").required = billable;
        find("billingConsent").checked = false;
    }

    async function loadModels(preferred = model.value) {
        const config = await readJson(api + "/config");
        models = config.models;

        personalProviders = (
            config.personal_providers ||
            (config.personal_key_available ? ["openrouter"] : [])
        ).filter(name => Object.hasOwn(providerInfo, name));
        find("openPersonalKey").hidden = !config.personal_key_available;
        model.replaceChildren();
        const shared = models.filter(item => !item.id.endsWith("-personal"));
        if (shared.length > 1) model.add(new Option("Automatic · shared models", "auto"));
        for (const item of models) model.add(new Option((labels[item.id] || item.id) + " - " + item.model, item.id));
        if (!models.length) {
            model.add(new Option("Unavailable", ""));
            status.textContent = "No assistant model is configured for this account.";
        }
        if (Array.from(model.options).some(option => option.value === preferred)) model.value = preferred;
        find("externalConsent").checked = false;
        modelConsent();
        syncComposer();
    }

    function syncComposer() {
        const working = !!controller;
        find("stopChat").hidden = !working;
        find("sendChat").disabled = working || reading || !!current?.archived || models.length === 0;
        prompt.disabled = working || !!current?.archived;
        model.disabled = working || models.length === 0;
        find("openPersonalKey").disabled = working;
        find("newChat").disabled = working;
        find("temporaryChat").disabled = working;
        find("chatActions").hidden = !current || working;
        find("editBar").hidden = editIndex === null;
    }

    function renderMessage(message, index, length, controls = true) {
        const entry = document.createElement("article");
        entry.className = "message " + message.role;
        const label = document.createElement("p");
        label.className = "message-label";
        label.textContent = message.role === "user" ? "You" : (labels[message.provider] || "ResearchMind");
        const text = document.createElement("div");
        text.className = "message-text";
        if (message.role === "assistant" && controls && window.researchMindMarkdown) {
            text.innerHTML = window.researchMindMarkdown(message.content);
        } else {
            text.classList.add("plain");
            text.textContent = message.content;
        }
        entry.append(label, text);

        if (controls) {
            const actions = document.createElement("div");
            actions.className = "message-controls";
            actions.append(button("Copy", () => report((async () => {
                await navigator.clipboard.writeText(message.content);
                status.textContent = "Message copied.";
            })())));
            if (current && !current.archived && !controller && models.length) {
                if (message.role === "user") {
                    actions.append(button("Edit", () => {
                        editIndex = index;
                        prompt.value = message.content;
                        syncComposer();
                        prompt.focus();
                    }));
                } else if (index === length - 1) {
                    actions.append(button("Regenerate", () => {
                        if (find("externalConsent").reportValidity()) report(generate("regenerate", ""));
                    }));
                }
            }
            if (current && !controller && message.role === "assistant") {
                actions.append(button("Branch here", () => report(branch(index + 1))));
            }
            entry.append(actions);
        }
        view.append(entry);
        return {text, label};
    }

    function render() {
        const messages = temporary ? temporaryHistory : current?.messages || [];
        find("chatTitle").textContent = temporary ? "Temporary conversation" : (
            current?.title || "Start a conversation"
        );
        find("welcome").hidden = messages.length !== 0;
        view.replaceChildren();
        messages.forEach((message, index) => renderMessage(message, index, messages.length));
        if (current) {
            find("archiveChat").textContent = current.archived ? "Restore" : "Archive";
            find("exportChat").href = conversationUrl() + "/export";
        }
        syncComposer();
    }

    async function refreshList() {
        const version = ++listVersion;
        const params = new URLSearchParams({
            query: find("chatSearch").value.trim(), archived: find("showArchived").checked
        });
        const records = await readJson(`${api}/conversations?${params}`);
        if (version !== listVersion) return;
        list.replaceChildren();
        for (const record of records) {
            const item = button(record.title, () => {
                if (!controller) report(openConversation(record.id));
            });
            if (record.id === current?.id) item.setAttribute("aria-current", "true");
            list.append(item);
        }
        if (!records.length) list.textContent = "No conversations";
    }

    function reset(isTemporary = false) {
        selection++;
        reading = false;
        current = null;
        temporary = isTemporary;
        temporaryHistory = [];
        editIndex = null;
        prompt.value = "";
        find("externalConsent").checked = false;
        status.textContent = isTemporary
            ? "Temporary history stays in this tab. It clears when you leave or reload." : "";
        render();
        report(refreshList());
        prompt.focus();
    }

    async function openConversation(id) {
        const version = ++selection;
        reading = true;
        syncComposer();
        try {
            const record = await readJson(`${api}/conversations/${id}`);
            if (version !== selection) return;
            current = record;
            temporary = false;
            editIndex = null;
            prompt.value = "";
            find("externalConsent").checked = false;
            status.textContent = current.archived ? "This conversation is archived." : "";
            render();
            await refreshList();
        } finally {
            if (version === selection) {
                reading = false;
                syncComposer();
            }
        }
    }

    async function branch(through) {
        const branch = await readJson(conversationUrl() + "/branch", {method: "POST", data: {through}});
        await openConversation(branch.id);
        status.textContent = "Branch created.";
    }

    async function generate(action, message) {
        if (controller || reading || current?.archived || !models.length) return;
        if (!find("externalConsent").reportValidity()) return;

        const abort = new AbortController();
        controller = abort;
        syncComposer();
        status.textContent = "Waiting for the model…";
        let succeeded = false;

        try {
            if (!current && !temporary) {
                current = await readJson(api + "/conversations", {method: "POST", signal: abort.signal});
            }

            const previous = temporary ? temporaryHistory : current.messages;
            let prefix = previous;
            if (action === "regenerate") prefix = previous.slice(0, -1);
            if (action === "edit") prefix = previous.slice(0, editIndex);
            const pending = action === "regenerate" ? prefix : [...prefix, {role: "user", content: message}];
            find("welcome").hidden = true;
            view.replaceChildren();
            pending.forEach((item, index) => renderMessage(item, index, pending.length, false));
            const target = renderMessage({role: "assistant", content: ""}, 0, 0, false);

            const url = temporary ? api + "/temporary" : conversationUrl() + "/generate";
            const shared = {
                model: model.value,
                consent: find("externalConsent").checked,
                billing_consent: find("billingConsent").checked
            };
            const data = temporary ? {message, history: previous, ...shared} : {
                revision: current.revision, action, message, index: editIndex, ...shared
            };
            const response = await request(url, {method: "POST", data, signal: abort.signal});
            const reader = response.body.pipeThrough(new TextDecoderStream()).getReader();
            let buffer = "";
            try {
                while (true) {
                    const {value, done} = await reader.read();
                    if (done) break;
                    buffer += value;
                    const lines = buffer.split("\n");
                    buffer = lines.pop();
                    for (const line of lines.filter(Boolean)) {
                        const event = JSON.parse(line);
                        if (event.type === "error") throw new Error(event.message);
                        if (event.type === "model") {
                            target.label.textContent = labels[event.provider] || "ResearchMind";
                            status.textContent = "Generating response…";
                        }
                        if (event.type === "delta") {
                            target.text.append(document.createTextNode(event.text));
                            const viewport = find("messageView");
                            viewport.scrollTop = viewport.scrollHeight;
                        }
                        if (event.type === "result") {
                            if (temporary) temporaryHistory = event.messages;
                            else current = event.conversation;
                            succeeded = true;
                        }
                    }
                }
            } finally {
                await reader.cancel().catch(() => {});
                reader.releaseLock();
            }
            if (!succeeded) throw new Error("Connection ended before the answer was saved.");
            prompt.value = "";
            editIndex = null;
            status.textContent = temporary ? "Temporary history stays in this tab." : "";
        } catch (error) {
            status.textContent = abort.signal.aborted ? "Generation stopped." : error.message;
        } finally {
            controller = null;
            render();
            report(refreshList());
        }
    }

    find("chatForm").addEventListener("submit", event => {
        event.preventDefault();
        const message = prompt.value.trim();
        if (message) report(generate(editIndex === null ? "send" : "edit", message));
    });
    find("newChat").addEventListener("click", () => reset());
    find("temporaryChat").addEventListener("click", () => reset(true));
    find("stopChat").addEventListener("click", () => controller?.abort());
    find("cancelEdit").addEventListener("click", () => { editIndex = null; prompt.value = ""; syncComposer(); });
    find("chatSearch").addEventListener("input", () => {
        clearTimeout(searchTimer);
        searchTimer = setTimeout(() => report(refreshList()), 250);
    });
    find("showArchived").addEventListener("change", () => report(refreshList()));
    model.addEventListener("change", () => {
        find("externalConsent").checked = false;
        modelConsent();
    });

    async function change(fields) {
        current = await readJson(conversationUrl(), {
            method: "PATCH", data: {revision: current.revision, ...fields}
        });
        find("chatActions").open = false;
        status.textContent = current.archived ? "Conversation archived." : "";
        render();
        await refreshList();
    }

    find("archiveChat").addEventListener("click", () => report(change({archived: !current.archived})));
    function showDialog(isRename) {
        dialog.returnValue = "cancel";
        const id = current.id;
        find("dialogTitle").textContent = isRename ? "Rename conversation" : "Delete conversation";
        find("dialogText").textContent = isRename ? "" : "The messages in this conversation will be permanently deleted.";
        find("renameField").hidden = !isRename;
        find("newTitle").required = isRename;
        find("newTitle").value = isRename ? current.title : "";
        find("confirmAction").textContent = isRename ? "Save title" : "Delete";
        dialog.addEventListener("close", () => {
            if (dialog.returnValue !== "confirm" || current?.id !== id) return;
            if (isRename) {
                const title = find("newTitle").value.trim();
                if (title) report(change({title}));
            } else {
                report(request(conversationUrl(), {method: "DELETE"}).then(() => reset()));
            }
        }, {once: true});
        dialog.showModal();
    }
    find("renameChat").addEventListener("click", () => showDialog(true));
    find("deleteChat").addEventListener("click", () => showDialog(false));

    find("openMemory").addEventListener("click", () => report((async () => {
        const memory = await readJson(api + "/memory");
        memoryRevision = memory.revision;
        find("enableMemory").checked = memory.enabled;
        find("memoryNotes").value = memory.notes.join("\n");
        find("memoryStatus").textContent = "";
        if (!memoryDialog.open) memoryDialog.showModal();
    })()));
    find("closeMemory").addEventListener("click", () => memoryDialog.close());
    find("memoryForm").addEventListener("submit", async event => {
        event.preventDefault();
        const notes = find("memoryNotes").value.split("\n").map(note => note.trim()).filter(Boolean);
        const feedback = find("memoryStatus");
        if (notes.length > 20 || notes.some(note => note.length > 500)) {
            feedback.textContent = "Use up to 20 notes of 500 characters each.";
            return;
        }
        const save = find("saveMemory");
        save.disabled = true;
        try {
            await readJson(api + "/memory", {method: "PUT", data: {
                revision: memoryRevision, enabled: find("enableMemory").checked, notes
            }});
            memoryDialog.close();
            status.textContent = "Memory settings saved.";
        } catch (error) {
            feedback.textContent = error.message;
        } finally {
            save.disabled = false;
        }
    });

    const keyProvider = find("keyProvider");
    let keyBusy = false;

    function selectedKeyPath() {
        const provider = keyProvider.value;

        if (!personalProviders.includes(provider)) {
            throw new Error("Personal provider unavailable.");
        }

        return api + "/keys/" + provider;
    }

    function setKeyBusy(busy) {
        keyBusy = busy;
        keyProvider.disabled = busy;
        find("saveKey").disabled = busy;
        find("removeKey").disabled = busy;
        find("closeKey").disabled = busy;
        find("keyInput").disabled = busy;
        find("keyConsent").disabled = busy;
    }

    function showKey(connection) {
        find("keyConnection").textContent = connection.masked
            ? "Connected key " + connection.masked
            : "No personal key connected.";

        find("removeKey").hidden = !connection.masked;
    }

    async function refreshKey() {
        const info = providerInfo[keyProvider.value];

        if (!info) return;

        find("providerNotice").textContent = info.notice;
        find("providerKeyLink").href = info.url;
        find("keyInput").value = "";
        find("keyConsent").checked = false;
        find("keyStatus").textContent = "";
        find("removeKey").hidden = true;
        find("keyConnection").textContent = "Checking connection...";

        setKeyBusy(true);

        try {
            showKey(await readJson(selectedKeyPath()));
        } catch (error) {
            find("keyConnection").textContent = "Connection status unavailable.";
            find("keyStatus").textContent = error.message;
        } finally {
            setKeyBusy(false);
        }
    }

    find("openPersonalKey").addEventListener("click", () => report((async () => {
        if (keyBusy || controller || !personalProviders.length) return;

        const previous = keyProvider.value;
        keyProvider.replaceChildren();

        for (const provider of personalProviders) {
            keyProvider.add(new Option(providerInfo[provider].name, provider));
        }

        if (personalProviders.includes(previous)) {
            keyProvider.value = previous;
        }

        if (!keyDialog.open) keyDialog.showModal();

        await refreshKey();
    })()));

    keyProvider.addEventListener("change", () => report(refreshKey()));

    keyDialog.addEventListener("cancel", event => {
        if (keyBusy) event.preventDefault();
    });

    keyDialog.addEventListener("close", () => {
        find("keyInput").value = "";
        find("keyConsent").checked = false;
    });

    find("closeKey").addEventListener("click", () => {
        if (!keyBusy) keyDialog.close();
    });

    find("keyForm").addEventListener("submit", async event => {
        event.preventDefault();

        if (keyBusy || !find("keyConsent").checked) return;

        const path = selectedKeyPath();
        const token = find("keyInput").value.trim();

        setKeyBusy(true);
        find("keyStatus").textContent = "Validating key...";

        try {
            const connection = await readJson(path, {
                method: "PUT",
                data: {
                    key: token,
                    validation_consent: find("keyConsent").checked
                }
            });

            showKey(connection);
            await loadModels();
            find("keyStatus").textContent = "Key validated and saved. Select its personal model to use it.";
        } catch (error) {
            find("keyStatus").textContent = error.message;
        } finally {
            find("keyInput").value = "";
            find("keyConsent").checked = false;
            setKeyBusy(false);
        }
    });

    find("removeKey").addEventListener("click", async () => {
        if (keyBusy) return;

        const path = selectedKeyPath();
        setKeyBusy(true);

        try {
            showKey(await readJson(path, {method: "DELETE"}));
            await loadModels();
            find("keyStatus").textContent = "Key disconnected.";
        } catch (error) {
            find("keyStatus").textContent = error.message;
        } finally {
            find("keyInput").value = "";
            find("keyConsent").checked = false;
            setKeyBusy(false);
        }
    });

    render();
    report(refreshList());
    report(loadModels());
})();
