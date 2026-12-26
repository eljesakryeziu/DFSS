// Mesazhi ruhet gjatë rifreskimit të faqes që pason çdo veprim.
const store = {
    get(key) { try { return sessionStorage.getItem(key); } catch { return null; } },
    set(key, value) { try { sessionStorage.setItem(key, value); } catch { /* pa ruajtje */ } },
    remove(key) { try { sessionStorage.removeItem(key); } catch { /* pa ruajtje */ } }
};

function showMessage(text, isError) {
    document.querySelector(".toast")?.remove();

    const toast = document.createElement("div");
    toast.className = isError ? "toast error" : "toast";
    toast.setAttribute("role", isError ? "alert" : "status");
    toast.textContent = text;
    document.body.append(toast);

    // Popover e vendos mesazhin mbi dritaren e hapur.
    if (toast.showPopover) {
        toast.popover = "manual";
        toast.showPopover();
    }

    setTimeout(() => toast.remove(), isError ? 8000 : 4000);
}

// Kërkesat që ndryshojnë të dhëna dërgojnë gjithmonë tokenin CSRF.
function dfssRequest(method, url, body) {
    const token = document.querySelector('meta[name="csrf-token"]').content;

    return fetch(url, {
        method: method,
        headers: { "X-CSRF-Token": token },
        body: body
    })
    .then(response => {
        if (response.status === 401) {
            window.location.href = "/auth/login";
            return;
        }

        return response.json().then(data => {
            if (!response.ok) {
                showMessage(data.error, true);
                return;
            }

            store.set("dfss-message", data.message);
            window.location.reload();
        });
    })
    .catch(() => showMessage("Kërkesa dështoi. Provojeni përsëri.", true));
}

const savedMessage = store.get("dfss-message");

if (savedMessage) {
    store.remove("dfss-message");
    showMessage(savedMessage, false);
}

// Dosja që po menaxhohet mbetet e hapur pas rifreskimit.
document.querySelectorAll("details[id]").forEach(details => {
    details.open = store.get("dfss-open") === details.id;
    details.addEventListener("toggle", () => {
        if (details.open) {
            store.set("dfss-open", details.id);
        } else if (store.get("dfss-open") === details.id) {
            store.remove("dfss-open");
        }
    });
});

// <form data-api method="POST" action="...">
document.addEventListener("submit", event => {
    const form = event.target;

    if (!form.hasAttribute("data-api")) {
        return;
    }

    event.preventDefault();

    const data = new FormData(form);
    const megabytes = form.querySelector("[data-megabytes]");

    if (megabytes) {
        data.set("value", String(Math.round(Number(megabytes.value) * 1e6)));
    }

    const button = form.querySelector('button[type="submit"]');
    const label = button.textContent;
    button.disabled = true;
    button.textContent = button.dataset.busy || label;

    dfssRequest("POST", form.action, data).finally(() => {
        button.disabled = false;
        button.textContent = label;
    });
});

document.addEventListener("click", event => {
    const button = event.target.closest("button");

    if (!button) {
        return;
    }

    const { open, post, confirm: question } = button.dataset;

    if (open) {
        document.getElementById(open).showModal();
    } else if ("close" in button.dataset) {
        button.closest("dialog").close();
    } else if (post) {
        dfssRequest("POST", post);
    } else if (button.dataset.delete && confirm(question)) {
        dfssRequest("DELETE", button.dataset.delete);
    }
});
