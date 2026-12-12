/**
 * University list page: shorten long e-mails / URLs on the cards and keep the
 * full value in the title tooltip. (Moved out of an inline <script>.)
 */
export function initTruncateLinks() {
  // --- Логіка урізання тексту ---
  const charLimit = 22;
  const itemsToTruncate = document.querySelectorAll('.js-truncate-link');

  itemsToTruncate.forEach(item => {
    const originalText = item.textContent.trim();
    if (originalText.length > charLimit) {
      item.textContent = originalText.substring(0, charLimit) + '...';
      item.setAttribute('title', originalText);
    }
  });
}
