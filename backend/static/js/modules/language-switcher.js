/**
 * EN / UA switch. Every element with data-en + data-ua gets the text of the
 * chosen language.
 *
 * Security: the text is written with textContent, never as HTML, because the
 * attributes hold content typed by people (program names, feedback, ...).
 * Only elements marked data-i18n-html (FAQ answers with line breaks, search
 * highlights) get innerHTML; for those the server escapes the value twice.
 */
const STORAGE_KEY = "lang";
const SUPPORTED = ["en", "ua"];
let currentLang = "en";

function storedLang() {
  try {
    const value = localStorage.getItem(STORAGE_KEY);
    return SUPPORTED.includes(value) ? value : "en";
  } catch {
    return "en"; // storage blocked (private mode, strict settings)
  }
}

export function getCurrentLang() {
  return currentLang;
}

/** "uk\nen" server messages -> the line for the current language. */
export function pickMessage(message) {
  const lines = String(message || "").split("\n").filter(Boolean);
  if (lines.length < 2) return lines[0] || "";
  return currentLang === "ua" ? lines[0] : lines[lines.length - 1];
}

export function translateElement(el, lang = currentLang) {
  if (!el || el.nodeType !== Node.ELEMENT_NODE) return;
  if (!el.hasAttribute("data-en") || !el.hasAttribute("data-ua")) return;
  const translation = el.getAttribute(`data-${lang}`);
  if (!translation) return;

  if (el.tagName === "INPUT" || el.tagName === "TEXTAREA") {
    el.placeholder = translation;
  } else if (el.hasAttribute("data-i18n-html")) {
    if (el.innerHTML !== translation) el.innerHTML = translation;
  } else if (el.textContent !== translation) {
    el.textContent = translation;
  }
}

function translateTree(root, lang) {
  if (root.nodeType !== Node.ELEMENT_NODE) return;
  translateElement(root, lang);
  root.querySelectorAll("[data-en][data-ua]").forEach((el) => translateElement(el, lang));
}

function applyLang(lang) {
  currentLang = SUPPORTED.includes(lang) ? lang : "en";
  document.documentElement.lang = currentLang === "ua" ? "uk" : "en";
  translateTree(document.body, currentLang);

  document.querySelectorAll(".js-switch-button").forEach((button) => {
    const active = button.dataset.lang === currentLang;
    button.classList.toggle("active", active);
    button.setAttribute("aria-pressed", String(active));
  });

  try {
    localStorage.setItem(STORAGE_KEY, currentLang);
  } catch {
    /* ignore */
  }
  document.dispatchEvent(new CustomEvent("languagechange", { detail: { lang: currentLang } }));
}

export function initLanguageSwitcher() {
  document.querySelectorAll(".js-switch-button").forEach((button) => {
    button.addEventListener("click", () => applyLang(button.dataset.lang));
  });

  applyLang(storedLang());

  // Content added or relabelled later (custom selects, FAQ toggles, ...)
  const observer = new MutationObserver((mutations) => {
    for (const mutation of mutations) {
      if (mutation.type === "attributes") {
        translateElement(mutation.target, currentLang);
      } else {
        mutation.addedNodes.forEach((node) => translateTree(node, currentLang));
      }
    }
  });
  observer.observe(document.body, {
    childList: true,
    subtree: true,
    attributes: true,
    attributeFilter: ["data-en", "data-ua"],
  });
}
