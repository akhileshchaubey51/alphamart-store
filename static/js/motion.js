// Reusable GSAP + IntersectionObserver + 3D Interactive Motion & Product Orbit Viewer
(function () {
  const reducedMotion = window.matchMedia && window.matchMedia('(prefers-reduced-motion: reduce)').matches;

  // Branded Initial Loader
  const loader = document.getElementById('initial-brand-loader');
  if (loader) {
    if (sessionStorage.getItem('vsk_loader_shown') || reducedMotion) {
      loader.remove();
    } else {
      sessionStorage.setItem('vsk_loader_shown', '1');
      const bar = document.getElementById('loader-progress-bar');
      if (bar) {
        requestAnimationFrame(() => {
          bar.style.width = '100%';
        });
      }
      setTimeout(() => {
        if (window.gsap) {
          gsap.to(loader, {
            opacity: 0,
            duration: 0.45,
            ease: 'power2.out',
            onComplete: () => loader.remove(),
          });
        } else {
          loader.style.opacity = '0';
          setTimeout(() => loader.remove(), 350);
        }
      }, 650);
    }
  }

  // Attach Pointer-Driven 3D Tilt across cards, KPI tiles & action boxes
  function init3DTilt() {
    if (reducedMotion || window.matchMedia('(pointer: coarse)').matches) return;
    const selectors = '.product-card, .kpi-card, .tilt-3d, .btn-3d';
    document.querySelectorAll(selectors).forEach((el) => {
      if (el.dataset.tiltAttached) return;
      el.dataset.tiltAttached = '1';
      el.addEventListener('mousemove', (e) => {
        const rect = el.getBoundingClientRect();
        const x = (e.clientX - rect.left) / rect.width;
        const y = (e.clientY - rect.top) / rect.height;
        const maxDeg = el.classList.contains('btn-3d') ? 8 : 6;
        const rx = (0.5 - y) * maxDeg;
        const ry = (x - 0.5) * maxDeg;
        el.style.transform = `perspective(1000px) rotateX(${rx.toFixed(2)}deg) rotateY(${ry.toFixed(2)}deg) translateY(-3px)`;
      });
      el.addEventListener('mouseleave', () => {
        el.style.transform = '';
      });
    });
  }

  document.addEventListener('DOMContentLoaded', () => {
    if (window.lucide) {
      window.lucide.createIcons();
    }

    init3DTilt();
    // Re-attach 3D tilt if dynamic cards (like budget matches) are injected
    const obs = new MutationObserver(() => init3DTilt());
    obs.observe(document.body, { childList: true, subtree: true });

    if (reducedMotion) return;

    // GSAP 3D Hero Entrance
    if (window.gsap) {
      const heroEls = document.querySelectorAll('.hero-animate');
      if (heroEls.length) {
        gsap.from(heroEls, {
          y: 28,
          rotationX: 10,
          opacity: 0,
          duration: 0.75,
          stagger: 0.09,
          ease: 'power3.out',
          clearProps: 'transform,opacity',
        });
      }
    }

    // IntersectionObserver 3D Scroll Reveals
    const revealEls = document.querySelectorAll('.reveal-on-scroll');
    if (revealEls.length && 'IntersectionObserver' in window) {
      const observer = new IntersectionObserver(
        (entries) => {
          entries.forEach((entry) => {
            if (entry.isIntersecting) {
              const el = entry.target;
              if (window.gsap) {
                gsap.fromTo(
                  el,
                  { y: 26, rotationX: 4, opacity: 0 },
                  { y: 0, rotationX: 0, opacity: 1, duration: 0.62, ease: 'power2.out', clearProps: 'transform,opacity' }
                );
              } else {
                el.style.opacity = '1';
                el.style.transform = 'none';
              }
              observer.unobserve(el);
            }
          });
        },
        { threshold: 0.08 }
      );
      revealEls.forEach((el) => {
        el.style.opacity = '0';
        observer.observe(el);
      });
    }

    // Sticky Navbar Elevation on Scroll
    const navbar = document.getElementById('main-navbar');
    if (navbar) {
      window.addEventListener(
        'scroll',
        () => {
          if (window.scrollY > 18) {
            navbar.classList.add('shadow-md', 'bg-white/95');
          } else {
            navbar.classList.remove('shadow-md');
          }
        },
        { passive: true }
      );
    }
  });

  // Global Interactive 3D 360° Product Viewer Engine
  window.VSK3D = (function () {
    let rotX = -8;
    let rotY = 18;
    let zoom = 1;
    let dragging = false;
    let lastX = 0;
    let lastY = 0;
    let autoSpin = true;

    function applyTransform() {
      const rig = document.getElementById('vsk-3d-rig');
      if (!rig) return;
      rig.classList.remove('is-auto-spin');
      rig.style.transform = `scale(${zoom}) rotateX(${rotX}deg) rotateY(${rotY}deg)`;
    }

    function bindStage(viewport) {
      if (!viewport || viewport.dataset.bound3d) return;
      viewport.dataset.bound3d = '1';
      viewport.addEventListener('pointerdown', (e) => {
        dragging = true;
        autoSpin = false;
        lastX = e.clientX;
        lastY = e.clientY;
        viewport.setPointerCapture(e.pointerId);
      });
      viewport.addEventListener('pointermove', (e) => {
        if (!dragging) return;
        const dx = e.clientX - lastX;
        const dy = e.clientY - lastY;
        lastX = e.clientX;
        lastY = e.clientY;
        rotY += dx * 0.65;
        rotX = Math.max(-42, Math.min(42, rotX - dy * 0.45));
        applyTransform();
      });
      viewport.addEventListener('pointerup', () => {
        dragging = false;
      });
      viewport.addEventListener('wheel', (e) => {
        e.preventDefault();
        zoom = Math.max(0.75, Math.min(1.45, zoom - e.deltaY * 0.001));
        applyTransform();
      }, { passive: false });
    }

    async function openModal(slugOrId) {
      if (window.VSK && window.VSK_IS_AUTH === false) {
        window.VSK.openLoginModal('Please login first to inspect this product in 360° mode.');
        return;
      }
      const modal = document.getElementById('viewer-3d-modal');
      if (!modal) return;
      modal.classList.remove('hidden');
      const titleEl = document.getElementById('vsk-3d-title');
      const metaEl = document.getElementById('vsk-3d-meta');
      const imgEl = document.getElementById('vsk-3d-front-img');
      const backTitle = document.getElementById('vsk-3d-back-title');
      const backPrice = document.getElementById('vsk-3d-back-price');
      const rig = document.getElementById('vsk-3d-rig');

      rotX = -8;
      rotY = 18;
      zoom = 1;
      autoSpin = true;
      if (rig) {
        rig.style.transform = '';
        rig.classList.add('is-auto-spin');
      }
      bindStage(document.getElementById('vsk-3d-viewport'));

      try {
        const p = await window.VSK.apiFetch(`/api/products/${slugOrId}/`, { method: 'GET' });
        if (titleEl) titleEl.textContent = p.title;
        if (metaEl) metaEl.textContent = `${p.brand.name} • ₹${p.discounted_price} • Drag anywhere to rotate 360°`;
        if (imgEl) imgEl.src = p.primary_image_url;
        if (backTitle) backTitle.textContent = p.title;
        if (backPrice) backPrice.textContent = `₹${p.discounted_price} • ${p.average_rating}★ (${p.total_stock} in stock)`;
        const link = document.getElementById('vsk-3d-detail-link');
        if (link) link.href = `/products/${p.slug}/`;
        const cartBtn = document.getElementById('vsk-3d-cart-btn');
        if (cartBtn) cartBtn.onclick = () => window.VSK.addToCart(p.id, null, 1, true, cartBtn);
      } catch (err) {}
    }

    function closeModal() {
      const modal = document.getElementById('viewer-3d-modal');
      if (modal) modal.classList.add('hidden');
    }

    function toggleSpin() {
      const rig = document.getElementById('vsk-3d-rig');
      if (!rig) return;
      autoSpin = !autoSpin;
      if (autoSpin) {
        rig.style.transform = '';
        rig.classList.add('is-auto-spin');
      } else {
        rig.classList.remove('is-auto-spin');
        applyTransform();
      }
    }

    function resetView() {
      rotX = -8;
      rotY = 18;
      zoom = 1;
      applyTransform();
    }

    return { openModal, closeModal, toggleSpin, resetView, bindStage };
  })();
})();
