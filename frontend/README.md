# SmartCart AI – Frontend

React 18 + Vite + Bootstrap. Talks to the Flask REST API in `smartcart-backend/` (contract: `docs/API_CONTRACT.md`).

## Run it

```bash
cd frontend
npm install
cp .env.example .env        # VITE_API_BASE_URL=http://localhost:5000
npm run dev                 # http://localhost:5173
npm test                    # 130+ unit/component/page tests
npm run build               # production bundle in dist/
npm run preview             # serve dist/ on http://localhost:4173 (add its origin to backend CORS)
```

Start the backend first (`cd smartcart-backend/backend && python run.py`). Mock mode (`VITE_USE_MOCK=true`) exists for UI work only and shows a banner on every page.

## Pages

| Route | What it does | Backend endpoints |
|---|---|---|
| `/` | Dashboard: search, quick links, categories, biggest price gaps, recent drops, offers, source status | products, compare, alerts/price-drops, collection/status |
| `/compare` | Search, filter (category, platform), sort (name, price, offer, availability), status badges | products, search, compare |
| `/compare/:id` | Platform prices, insights, recommendation, history chart + table, prediction | compare, recommendations, history, prediction |
| `/recommendations` | Recommended platform, buy-now signal, cheaper alternatives, with reasons | recommendations |
| `/budget` | Basket, quantities, budget, platform totals, split basket, savings | basket |
| `/alerts` | Target-price alerts (browser-local), backend price drops, alert history | alerts/price-drops, compare |
| `/assistant` | Chat UI. No backend endpoint exists, so it shows an error, never a made-up answer | none yet |

## Price status labels

Every price is labelled. **DEMO**: sample data, or a source that was not reported. **LIVE**: a real observation (manual or authorized feed) under 24 hours old. **STALE**: real but older than 24 hours. **UNAVAILABLE**: not sold or out of stock. The backend reports `demo` for a response if *any* price in it is demo, so mixed responses are labelled DEMO until the backend sends a source per platform.

## Demo guide (5 minutes)

1. **Home**: point out the DEMO badges and the "No live price feed is connected" panel.
2. **Compare**: sort by *Lowest price*, filter to *Flipkart Minutes* (Tata Tea disappears: not sold there), open a product.
3. **Details**: platform cards with source and time, price insights, recommendation reasons, history table with a Source column, and the honest "prediction not available" message.
4. **Budget planner**: add Milk ×2, Atta, Tea; set ₹500. Show the cheapest platform, split basket, saving, and that Flipkart Minutes is *Incomplete*.
5. **Alerts**: create a target of ₹70 on Milk (reached, appears in history) and ₹1 on Atta (watching). Show backend price-drop notifications.
6. **Assistant**: send a message and show the error with Try again. Explain that a reply only ever comes from the backend.
7. **Mobile**: narrow the window; the menu opens with the toggle.

## Deploy

1. Set `VITE_API_BASE_URL` (and `VITE_USE_MOCK=false`) in the host's environment, then `npm run build`.
2. Publish `dist/`. `public/_redirects` (Netlify / Cloudflare Pages) and `vercel.json` make deep links like `/compare/3` work.
3. **Backend CORS:** `app/__init__.py` currently allows only `http://localhost:5173` and `http://localhost:3000`. Add your deployed origin there before going live, or the browser will block every API call.

## Backend version

The v2 pages need the December backend (see `docs/FRONTEND_ARCHITECTURE.md` → *Backend merge notes*). Against the older backend in this repo they show error states, not fake data.

## Status

Done: everything in the table above, status labels, persistence, error/retry/empty states, tests, responsive layouts (screenshots in `docs/screenshots/`).
Pending (needs backend work): per-platform `source` and `updated_at` in compare prices; stored alerts and notifications; pincode selection (the backend serves one pincode); chat endpoint; ML prediction (the model has not passed evaluation). See `docs/FRONTEND_ARCHITECTURE.md`.
