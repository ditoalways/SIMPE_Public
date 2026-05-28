document.addEventListener("DOMContentLoaded", () => {
    const toolbar = document.querySelector("[data-admin-toolbar]");
    if (!toolbar) return;

    const closeAll = () => {
        toolbar.querySelectorAll(".admin-dropdown").forEach((panel) => {
            panel.hidden = true;
        });
        toolbar.querySelectorAll(".admin-icon-btn[aria-controls]").forEach((btn) => {
            btn.setAttribute("aria-expanded", "false");
        });
    };

    const togglePanel = (btn) => {
        const panelId = btn.getAttribute("aria-controls");
        const panel = panelId ? document.getElementById(panelId) : null;
        if (!panel) return;
        const willOpen = panel.hidden;
        closeAll();
        if (willOpen) {
            panel.hidden = false;
            btn.setAttribute("aria-expanded", "true");
        }
    };

    toolbar.querySelectorAll(".admin-icon-btn[aria-controls]").forEach((btn) => {
        btn.addEventListener("click", (e) => {
            e.stopPropagation();
            togglePanel(btn);
        });
    });

    document.addEventListener("click", (e) => {
        if (!toolbar.contains(e.target)) {
            closeAll();
        }
    });
});
