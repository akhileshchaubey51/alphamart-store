// Storefront Interactive Engine (Cart, Wishlist, Compare, Search, AI Assistant, Toasts)
window.VSK = (function () {
  function getCookie(name) {
    const value = `; ${document.cookie}`;
    const parts = value.split(`; ${name}=`);
    if (parts.length === 2) return parts.pop().split(';').shift();
    return '';
  }

  function openLoginModal(customMsg = null, nextUrl = null) {
    const modal = document.getElementById('auth-required-modal');
    const msgEl = document.getElementById('auth-required-msg');
    const loginLink = document.getElementById('auth-required-login-link');
    const regLink = document.getElementById('auth-required-reg-link');
    if (modal) {
      if (msgEl && customMsg) {
        msgEl.textContent = customMsg;
      }
      const nextTarget = nextUrl || (window.location.pathname + window.location.search);
      if (loginLink) loginLink.href = `/account/login/?next=${encodeURIComponent(nextTarget)}`;
      if (regLink) regLink.href = `/account/register/?next=${encodeURIComponent(nextTarget)}`;
      modal.classList.remove('hidden');
      if (window.lucide) window.lucide.createIcons();
      return;
    }
    showToast(customMsg || 'Please login first to continue.', 'info');
    setTimeout(() => {
      window.location.href = `/account/login/?next=${encodeURIComponent(window.location.pathname + window.location.search)}`;
    }, 600);
  }

  function closeLoginModal() {
    const modal = document.getElementById('auth-required-modal');
    if (modal) modal.classList.add('hidden');
  }

  function requireAuth(customMsg = 'Please login first to continue shopping and manage your account.') {
    if (window.VSK_IS_AUTH) return true;
    openLoginModal(customMsg);
    return false;
  }

  async function apiFetch(url, options = {}) {
    const headers = Object.assign(
      { 'Content-Type': 'application/json', 'X-CSRFToken': getCookie('csrftoken') },
      options.headers || {}
    );
    const resp = await fetch(url, Object.assign({ credentials: 'same-origin' }, options, { headers }));
    const data = await resp.json().catch(() => ({}));
    if (!resp.ok) {
      if ((resp.status === 401 || resp.status === 403) && !window.VSK_IS_AUTH) {
        openLoginModal('Please login first to continue using this feature.');
        const err = new Error('Please login first to continue.');
        err.isAuthError = true;
        throw err;
      }
      const friendly = data.detail || data.message || 'Something went wrong. Please check your input and try again.';
      throw new Error(friendly);
    }
    return data;
  }

  function showToast(message, type = 'success') {
    const stack = document.getElementById('toast-stack');
    if (!stack) return;
    const toast = document.createElement('div');
    const palette =
      type === 'error'
        ? 'bg-red-50 border-red-200 text-red-800'
        : type === 'info'
        ? 'bg-sky-50 border-sky-200 text-sky-900'
        : 'bg-green-50 border-green-200 text-green-900';
    toast.className = `pointer-events-auto flex items-center gap-3 px-4 py-3 rounded-xl border shadow-lg text-sm font-medium transition-all duration-300 ${palette}`;
    toast.innerHTML = `<span class="w-2 h-2 rounded-full ${
      type === 'error' ? 'bg-red-500' : type === 'info' ? 'bg-sky-500' : 'bg-green-600'
    }"></span><span>${escapeHtml(message)}</span>`;
    stack.appendChild(toast);
    setTimeout(() => {
      toast.style.opacity = '0';
      toast.style.transform = 'translateX(16px)';
      setTimeout(() => toast.remove(), 260);
    }, 3200);
  }

  function escapeHtml(str) {
    return String(str || '')
      .replace(/&/g, '&amp;')
      .replace(/</g, '&lt;')
      .replace(/>/g, '&gt;')
      .replace(/"/g, '&quot;');
  }

  function animateBadge(id, count) {
    const el = document.getElementById(id);
    if (!el) return;
    el.textContent = count;
    el.classList.remove('badge-pop');
    void el.offsetWidth;
    el.classList.add('badge-pop');
  }

  // Cart Drawer Management
  async function loadCartDrawer() {
    const body = document.getElementById('cart-drawer-body');
    if (!body) return;
    try {
      const data = await apiFetch('/api/cart/', { method: 'GET' });
      renderCartDrawer(data);
      animateBadge('nav-cart-count', data.item_count);
    } catch (e) {
      body.innerHTML = `<p class="text-sm text-red-500 p-4">${escapeHtml(e.message)}</p>`;
    }
  }

  function renderCartDrawer(data) {
    const body = document.getElementById('cart-drawer-body');
    const subtotalEl = document.getElementById('cart-drawer-subtotal');
    if (!body) return;

    if (!data.items || data.items.length === 0) {
      body.innerHTML = `
        <div class="text-center py-12 px-4">
          <div class="w-16 h-16 mx-auto mb-4 rounded-2xl bg-green-50 text-green-600 flex items-center justify-center">
            <i data-lucide="shopping-bag" class="w-8 h-8"></i>
          </div>
          <h4 class="font-semibold text-slate-800 mb-1">Your cart is empty</h4>
          <p class="text-sm text-slate-500 mb-5">Explore our AI-curated collection to find your next favorite.</p>
          <a href="/products/" class="inline-flex items-center px-5 py-2.5 rounded-xl btn-primary-green text-sm font-semibold">Browse Products</a>
        </div>`;
      if (subtotalEl) subtotalEl.textContent = '₹0.00';
      if (window.lucide) window.lucide.createIcons();
      return;
    }

    body.innerHTML = data.items
      .map(
        (item) => `
      <div class="flex gap-3 p-3 rounded-xl border border-slate-100 bg-slate-50/70">
        <img src="${escapeHtml(item.image_url)}" alt="${escapeHtml(item.title)}" class="w-16 h-16 rounded-lg object-cover bg-white border border-slate-200 shrink-0" onerror="this.src='/static/images/product-placeholder.svg'">
        <div class="flex-1 min-w-0">
          <a href="${escapeHtml(item.url)}" class="text-sm font-semibold text-slate-800 hover:text-green-600 truncate block">${escapeHtml(item.title)}</a>
          ${item.variant_name ? `<p class="text-xs text-slate-500">${escapeHtml(item.variant_name)}</p>` : ''}
          <div class="flex items-center justify-between mt-2">
            <div class="inline-flex items-center border border-slate-200 rounded-lg bg-white">
              <button type="button" onclick="VSK.updateCartQty(${item.id}, ${item.quantity - 1})" class="px-2 py-0.5 text-slate-600 hover:text-green-600 text-sm">-</button>
              <span class="px-2 text-xs font-semibold text-slate-800">${item.quantity}</span>
              <button type="button" onclick="VSK.updateCartQty(${item.id}, ${item.quantity + 1})" class="px-2 py-0.5 text-slate-600 hover:text-green-600 text-sm">+</button>
            </div>
            <span class="text-sm font-bold text-slate-900">₹${escapeHtml(item.line_total)}</span>
          </div>
        </div>
        <button type="button" onclick="VSK.removeCartItem(${item.id})" class="text-slate-400 hover:text-red-500 self-start p-1" title="Remove">
          <i data-lucide="trash-2" class="w-4 h-4"></i>
        </button>
      </div>`
      )
      .join('');
    if (subtotalEl) subtotalEl.textContent = `₹${data.subtotal}`;
    if (window.lucide) window.lucide.createIcons();
  }

  function openCartDrawer() {
    if (!requireAuth('Please login first to open your shopping cart.')) return;
    const drawer = document.getElementById('cart-drawer');
    const backdrop = document.getElementById('cart-drawer-backdrop');
    if (!drawer) return;
    drawer.classList.remove('translate-x-full');
    if (backdrop) backdrop.classList.remove('hidden');
    loadCartDrawer();
  }

  function closeCartDrawer() {
    const drawer = document.getElementById('cart-drawer');
    const backdrop = document.getElementById('cart-drawer-backdrop');
    if (!drawer) return;
    drawer.classList.add('translate-x-full');
    if (backdrop) backdrop.classList.add('hidden');
  }

  async function addToCart(productId, variantId = null, quantity = 1, openDrawer = true, btnEl = null) {
    if (!requireAuth('Please login first to add items to your cart.')) return;
    try {
      const data = await apiFetch('/api/cart/add/', {
        method: 'POST',
        body: JSON.stringify({ product_id: productId, variant_id: variantId, quantity: quantity }),
      });
      animateBadge('nav-cart-count', data.item_count);
      if (btnEl) {
        const origHtml = btnEl.innerHTML;
        btnEl.classList.add('is-added');
        btnEl.innerHTML = '<span>✓ Added!</span>';
        setTimeout(() => {
          btnEl.classList.remove('is-added');
          btnEl.innerHTML = origHtml;
          if (window.lucide) window.lucide.createIcons();
        }, 1100);
      }
      showToast('Added to shopping cart!');
      if (openDrawer) openCartDrawer();
      return data;
    } catch (e) {
      if (!e.isAuthError) showToast(e.message, 'error');
    }
  }

  async function updateCartQty(itemId, qty) {
    try {
      const data = await apiFetch('/api/cart/update/', {
        method: 'PATCH',
        body: JSON.stringify({ item_id: itemId, quantity: qty }),
      });
      renderCartDrawer(data);
      animateBadge('nav-cart-count', data.item_count);
      if (window.location.pathname === '/cart/') window.location.reload();
    } catch (e) {
      showToast(e.message, 'error');
    }
  }

  async function removeCartItem(itemId) {
    try {
      const data = await apiFetch('/api/cart/remove/', {
        method: 'DELETE',
        body: JSON.stringify({ item_id: itemId }),
      });
      renderCartDrawer(data);
      animateBadge('nav-cart-count', data.item_count);
      showToast('Item removed from cart.', 'info');
      if (window.location.pathname === '/cart/') window.location.reload();
    } catch (e) {
      showToast(e.message, 'error');
    }
  }

  async function toggleWishlist(productId, btn = null) {
    if (!requireAuth('Please login first to save products to your wishlist.')) return;
    try {
      const data = await apiFetch('/api/wishlist/add/', {
        method: 'POST',
        body: JSON.stringify({ product_id: productId }),
      });
      animateBadge('nav-wishlist-count', data.count);
      if (btn) btn.classList.add('text-red-500');
      showToast('Saved to wishlist!');
    } catch (e) {
      if (!e.isAuthError) showToast(e.message, 'error');
    }
  }

  async function toggleCompare(productId) {
    if (!requireAuth('Please login first to compare products.')) return;
    try {
      const data = await apiFetch('/api/compare/', {
        method: 'POST',
        body: JSON.stringify({ product_id: productId }),
      });
      animateBadge('nav-compare-count', data.count);
      showToast(data.action === 'added' ? 'Added to product comparison!' : 'Removed from comparison.', 'info');
    } catch (e) {
      if (!e.isAuthError) showToast(e.message, 'error');
    }
  }

  // Quick-View Modal
  async function openQuickView(slugOrId) {
    if (!requireAuth('Please login first to inspect product details and pricing.')) return;
    const modal = document.getElementById('quick-view-modal');
    const content = document.getElementById('quick-view-content');
    if (!modal || !content) return;
    modal.classList.remove('hidden');
    content.innerHTML = `<div class="p-8 text-center"><div class="skeleton h-64 rounded-2xl mb-4"></div><p class="text-sm text-slate-500">Loading product details...</p></div>`;
    try {
      const p = await apiFetch(`/api/products/${slugOrId}/`, { method: 'GET' });
      const variantBtns = (p.variants || [])
        .map(
          (v, idx) =>
            `<button type="button" data-variant-id="${v.id}" onclick="document.querySelectorAll('.qv-var-btn').forEach(b=>b.classList.remove('ring-2','ring-green-600','bg-green-50'));this.classList.add('ring-2','ring-green-600','bg-green-50');document.getElementById('qv-selected-variant').value='${v.id}'" class="qv-var-btn px-3 py-1.5 rounded-lg border border-slate-200 text-xs font-medium ${idx === 0 ? 'ring-2 ring-green-600 bg-green-50' : ''}">${escapeHtml(v.name)}</button>`
        )
        .join('');
      const firstVariantId = p.variants && p.variants.length ? p.variants[0].id : '';
      content.innerHTML = `
        <div class="grid md:grid-cols-2 gap-6 p-6">
          <div class="bg-slate-50 rounded-2xl p-4 flex items-center justify-center border border-slate-100">
            <img src="${escapeHtml(p.primary_image_url)}" alt="${escapeHtml(p.title)}" class="max-h-72 object-contain rounded-xl">
          </div>
          <div class="flex flex-col justify-between">
            <div>
              <span class="inline-block px-2.5 py-1 rounded-full text-xs font-semibold bg-green-100 text-green-700 mb-2">${escapeHtml(p.category.name)} • ${escapeHtml(p.brand.name)}</span>
              <h3 class="text-xl font-bold text-slate-900 mb-2">${escapeHtml(p.title)}</h3>
              <div class="flex items-center gap-3 mb-3">
                <span class="text-2xl font-extrabold text-green-600">₹${escapeHtml(p.discounted_price)}</span>
                ${p.discount_percentage > 0 ? `<span class="text-sm line-through text-slate-400">₹${escapeHtml(p.original_price)}</span><span class="text-xs font-bold px-2 py-0.5 rounded-full bg-sky-100 text-sky-700">${p.discount_percentage}% OFF</span>` : ''}
              </div>
              <p class="text-sm text-slate-600 mb-4 line-clamp-3">${escapeHtml(p.description)}</p>
              ${variantBtns ? `<div class="mb-4"><p class="text-xs font-semibold text-slate-500 uppercase mb-2">Variants</p><div class="flex flex-wrap gap-2">${variantBtns}</div></div>` : ''}
              <input type="hidden" id="qv-selected-variant" value="${firstVariantId}">
            </div>
            <div class="flex flex-wrap gap-3 pt-2">
              <button type="button" onclick="VSK.addToCart(${p.id}, document.getElementById('qv-selected-variant').value || null, 1, true); VSK.closeQuickView();" class="flex-1 px-5 py-3 rounded-xl btn-primary-green font-semibold text-sm">Add to Cart</button>
              <a href="/products/${escapeHtml(p.slug)}/" class="px-5 py-3 rounded-xl border border-slate-200 hover:border-sky-400 text-slate-700 font-semibold text-sm">Full Details</a>
            </div>
          </div>
        </div>`;
    } catch (e) {
      content.innerHTML = `<div class="p-8 text-center text-red-600">${escapeHtml(e.message)}</div>`;
    }
  }

  function closeQuickView() {
    const modal = document.getElementById('quick-view-modal');
    if (modal) modal.classList.add('hidden');
  }

  // Live Smart Search Bar
  function initLiveSearch() {
    const input = document.getElementById('global-search-input');
    const dropdown = document.getElementById('global-search-dropdown');
    if (!input || !dropdown) return;

    let debounceTimer = null;
    input.addEventListener('focus', () => {
      if (!input.value.trim()) {
        fetchSearchResults('');
      }
    });
    input.addEventListener('input', () => {
      clearTimeout(debounceTimer);
      debounceTimer = setTimeout(() => fetchSearchResults(input.value.trim()), 220);
    });

    document.addEventListener('click', (e) => {
      if (!input.contains(e.target) && !dropdown.contains(e.target)) {
        dropdown.classList.add('hidden');
      }
    });

    async function fetchSearchResults(q) {
      try {
        const data = await apiFetch(`/api/products/search/?q=${encodeURIComponent(q)}`, { method: 'GET' });
        const items = data.results || [];
        const chips = (data.suggestions || [])
          .slice(0, 5)
          .map((s) => `<a href="/products/?q=${encodeURIComponent(s)}" class="px-2.5 py-1 rounded-full bg-sky-50 hover:bg-sky-100 text-sky-700 text-xs font-medium">${escapeHtml(s)}</a>`)
          .join('');

        let html = `<div class="p-3 border-b border-slate-100 flex flex-wrap items-center gap-1.5"><span class="text-[11px] font-semibold text-slate-400 uppercase mr-1">${q ? 'Suggestions' : 'Popular'}:</span>${chips}</div>`;
        if (items.length) {
          html += items
            .slice(0, 6)
            .map(
              (p) => `
            <a href="/products/${escapeHtml(p.slug)}/" class="flex items-center gap-3 px-4 py-2.5 hover:bg-green-50/70 transition">
              <img src="${escapeHtml(p.primary_image_url)}" class="w-11 h-11 rounded-lg object-cover border border-slate-100 bg-slate-50" onerror="this.src='/static/images/product-placeholder.svg'">
              <div class="flex-1 min-w-0">
                <p class="text-sm font-semibold text-slate-800 truncate">${escapeHtml(p.title)}</p>
                <p class="text-xs text-slate-500">${escapeHtml(p.category.name)} • ${escapeHtml(p.brand.name)}</p>
              </div>
              <span class="text-sm font-bold text-green-600">₹${escapeHtml(p.discounted_price)}</span>
            </a>`
            )
            .join('');
        } else {
          html += `<div class="p-4 text-sm text-slate-500">No direct match for "${escapeHtml(q)}". Try our trending items on the catalog page.</div>`;
        }
        dropdown.innerHTML = html;
        dropdown.classList.remove('hidden');
      } catch (err) {
        dropdown.classList.add('hidden');
      }
    }
  }

  // AI Shopping Assistant Drawer
  function toggleAssistant(forceOpen = null) {
    if (forceOpen !== false && !requireAuth()) return;
    const win = document.getElementById('ai-assistant-window');
    if (!win) return;
    const isHidden = win.classList.contains('hidden');
    if (forceOpen === true || (forceOpen === null && isHidden)) {
      win.classList.remove('hidden');
      loadAssistantHistory();
    } else {
      win.classList.add('hidden');
    }
  }

  let historyLoaded = false;
  async function loadAssistantHistory() {
    if (historyLoaded) return;
    historyLoaded = true;
    const feed = document.getElementById('ai-chat-feed');
    if (!feed) return;
    try {
      const data = await apiFetch('/api/assistant/history/', { method: 'GET' });
      if (data.messages && data.messages.length) {
        feed.innerHTML = '';
        data.messages.forEach((m) => appendChatBubble(m.role, m.content, m.products || []));
      }
    } catch (e) {}
  }

  function appendChatBubble(role, text, products = []) {
    const feed = document.getElementById('ai-chat-feed');
    if (!feed) return;
    const wrap = document.createElement('div');
    wrap.className = role === 'user' ? 'flex justify-end' : 'flex flex-col items-start gap-2';

    const bubble = document.createElement('div');
    bubble.className =
      role === 'user'
        ? 'max-w-[85%] px-4 py-2.5 rounded-2xl rounded-br-sm bg-gradient-to-r from-green-600 to-green-500 text-white text-sm shadow-sm'
        : 'max-w-[92%] px-4 py-2.5 rounded-2xl rounded-bl-sm bg-sky-50 border border-sky-100 text-slate-800 text-sm whitespace-pre-line';
    bubble.textContent = text;
    wrap.appendChild(bubble);

    if (products && products.length) {
      const cards = document.createElement('div');
      cards.className = 'w-full grid grid-cols-1 gap-2 mt-1';
      cards.innerHTML = products
        .map(
          (p) => `
        <a href="${escapeHtml(p.url)}" class="flex items-center gap-3 p-2 rounded-xl bg-white border border-slate-200 hover:border-green-400 transition shadow-sm">
          <img src="${escapeHtml(p.image_url)}" class="w-12 h-12 rounded-lg object-cover bg-slate-50" onerror="this.src='/static/images/product-placeholder.svg'">
          <div class="flex-1 min-w-0">
            <p class="text-xs font-bold text-slate-800 truncate">${escapeHtml(p.title)}</p>
            <p class="text-[11px] text-slate-500">₹${escapeHtml(p.price)} • ${escapeHtml(p.rating)}★ • ${p.in_stock ? 'In Stock' : 'Out of Stock'}</p>
          </div>
          <span class="text-xs font-semibold text-green-600 px-2 py-1 rounded-lg bg-green-50">View</span>
        </a>`
        )
        .join('');
      wrap.appendChild(cards);
    }

    feed.appendChild(wrap);
    feed.scrollTop = feed.scrollHeight;
  }

  async function sendAssistantMessage(customPrompt = null) {
    if (!requireAuth()) return;
    const input = document.getElementById('ai-chat-input');
    const feed = document.getElementById('ai-chat-feed');
    const text = (customPrompt !== null ? customPrompt : input ? input.value : '').trim();
    if (!text) return;
    if (input && customPrompt === null) input.value = '';

    appendChatBubble('user', text);

    const typing = document.createElement('div');
    typing.id = 'ai-typing-indicator';
    typing.className = 'px-4 py-2.5 rounded-2xl bg-sky-50 border border-sky-100 inline-flex items-center gap-1.5';
    typing.innerHTML = `<span class="w-2 h-2 rounded-full bg-sky-500 typing-dot"></span><span class="w-2 h-2 rounded-full bg-green-500 typing-dot"></span><span class="w-2 h-2 rounded-full bg-sky-500 typing-dot"></span>`;
    feed.appendChild(typing);
    feed.scrollTop = feed.scrollHeight;

    try {
      const data = await apiFetch('/api/assistant/chat/', {
        method: 'POST',
        body: JSON.stringify({ message: text }),
      });
      typing.remove();
      appendChatBubble('assistant', data.reply, data.products || []);
    } catch (e) {
      typing.remove();
      appendChatBubble('assistant', `Sorry, I ran into an issue: ${e.message}`);
    }
  }

  // Enforce clean White + Mint/Dark Green + Orange/Navy Light Mode
  function initTheme() {
    document.documentElement.classList.remove('theme-dark');
    try { localStorage.removeItem('vsk_theme'); } catch (e) {}
  }

  // Delivery Pincode / Location Selector (Amazon & Blinkit style)
  function initDeliveryLocation() {
    const el = document.getElementById('nav-delivery-location');
    if (!el) return;
    const saved = localStorage.getItem('vsk_location');
    if (saved) el.textContent = `${saved} ▾`;
  }
  function openLocationModal() {
    const m = document.getElementById('location-modal');
    if (m) m.classList.remove('hidden');
  }
  function closeLocationModal() {
    const m = document.getElementById('location-modal');
    if (m) m.classList.add('hidden');
  }
  function setDeliveryLocation(city, pin) {
    const label = `${city.trim()} ${pin.trim()}`;
    localStorage.setItem('vsk_location', label);
    const el = document.getElementById('nav-delivery-location');
    if (el) el.textContent = `${label} ▾`;
    closeLocationModal();
    showToast(`Delivery location updated to ${label}`);
  }

  // Voice Search using Web Speech API (graceful fallback if browser blocks or lacks support)
  function startVoiceSearch() {
    const SpeechRec = window.SpeechRecognition || window.webkitSpeechRecognition;
    const input = document.getElementById('global-search-input');
    if (!SpeechRec || !input) {
      showToast('Voice search is unavailable in this browser — type to search live!', 'info');
      return;
    }
    const rec = new SpeechRec();
    rec.lang = 'en-IN';
    showToast('Listening... speak a product name', 'info');
    rec.onresult = (e) => {
      const transcript = e.results[0][0].transcript;
      input.value = transcript;
      input.dispatchEvent(new Event('input'));
    };
    rec.onerror = () => showToast('Could not capture voice audio.', 'error');
    rec.start();
  }

  // Intercept product photo & protected navigation clicks when signed out
  function initAuthClickGuards() {
    if (window.VSK_IS_AUTH) return;
    document.addEventListener('click', (e) => {
      if (window.VSK_IS_AUTH) return;
      const anchor = e.target.closest('a');
      if (!anchor) return;
      const href = anchor.getAttribute('href') || '';
      if (!href || href.startsWith('#') || href.startsWith('http') || href.startsWith('mailto:') || href.startsWith('tel:')) return;

      const isProductPhotoOrTitle = anchor.closest('.product-card') && /^\/products\/[^/?#]+\/?$/.test(href);
      const isSearchProduct = anchor.closest('#global-search-dropdown') && /^\/products\/[^/?#]+\/?$/.test(href);
      const isProtectedPage = ['/cart/', '/wishlist/', '/compare/', '/orders/', '/checkout/', '/account/dashboard/', '/account/loyalty/'].includes(href);

      if (isProductPhotoOrTitle || isSearchProduct || isProtectedPage) {
        e.preventDefault();
        openLoginModal('Please login first to view product photos, details, and add items to your cart.', href);
      }
    });
  }

  document.addEventListener('DOMContentLoaded', () => {
    initTheme();
    initDeliveryLocation();
    initLiveSearch();
    initAuthClickGuards();
  });

  return {
    apiFetch,
    showToast,
    openLoginModal,
    closeLoginModal,
    openCartDrawer,
    closeCartDrawer,
    addToCart,
    updateCartQty,
    removeCartItem,
    toggleWishlist,
    toggleCompare,
    openQuickView,
    closeQuickView,
    toggleAssistant,
    sendAssistantMessage,
    openLocationModal,
    closeLocationModal,
    setDeliveryLocation,
    startVoiceSearch,
  };
})();
