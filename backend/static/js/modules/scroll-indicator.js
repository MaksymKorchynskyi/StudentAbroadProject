/**
 * Page-wide navigation helpers: hero "scroll down" arrow, footer "back to
 * top", smooth in-page anchors, active menu item and "Go back" links.
 */
function smoothTo(target) {
  target.scrollIntoView({ behavior: "smooth", block: "start" });
}

export function initScrollIndicator() {
  // Hero arrow on the home page (a div with role="button")
  const scrollIndicator = document.querySelector(".scroll-indicator");
  if (scrollIndicator) {
    const scrollToAbout = (event) => {
      event.preventDefault();
      const aboutSection = document.querySelector("#about-us-section");
      if (aboutSection) smoothTo(aboutSection);
    };
    scrollIndicator.addEventListener("click", scrollToAbout);
    scrollIndicator.addEventListener("keydown", (event) => {
      if (event.key === "Enter" || event.key === " ") scrollToAbout(event);
    });
  }

  // Footer "back to top"
  document.querySelectorAll(".footer__scroll-indicator").forEach((indicator) => {
    indicator.addEventListener("click", (event) => {
      event.preventDefault();
      window.scrollTo({ top: 0, behavior: "smooth" });
    });
  });

  // Highlight the menu item of the current page
  document.querySelectorAll(".header__menu a, .footer__menu a").forEach((link) => {
    if (link.getAttribute("href")?.startsWith("#")) return;
    const path = new URL(link.href, window.location.href).pathname;
    // "About us" points to the home page; it was never highlighted there.
    if (path === "/") return;
    if (path === window.location.pathname) {
      link.classList.add("active");
    }
  });

  // Smooth scrolling for in-page anchors
  document.querySelectorAll('a[href^="#"]').forEach((anchor) => {
    if (anchor.closest(".footer__scroll-indicator")) return; // handled above
    anchor.addEventListener("click", (event) => {
      const href = anchor.getAttribute("href");
      if (href === "#") {
        event.preventDefault();
        window.scrollTo({ top: 0, behavior: "smooth" });
        return;
      }
      let target = null;
      try {
        target = document.querySelector(href);
      } catch {
        return; // not a valid selector: let the browser handle it
      }
      if (target) {
        event.preventDefault();
        smoothTo(target);
      }
    });
  });

  // "Go back": return to the previous page of this site, else follow the link
  document.querySelectorAll("a[data-history-back]").forEach((link) => {
    link.addEventListener("click", (event) => {
      let sameSite = false;
      try {
        sameSite = Boolean(document.referrer) &&
          new URL(document.referrer).origin === window.location.origin;
      } catch {
        sameSite = false;
      }
      if (sameSite && window.history.length > 1) {
        event.preventDefault();
        window.history.back();
      }
    });
  });

  // Touch feedback on buttons
  document.querySelectorAll(".btn").forEach((button) => {
    button.addEventListener("touchstart", () => button.classList.add("hover"), { passive: true });
    button.addEventListener("touchend", () => button.classList.remove("hover"), { passive: true });
  });
}
