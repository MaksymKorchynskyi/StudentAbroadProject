/**
 * "Share my program" form: client-side checks, Cloudflare Turnstile token,
 * submission as JSON and readable, bilingual error messages.
 * The server (programs.views.share_program_page) re-checks everything.
 */
import { getCurrentLang, pickMessage } from "./language-switcher.js";

// Server field name -> id of the element to highlight
const FIELD_ELEMENTS = {
  program_name: "program-name",
  inviting_uni_text: "inviting-uni-input",
  inviting_uni_details: "inviting-uni-details",
  home_uni_text: "home-uni-input",
  home_uni_details: "home-uni-details",
  faculty: "faculty-input",
  faculty_details: "faculty-details",
  level: "level-input",
  level_details: "level-details",
  feedback: "feedback-input",
  user_name: "user-name-input",
};

const TEXT = {
  required: {
    en: "Please fill in the highlighted fields.",
    ua: "Заповни, будь ласка, виділені поля.",
  },
  turnstile: {
    en: "Please wait for the security check above the button to finish, then submit again.",
    ua: "Зачекай, поки завершиться перевірка безпеки над кнопкою, і надішли форму ще раз.",
  },
  server: {
    en: "Server error. Please refresh the page and try again.",
    ua: "Помилка сервера. Онови сторінку та спробуй ще раз.",
  },
  network: {
    en: "Connection error. Check your internet connection and try again.",
    ua: "Помилка з'єднання. Перевір інтернет і спробуй ще раз.",
  },
  sending: { en: "Submitting...", ua: "Відправляємо..." },
};

const t = (key) => TEXT[key][getCurrentLang() === "ua" ? "ua" : "en"];
const byId = (id) => document.getElementById(id);
const value = (id) => (byId(id)?.value || "").trim();

/** Selected option of a searchable select, matched in either language. */
function findOption(listId, inputValue) {
  const list = byId(listId);
  if (!list || !inputValue) return null;
  const wanted = inputValue.trim().toLowerCase();
  return (
    Array.from(list.querySelectorAll(".custom-select-option[data-id]")).find((option) =>
      [option.textContent, option.dataset.en, option.dataset.ua]
        .filter(Boolean)
        .some((label) => label.trim().toLowerCase() === wanted),
    ) || null
  );
}

function turnstileToken(form) {
  const field = form.querySelector('[name="cf-turnstile-response"]');
  if (field && field.value) return field.value;
  try {
    return window.turnstile?.getResponse() || "";
  } catch {
    return "";
  }
}

function resetTurnstile() {
  try {
    window.turnstile?.reset();
  } catch {
    /* widget not rendered */
  }
}

export function initShareForm() {
  const form = byId("share-program-form");
  if (!form) return;

  const submitButton = byId("final-submit-btn");
  const errorBox = byId("form-error");
  const hasTurnstile = Boolean(form.querySelector(".cf-turnstile"));

  const showError = (message, fieldName) => {
    errorBox.textContent = message;
    errorBox.hidden = false;
    const element = fieldName && byId(FIELD_ELEMENTS[fieldName]);
    if (element) {
      element.classList.add("input-error");
      element.focus({ preventScroll: true });
      element.scrollIntoView({ behavior: "smooth", block: "center" });
    } else {
      errorBox.scrollIntoView({ behavior: "smooth", block: "center" });
    }
  };

  const clearError = () => {
    errorBox.hidden = true;
    errorBox.textContent = "";
  };

  // Enter in a one-line field must not send the form by accident
  form.addEventListener("keydown", (event) => {
    if (event.key === "Enter" && event.target.tagName === "INPUT") event.preventDefault();
  });

  form.querySelectorAll("input, textarea").forEach((input) => {
    const reset = () => input.classList.remove("input-error");
    input.addEventListener("input", reset);
    input.addEventListener("change", reset);
  });

  let sending = false;
  form.addEventListener("submit", async (event) => {
    event.preventDefault();
    if (sending) return;
    clearError();

    // 1. Required fields (the "+" details box can stand in for the select)
    const detailsFor = {
      "inviting-uni-input": "inviting-uni-details",
      "faculty-input": "faculty-details",
      "level-input": "level-details",
    };
    let valid = true;
    form.querySelectorAll("[data-required]").forEach((field) => {
      const ok = Boolean(field.value.trim()) || Boolean(detailsFor[field.id] && value(detailsFor[field.id]));
      field.classList.toggle("input-error", !ok);
      if (!ok) valid = false;
    });
    if (!valid) {
      showError(t("required"));
      return;
    }

    const token = hasTurnstile ? turnstileToken(form) : "";
    if (hasTurnstile && !token) {
      showError(t("turnstile"));
      return;
    }

    // 2. Payload
    const payload = {
      program_name: value("program-name"),
      inviting_uni_details: value("inviting-uni-details"),
      home_uni_details: value("home-uni-details"),
      faculty: value("faculty-input"),
      faculty_details: value("faculty-details"),
      level: value("level-input"),
      level_details: value("level-details"),
      feedback: value("feedback-input"),
      user_name: value("user-name-input"),
      form_token: value("form-token"),
      website: byId("website")?.value || "",
      cf_turnstile_token: token,
    };
    const inviting = findOption("inviting-uni-list", value("inviting-uni-input"));
    if (inviting) payload.inviting_uni_id = inviting.dataset.id;
    else payload.inviting_uni_text = value("inviting-uni-input");
    const home = findOption("home-uni-list", value("home-uni-input"));
    if (home) payload.home_uni_id = home.dataset.id;
    else payload.home_uni_text = value("home-uni-input");

    // 3. Send
    sending = true;
    const originalLabel = submitButton.textContent;
    submitButton.disabled = true;
    submitButton.textContent = t("sending");
    const finish = () => {
      sending = false;
      submitButton.disabled = false;
      submitButton.textContent = originalLabel;
    };

    let response;
    try {
      response = await fetch(window.location.pathname, {
        method: "POST",
        headers: {
          "Content-Type": "application/json",
          "X-CSRFToken": form.querySelector('[name="csrfmiddlewaretoken"]')?.value || "",
        },
        credentials: "same-origin",
        body: JSON.stringify(payload),
      });
    } catch {
      finish();
      resetTurnstile();
      showError(t("network"));
      return;
    }

    let result = null;
    try {
      result = await response.json();
    } catch {
      result = null; // HTML error page from nginx / Cloudflare
    }

    if (response.ok && result?.status === "success") {
      window.location.href = form.dataset.confirmationUrl;
      return;
    }

    finish();
    // A used or rejected Turnstile token cannot be sent again
    if (!response.ok && response.status !== 400) resetTurnstile();
    if (result?.message) {
      showError(pickMessage(result.message), result.field);
    } else {
      showError(t("server"));
    }
  });
}
