/**
 * Program list page: home-university / level filters, the filter search box
 * and the desktop "Show more" pagination. (Moved out of an inline <script>
 * so the page works under the Content-Security-Policy.)
 */
export function initProgramListFilters() {
  if (!document.getElementById("program-list-container")) return;

  const homeUniCheckboxes = document.querySelectorAll('#home-uni-filters input[type="checkbox"]');
  const levelCheckboxes = document.querySelectorAll('#level-filters input[type="checkbox"]');

  // Desktop elements
  const programCardsDesktop = document.querySelectorAll('.program-card:not(.no-results-message):not(#no-filter-results)');
  const noResultsMsgDesktop = document.getElementById('no-filter-results');

  // Mobile elements
  const programCardsMobile = document.querySelectorAll('.program-card-m:not(#no-filter-results-mobile)');
  const noResultsMsgMobile = document.getElementById('no-filter-results-mobile');

  const searchInput = document.querySelector('.country-search-box__input');

  // --- Show More Pagination (desktop only) ---
  const ITEMS_PER_PAGE = 7;
  let visibleCount = ITEMS_PER_PAGE;
  const showMoreBtn = document.getElementById('show-more-program-btn');

  function applyPagination() {
    // Collect desktop cards that pass the current filter
    const matchingCards = Array.from(programCardsDesktop).filter(
      c => c.dataset.filteredOut !== 'true'
    );

    // Apply pagination: show first `visibleCount`, hide the rest
    matchingCards.forEach((card, index) => {
      if (index < visibleCount) {
        card.style.display = 'flex';
      } else {
        card.style.display = 'none';
      }
    });

    // Show/hide button
    if (showMoreBtn) {
      if (visibleCount >= matchingCards.length) {
        showMoreBtn.style.display = 'none';
      } else {
        showMoreBtn.style.display = '';
      }
    }
  }

  // 1. Logic for Home Uni Checkboxes
  homeUniCheckboxes.forEach(cb => {
    cb.addEventListener('change', applyFilters);
  });

  // 2. Logic for Level Checkboxes
  levelCheckboxes.forEach(cb => {
    cb.addEventListener('change', applyFilters);
  });

  // 3. Simple Search in Filter List
  if (searchInput) {
    searchInput.addEventListener('input', function (e) {
      const term = e.target.value.toLowerCase();
      const labels = document.querySelectorAll('#home-uni-filters label');
      labels.forEach(label => {
        const text = label.textContent.toLowerCase();
        if (text.includes(term)) {
          label.style.display = 'block';
        } else {
          label.style.display = 'none';
        }
      });
    });
  }

  // 4. Main Filter Function
  function applyFilters() {
    // Collect selected filters
    const checkedHomeUnis = Array.from(homeUniCheckboxes)
      .filter(cb => cb.checked)
      .map(cb => cb.value);

    const checkedLevels = Array.from(levelCheckboxes)
      .filter(cb => cb.checked)
      .map(cb => cb.value.toLowerCase());

    const hasActiveFilters = checkedHomeUnis.length > 0 || checkedLevels.length > 0;

    // --- FILTER DESKTOP (mark with data attribute, pagination handles display) ---
    let visibleCountDesktop = 0;
    programCardsDesktop.forEach(card => {
      if (shouldShowCard(card, checkedHomeUnis, checkedLevels)) {
        card.dataset.filteredOut = 'false';
        visibleCountDesktop++;
      } else {
        card.dataset.filteredOut = 'true';
        card.style.display = 'none';
      }
    });

    // Reset pagination when filter changes
    visibleCount = ITEMS_PER_PAGE;
    applyPagination();

    if (noResultsMsgDesktop) {
      if (programCardsDesktop.length === 0) {
        noResultsMsgDesktop.style.display = 'none';
      } else {
        noResultsMsgDesktop.style.display = visibleCountDesktop === 0 ? 'flex' : 'none';
      }
    }

    // --- FILTER MOBILE ---
    let visibleCountMobile = 0;
    programCardsMobile.forEach(card => {
      if (shouldShowCard(card, checkedHomeUnis, checkedLevels)) {
        card.style.display = 'block';
        visibleCountMobile++;
      } else {
        card.style.display = 'none';
      }
    });

    if (noResultsMsgMobile) {
      if (programCardsMobile.length === 0) {
        noResultsMsgMobile.style.display = 'none';
      } else {
        noResultsMsgMobile.style.display = visibleCountMobile === 0 ? 'block' : 'none';
      }
    }

    // Сповіщаємо слайдер про зміну фільтра
    setTimeout(() => {
      document.dispatchEvent(new CustomEvent('filter-changed'));
    }, 10);
  }

  // Helper function to check if card matches filters
  function shouldShowCard(card, checkedHomeUnis, checkedLevels) {
    const cardHomeId = card.getAttribute('data-home-id');
    const cardLevel = card.getAttribute('data-level').toLowerCase();

    let homeMatch = false;
    if (checkedHomeUnis.length === 0) {
      homeMatch = true;
    } else {
      if (checkedHomeUnis.includes(cardHomeId)) homeMatch = true;
    }

    let levelMatch = false;
    if (checkedLevels.length === 0) {
      levelMatch = true;
    } else {
      if (checkedLevels.includes(cardLevel)) levelMatch = true;
    }

    return homeMatch && levelMatch;
  }

  // Show More button click handler
  if (showMoreBtn) {
    showMoreBtn.addEventListener('click', function () {
      visibleCount += ITEMS_PER_PAGE;
      applyPagination();
    });
  }

  // Initial run - apply filters and pagination on page load
  applyFilters();
}
