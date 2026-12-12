// Entry point for every page. Module file names are content-hashed by
// collectstatic (ManifestStaticFilesStorage), so no ?v= cache busting.
import { initLanguageSwitcher } from "./modules/language-switcher.js";
import { initProgramListFilters } from "./modules/program-list-filters.js";
import { initTruncateLinks } from "./modules/truncate-links.js";
import { initScrollIndicator } from "./modules/scroll-indicator.js";
import { initCustomSelects } from "./modules/custom-select.js";
import { initCountryFilter } from "./modules/country-filter.js";
import { initFAQ } from "./modules/faq.js";
import { initSlider } from "./modules/slider-mobile.js";
import { burgerMenu } from "./modules/burger-menu.js";
import { initShareForm } from "./modules/share-form.js";

function run(name, init) {
  try {
    init();
  } catch (error) {
    // One broken widget must not stop the rest of the page
    console.error(`${name} failed:`, error);
  }
}

function start() {
  run("language switcher", initLanguageSwitcher);
  // These two used to be inline scripts that ran before the widgets below
  run("program list filters", initProgramListFilters);
  run("truncate links", initTruncateLinks);
  run("scroll indicator", initScrollIndicator);
  run("custom selects", initCustomSelects);
  run("country filter", initCountryFilter);
  run("slider", initSlider);
  run("burger menu", burgerMenu);
  run("faq", initFAQ);
  run("share form", initShareForm);
}

if (document.readyState === "loading") {
  document.addEventListener("DOMContentLoaded", start);
} else {
  start();
}
