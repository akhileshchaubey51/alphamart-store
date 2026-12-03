# AlphaMart — AI-Powered E-Commerce Platform

[![Live Site](https://img.shields.io/badge/Live%20Demo-alphamart--store.onrender.com-14532D?style=for-the-badge)](https://alphamart-store.onrender.com/)
[![Database](https://img.shields.io/badge/PostgreSQL-Neon%20Serverless-00E599?style=for-the-badge)](https://neon.tech/)
[![Hosted On](https://img.shields.io/badge/Hosted%20On-Render-0F172A?style=for-the-badge)](https://render.com/)

A full-stack e-commerce platform built with **Django**, **Django REST Framework**, **PostgreSQL (Neon)**, **Tailwind CSS**, **GSAP**, **Chart.js**, and **scikit-learn**, featuring real-world product photography, transactional order & inventory locking, Razorpay/Stripe/COD checkout, Python ML recommendations, a DB-grounded AI shopping assistant, WhatsApp customer support, loyalty rewards, and a standalone admin operations console.

---

## 🌐 Live Project

- **Live Website:** [https://alphamart-store.onrender.com/](https://alphamart-store.onrender.com/)
- **Customer Sign In:** [https://alphamart-store.onrender.com/login.html](https://alphamart-store.onrender.com/login.html)
- **Customer Register:** [https://alphamart-store.onrender.com/register.html](https://alphamart-store.onrender.com/register.html)
- **Contact Support:** [https://alphamart-store.onrender.com/contact/](https://alphamart-store.onrender.com/contact/)
- **Hosting & Database:** Deployed on **Render** (`render.yaml` + `build.sh`) with **Neon Serverless PostgreSQL**

> *Note: Hosted on Render's Free Tier — the very first request after an idle period may take ~30–50 seconds while the server wakes up.*

---

## 1. Visual Design System
- **Palette:** White `#FFFFFF`, Mint Green `#DDF7E8`, Light Green `#DCFCE7`, Dark Green `#14532D`, Light Orange `#FFEDD5`, Orange `#F97316`, Navy `#0F172A`, Sky Blue `#38BDF8` (Tech), Cream/Gold `#FDFBF7` / `#D97706` (Luxury), Lavender/Purple `#F3E8FF` / `#9333EA` (AI Engine).
- **Motion:** Interactive 3D hover tilt, 360° product viewer modal, GSAP entrance & scroll reveals, and `prefers-reduced-motion` support.

---

## 2. Project Structure
```text
premium-ai-store/
├── config/                  # Django project settings, URLs, API router, context processors
├── apps/
│   ├── accounts/            # Custom User, CustomerProfile, Address, UserPreference, Auth APIs
│   ├── products/            # Category, Brand, Product, ProductImage, ProductVariant, Inventory, Comparison
│   ├── cart/                # Persistent Cart, CartItem, backend tax/shipping/coupon/loyalty totals
│   ├── wishlist/            # Persistent Wishlist, shareable tokens, move-to-cart
│   ├── orders/              # Transactional Order, OrderItem, Shipment, ReturnRequest, Invoice PDF
│   ├── payments/            # Payment, PaymentWebhookEvent, Razorpay HMAC & Stripe verification
│   ├── recommendations/     # Python TF-IDF content similarity, collaborative co-occurrence, budget, trending
│   ├── assistant/           # AIConversation, AIMessage, Gemini/OpenAI integration + DB-grounded fallback
│   ├── loyalty/             # LoyaltyAccount, LoyaltyTransaction, RewardRule, Referral, tiers
│   ├── reviews/             # Verified-purchase Reviews, Helpful votes, Product Q&A
│   ├── notifications/       # Notification center, Back-in-stock & Price-drop alerts
│   ├── support/             # SupportConfiguration (WhatsApp), FAQ, Newsletter, Contact
│   └── dashboard/           # Coupon, Discount, FlashSale, PromotionalBanner, GiftCard, AISettings, Admin Console
├── templates/               # Modular HTML5 + Tailwind templates
├── static/                  # Design system CSS, GSAP motion JS, storefront JS, SVG placeholder
├── media/products/          # Optimized WebP real-world product photography
├── tests/                   # End-to-end integration test suite
├── build.sh                 # Render production build (install, collectstatic, migrate, seed)
├── render.yaml              # Render Web Service Blueprint configuration
├── requirements.txt
├── .env.example
└── manage.py
```

---

## 3. How to Run the Project Locally

### Prerequisites
- **Python 3.12+** (`python --version`)
- **Git** (`git --version`)
- *(Optional)* **PostgreSQL / Neon URL** — leave `DATABASE_URL` blank in `.env` to run instantly with local SQLite (`db.sqlite3`).

### Step-by-Step Setup

1. **Clone the repository**
   ```bash
   git clone https://github.com/akhileshchaubey51/alphamart-store.git
   cd alphamart-store
   ```

2. **Create and activate a virtual environment**
   ```bash
   python -m venv .venv
   ```
   - **Windows (PowerShell):**
     ```powershell
     .venv\Scripts\Activate.ps1
     ```
   - **Windows (CMD):**
     ```cmd
     .venv\Scripts\activate.bat
     ```
   - **macOS / Linux:**
     ```bash
     source .venv/bin/activate
     ```

3. **Install dependencies**
   ```bash
   pip install -r requirements.txt
   ```

4. **Create environment config (`.env`)**
   - **Windows:**
     ```powershell
     copy .env.example .env
     ```
   - **macOS / Linux:**
     ```bash
     cp .env.example .env
     ```
   *(By default `DEBUG=True` and empty `DATABASE_URL` uses local SQLite. To test against PostgreSQL or Neon locally, set `DATABASE_URL=postgresql://...` in `.env`.)*

5. **Run database migrations & seed store catalog**
   ```bash
   python manage.py migrate
   python manage.py seed_store
   python manage.py collectstatic --noinput
   ```

6. **(Optional) Create an Admin account**
   ```bash
   python manage.py createsuperuser
   ```

7. **Start the development server**
   ```bash
   python manage.py runserver
   ```

8. **Open in your browser**
   - **Storefront:** [http://127.0.0.1:8000/](http://127.0.0.1:8000/)
   - **Register / Sign In:** [http://127.0.0.1:8000/register.html](http://127.0.0.1:8000/register.html) &nbsp;|&nbsp; [http://127.0.0.1:8000/login.html](http://127.0.0.1:8000/login.html)
   - **Admin Operations Console:** [http://127.0.0.1:8000/admin-dashboard/](http://127.0.0.1:8000/admin-dashboard/)
   - **Django Admin:** [http://127.0.0.1:8000/django-admin/](http://127.0.0.1:8000/django-admin/)

---

## 4. User Registration & Admin Setup
- **Customers:** Register directly on `/register.html` (or `/account/register/`) with your own email, 10-digit mobile number, and password, then sign in on `/login.html` (`/account/login/`).
- **Admin Console (`/admin-dashboard/` & `/django-admin/`):**
  - No hardcoded passwords are stored in the repository.
  - Create your single Admin account securely via `python manage.py createsuperuser` or set `ADMIN_EMAIL` & `ADMIN_PASSWORD` in your environment variables / Render Dashboard before running `python manage.py seed_store`.
- **Store Coupons:** `WELCOME15` (15% off ₹999+), `GREEN500` (₹500 off ₹2,999+)

---

## 5. Environment Variables & Third-Party Integration
Configure all credentials in `.env` (never commit `.env` to version control):
- **Core:** `SECRET_KEY`, `DEBUG`, `ALLOWED_HOSTS`, `CSRF_TRUSTED_ORIGINS`
- **Database / Cache:** `DATABASE_URL` (PostgreSQL for production; blank uses local SQLite), `REDIS_URL` (optional)
- **Cloudinary:** `CLOUDINARY_CLOUD_NAME`, `CLOUDINARY_API_KEY`, `CLOUDINARY_API_SECRET`
- **Razorpay:** `RAZORPAY_KEY_ID`, `RAZORPAY_KEY_SECRET`, `RAZORPAY_WEBHOOK_SECRET`
  - When unset and `DEBUG=True`, checkout explicitly uses sandbox test simulation mode. Set live/test Razorpay keys for real checkout modal + HMAC-SHA256 signature verification.
- **Stripe (Optional):** `STRIPE_PUBLIC_KEY`, `STRIPE_SECRET_KEY`, `STRIPE_WEBHOOK_SECRET`
- **AI Shopping Assistant:** `AI_PROVIDER` (`gemini` or `openai`), `AI_API_KEY`, `AI_MODEL`
  - When `AI_API_KEY` is unset, the assistant automatically runs a deterministic database-grounded engine using live catalog inventory, pricing, comparisons, policies, and authenticated order status.
- **WhatsApp Support:** `WHATSAPP_BUSINESS_NUMBER` (E.164 digits without `+`, also editable by admins in `/admin-dashboard/`). Opens official `https://wa.me/<number>?text=...` links so customers send enquiries directly.
- **Email:** `EMAIL_HOST`, `EMAIL_PORT`, `EMAIL_USE_TLS`, `EMAIL_HOST_USER`, `EMAIL_HOST_PASSWORD`, `DEFAULT_FROM_EMAIL`

---

## 6. Key REST API Endpoints
- **Auth:** `POST /api/auth/register/`, `POST /api/auth/login/`, `POST /api/auth/logout/`, `POST /api/auth/password-reset/`, `GET/PATCH /api/auth/profile/`, `GET/POST /api/auth/addresses/`
- **Catalog:** `GET /api/products/`, `GET /api/products/{id_or_slug}/`, `GET /api/categories/`, `GET /api/products/search/`, `GET/POST /api/compare/`
- **Cart & Wishlist:** `GET /api/cart/`, `POST /api/cart/add/`, `PATCH /api/cart/update/`, `DELETE /api/cart/remove/`, `POST /api/cart/apply-coupon/`, `GET /api/wishlist/`, `POST /api/wishlist/add/`, `DELETE /api/wishlist/remove/`, `POST /api/wishlist/move-to-cart/`
- **Orders & Payments:** `POST /api/orders/create/`, `GET /api/orders/`, `GET /api/orders/{id_or_number}/`, `POST /api/orders/{id_or_number}/cancel/`, `POST /api/payments/create/`, `POST /api/payments/verify/`, `POST /api/payments/webhook/`
- **AI Engine & Assistant:** `GET /api/recommendations/`, `GET /api/recommendations/trending/`, `GET /api/recommendations/similar/{product_id}/`, `GET /api/recommendations/frequently-bought/`, `GET /api/recommendations/budget/`, `POST /api/assistant/chat/`, `GET /api/assistant/history/`
- **Loyalty, Reviews & Notifications:** `GET /api/loyalty/`, `GET /api/loyalty/history/`, `POST /api/loyalty/redeem/`, `GET/POST /api/products/{id}/reviews/`, `POST /api/reviews/{id}/helpful/`, `GET /api/notifications/`, `PATCH /api/notifications/{id}/read/`

---

## 7. Running Tests & Production Deployment

### Run the Test Suite
```bash
python manage.py test tests -v 2
```

### Deploy on Render + Neon PostgreSQL
1. Create a free PostgreSQL database on [Neon](https://console.neon.tech) and copy its connection URI (`postgresql://...?sslmode=require`).
2. Create a Blueprint / Web Service on [Render](https://render.com) connected to this repository (uses `render.yaml` & `./build.sh`).
3. Set `DATABASE_URL` (plus optional `ADMIN_EMAIL` & `ADMIN_PASSWORD`) in Render's **Environment** settings.
4. Render automatically runs `./build.sh` (`pip install`, `collectstatic`, `migrate`, `seed_store`) and starts Gunicorn (`config.wsgi:application`).

For custom VPS / Railway / Fly.io hosting:
1. Set `DEBUG=False`, a strong `SECRET_KEY`, `DATABASE_URL=postgresql://...`, and your domain in `ALLOWED_HOSTS` & `CSRF_TRUSTED_ORIGINS`.
2. Run `python manage.py migrate`, `python manage.py seed_store`, and `python manage.py collectstatic --noinput`.
3. Launch with Gunicorn: `gunicorn config.wsgi:application --bind 0.0.0.0:8000 --workers 2 --timeout 120`.
