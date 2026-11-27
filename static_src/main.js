import "./main.css";
import Alpine from "alpinejs";
import htmx from "htmx.org";
import { createOrb } from "./orb.js";
import { initTilt } from "./tilt.js";

window.Alpine = Alpine;
window.htmx = htmx;

// Mic demo state machine (Alpine). The browser permission prompt appears only on click.
document.addEventListener("alpine:init", () => {
  Alpine.data("orbDemo", () => ({
    orb: null, on: false, status: "", error: "",
    init() {
      const canvas = this.$refs.canvas;
      this.orb = createOrb(canvas, { onFallback: () => canvas.classList.add("hidden") });
      window.addEventListener("orb:mic-stopped", () => { this.on = false; this.status = "Microphone off."; });
    },
    async toggle() {
      this.error = "";
      if (this.on) { this.orb.disableMic(); return; }
      try {
        await this.orb.enableMic();
        this.on = true;
        this.status = "Listening. Say a sentence and watch the orb. Nothing is recorded or uploaded.";
      } catch (e) {
        this.on = false;
        this.error = e?.name === "NotFoundError"
          ? "No microphone found. Connect one and try again."
          : "Microphone access is blocked. Enable it in your browser's site settings, or keep exploring without it.";
      }
    },
  }));
});

// Auth pages: the orb is decoration and gives a small nudge as the person types.
document.addEventListener("alpine:init", () => {
  Alpine.data("orbBackdrop", () => ({
    orb: null,
    init() {
      const c = this.$refs.canvas;
      this.orb = createOrb(c, { onFallback: () => c.classList.add("hidden") });
    },
    pulse(a = 0.22) { this.orb?.pulse(a); },
  }));
});

Alpine.start();
initTilt();

const appLayout = document.getElementById("app-layout");
const sidebarToggle = document.getElementById("sidebar-toggle");
if (appLayout && sidebarToggle) {
  const storageKey = "speakup.sidebar-collapsed";
  function setSidebarCollapsed(collapsed, persist = false) {
    appLayout.dataset.sidebarCollapsed = String(collapsed);
    sidebarToggle.setAttribute("aria-expanded", String(!collapsed));
    sidebarToggle.setAttribute("aria-label", collapsed ? "Expand sidebar" : "Collapse sidebar");
    sidebarToggle.querySelector(".nav-label").textContent = collapsed
      ? "Expand sidebar"
      : "Collapse sidebar";
    if (persist) {
      try {
        localStorage.setItem(storageKey, String(collapsed));
      } catch (error) {
        console.warn("Unable to save the sidebar preference.", error);
      }
    }
  }
  try {
    setSidebarCollapsed(localStorage.getItem(storageKey) === "true");
  } catch (error) {
    console.warn("Unable to read the sidebar preference.", error);
  }
  sidebarToggle.addEventListener("click", () => {
    setSidebarCollapsed(appLayout.dataset.sidebarCollapsed !== "true", true);
  });
}

const mobileMenu = document.getElementById("mobile-menu");
const menuButtons = [
  document.getElementById("menu-open"),
  document.getElementById("bottom-menu-open"),
].filter(Boolean);
if (mobileMenu) {
  menuButtons.forEach((button) => {
    button.addEventListener("click", () => {
      if (!mobileMenu.open) mobileMenu.showModal();
    });
  });
  document.getElementById("menu-close")?.addEventListener("click", () => mobileMenu.close());
  mobileMenu.addEventListener("close", () => {
    menuButtons.forEach((button) => button.setAttribute("aria-expanded", "false"));
  });
  mobileMenu.addEventListener("click", (event) => {
    if (event.target === mobileMenu) mobileMenu.close();
  });
  menuButtons.forEach((button) => {
    button.addEventListener("click", () => button.setAttribute("aria-expanded", "true"));
  });
}

document.querySelectorAll(".toast").forEach((toast) => {
  const dismiss = () => toast.remove();
  toast.querySelector(".toast-close")?.addEventListener("click", dismiss);
  window.setTimeout(dismiss, 5000);
});

document.getElementById("timezone-detect")?.addEventListener("click", () => {
  const input = document.getElementById("id_timezone");
  const status = document.getElementById("timezone-status");
  try {
    const zone = Intl.DateTimeFormat().resolvedOptions().timeZone;
    if (!zone) throw new Error("The browser did not provide a time zone.");
    input.value = zone;
    status.textContent = `Using ${zone}.`;
  } catch (error) {
    status.textContent = "Could not detect your device’s time zone. You can enter it above.";
    console.warn("Unable to detect the device time zone.", error);
  }
});

const resetDialog = document.getElementById("settings-reset-dialog");
document.getElementById("settings-reset-open")?.addEventListener("click", () => {
  resetDialog?.showModal();
  document.getElementById("settings-reset-cancel")?.focus();
});
document.getElementById("settings-reset-cancel")?.addEventListener("click", () => resetDialog?.close());

function showRecentSessionsError(event) {
  const target = event.detail?.target;
  if (!target || target.id !== "recent-sessions") return;
  const template = document.getElementById("recent-sessions-error");
  if (template) target.replaceChildren(template.content.cloneNode(true));
  target.setAttribute("aria-busy", "false");
}
document.body.addEventListener("htmx:responseError", showRecentSessionsError);
document.body.addEventListener("htmx:sendError", showRecentSessionsError);
document.body.addEventListener("htmx:afterSettle", (event) => {
  if (event.detail?.target?.id === "recent-sessions") {
    event.detail.target.setAttribute("aria-busy", "false");
  }
});
document.body.addEventListener("click", (event) => {
  if (!event.target.closest("[data-retry-recent]")) return;
  const target = document.getElementById("recent-sessions");
  if (target) {
    target.setAttribute("aria-busy", "true");
    htmx.ajax("GET", target.getAttribute("hx-get"), { target, swap: "innerHTML" });
  }
});
