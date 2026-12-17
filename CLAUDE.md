# Shopping list – notes for Claude

A shared household shopping list for a couple, replacing a WhatsApp group.
Both use it on their phones; the partner must never need Claude.

**This repository is PUBLIC.** Never commit a family code, email address,
names, personal details, receipt images or any real list/receipt data.

## Talking to the owner
- The owner is not a developer and usually works from a phone.
- Reply in simple, short Hebrew.
- The owner wants the app SIMPLE: four tabs and many voice options were
  confusing. Prefer removing to adding.

## Deploy
- Live: https://ramshgagug.github.io/shopping-list/ — GitHub Pages from
  branch `main`, repository root. **Pushing to `main` deploys to the live
  site at once.** Work on a branch; merge to `main` only with the owner's OK.
- **Bump `const VER` in `index.html` on every release**: open apps compare
  it with the served page when they return to the screen (and every 5 min)
  and reload themselves (not while a dialog, voice, unsent change or typed
  text is open).
- No build step. Files: `index.html` (the whole app: HTML, CSS, vanilla JS,
  Hebrew RTL), `sw.js` (service worker: network first, cached copy when
  offline; cache name `shopping-v1`), `manifest.json`, `icon.svg`.
- iPhone home-screen icon is drawn as a PNG on a canvas at startup
  (`apple-touch-icon`), because iOS ignores SVG icons.

## Backend: Supabase
- Project `shopping-list`, ref `gtsotzzypbznazefxjks`, region eu-central-1,
  **free plan**.
- Tables live in the private schema `shop`: `households`, `categories`,
  `products` (the fixed list), `items` (the current list), `trips`,
  `receipts`, `ops_log`, `catalog`.
- RLS is on with **no policies**. Browsers reach data only through
  SECURITY DEFINER functions in `public`:
  - `sl_sync(p_code, p_ops, p_since)` – apply queued ops, return state
    (or `{same:true}` if nothing changed since version `p_since`)
  - `sl_trip(p_code, p_trip)` – one trip with items and receipt
  - `sl_receipt(p_code, p_trip, p_data)` – store a receipt (data URL)
  - `sl_catalog(p_code)` – the product catalog
  - `sl_lookup(p_code, p_barcodes)` – catalog rows by barcode
  - `sl_load_prices(p_key, p_chain, p_rows, p_first)` and
    `sl_price_refresh(p_key)` – price loading, need a private loader key
    (hash in `shop.loader_keys`; the key is never committed)
  - Helpers in `shop`: `apply_op`, `apply_op_base`, `hh_of`, `hh_guard`.
- Guessing guard: `sl_sync`, `sl_catalog` and `sl_lookup` check the code
  with `shop.hh_guard`, which logs wrong codes in `shop.login_fail`
  (network from `x-forwarded-for`: IPv4 /24, IPv6 /48, so rotating nearby
  addresses doesn't help; plus code hash). A network with 20 different
  wrong codes in the last hour gets `{"error":"code"}` for every code until
  it cools down; repeating the same old code counts once. `sl_trip` and
  `sl_receipt` still use `hh_of` (they need an unguessable trip id).
  In plpgsql, never name a variable like a column (`ip`, `h`): it breaks.
- Test the API over HTTP from a cloud session: the `shopping-list` cloud
  environment allows the Supabase host. Use a temporary household only.
- Supabase security-advisor warnings about these SECURITY DEFINER functions
  are expected.
- Access is by a **family code**. Only its SHA-256 is stored. The code
  travels in the URL hash (`#code=...`) and in localStorage; it must never be
  committed or written anywhere public.
- The publishable key in `index.html` is meant to be public.

## Sync model (keep client and server in step!)
- Every change is an op `{t, id, ..., oid}` with a unique `oid`, queued in
  localStorage (`sl:<code>`), applied locally by `apply()` in `index.html`
  and on the server by `shop.apply_op` (handles `trip_save`, passes the rest
  to `shop.apply_op_base`).
- Items belong to one of two lists: `lst` = `fix` (the fixed-products
  shopping list) or `mid` (in-between purchases); `item_add` carries `lst`
  (default `mid`) and `by` (the name the phone's user typed once, kept in
  localStorage `sl-me`, shown under each item). Duplicates are checked per
  list. `checkout` snapshots and `trip_reopen` restores `lst`.
- Op types: `item_add/set/del`, `prod_add/set/del`, `cat_add/set/del`,
  `checkout`, `trip_save`, `trip_set`, `trip_reopen`.
- **Any new or changed op must be changed in both `apply()` and the server
  functions**, with the same behaviour.
- Polling every 2 seconds while visible; also on focus and `online`.
- `ops_log` records applied `oid`s, so replaying an op is safe.

## UI today
- Three tabs: 📌 קבועה (`fix`), 🛒 בין לבין (`mid`), 🧾 קניות (`trips`); the
  last tab is remembered (`sl-tab`).
- קבועה: "📥 להביא את כל הקבועים" adds every fixed product not yet on the
  list (with undo); "✏️ עריכת הקבועים" opens `prods` (define fixed products,
  with prices; "more options": browse by department, categories, my name,
  delete all). בין לבין: free list plus "🎉 רשימה לאירוע".
- Both lists: check into the cart, "🧹 ניקוי הרשימה" (with undo), price
  estimate, "סיום קנייה" closes only that list's checked items.
- Search box shows 5 catalog results; typed text splits on commas.
- Voice: browser SpeechRecognition, `he-IL`, continuous (listens until the
  mic is pressed again, max 90 s). The owner dictates product first, then
  quantity: "מלפפון חמישה גזר שקית אחת חלב שניים". `spoken()` treats a
  quantity (`qtyAt()`: number, number word, unit + number, number + unit)
  as closing the product before it; a quantity after "ו" ("ושלושה לימון")
  or at the very start opens the next one. Words with no quantity between
  them are split by known names (`names()`). `mine()` maps spoken words to
  the fixed product ("שרי" -> "עגבניות שרי"). Pack units are part of the
  product: "3 שישיות של גולדסטאר" -> "גולדסטאר שישייה", qty 3 (`packs()`);
  "שישייה" also matches "6" in catalog names (`ALT`). Filler words before a
  product ("תוסיף", "גם", "של") are skipped; "קפה של עלית" stays one name. Typed text also takes a
  quantity after the name ("מלפפון 5"). Added at once with undo.
  Tested only with simulated speech. May not work from the iPhone
  home-screen icon (falls back to the keyboard's dictation).

## Catalog and prices
- 7,642 Rami Levy products with barcode, dept and cat in `shop.catalog`.
- Chain prices: `tools/load_prices.py` downloads the online-store full price
  files (Shufersal store 413, Rami Levy store 039) into `shop.prices`, then
  call `sl_price_refresh` to rebuild `shop.catalog_price` (per catalog name:
  `rl`, `sh`, `kg`). Matching is by barcode; Shufersal produce, meat and
  bread are matched by name (different codes). Victory's site
  (laibcatalog.co.il) refused connections from the cloud: not loaded.
  Prices are a snapshot from the day they were loaded; nothing refreshes
  them automatically yet.
- `sl_catalog` rows: `[name, group, brand, rl price, sh price, per_kg]`.
  Cached in the browser 3 days (`sl-cat2`).
- The list shows "💰 כמה זה יעלה?" with a total per chain, compared only on
  lines priced at both chains; tapping a chain shows its price next to each
  line (`priceRow()` picks the best catalog match whose name holds the
  product word as a whole word, preferring one priced at both chains when it
  scores close; the item's department comes from the same match; the
  matched product is shown under the line and preselected as "סוג מדויק"
  in the edit window; `cost()` turns the
  quantity into money: weighed produce ~250 g a unit, 1 kg a bag).
- No product images: the price files have none. Open Food Facts (open
  licence) had a photo for only ~28% of sampled packaged products and none
  for produce; list lines are generic names, so the owner chose no images.

## Event lists
- "🎉 רשימה לאירוע" next to "📌 מוצרים קבועים": ready-made templates in
  `EVENTS` (taco night, BBQ, beer evening, Friday dinner, brunch), each item
  `[name, amount per person, unit, minimum]`, scaled by number of people.
  Free, no AI (the owner chose templates over a paid AI service).

## Receipt scan
- Tesseract.js 6.0.1 from jsDelivr (pinned, with SRI), language `heb+eng`
  (Hebrew alone garbles digits), runs in the browser.
- `readReceipt()` extracts barcodes, names, prices, total and chain; then
  barcodes go to `sl_lookup`, the rest to fuzzy `closest()`; list items are
  linked to what was bought (trip items keep `as` = the generic list name).
  The user reviews before saving.
- Tested only on synthetic receipts, never on real ones.
- PDF receipts are stored, not read.

## Rules
- Stay on free tiers. **Ask before anything that could cost money.**
- No regex lookbehind (`(?<=` / `(?<!`): it breaks older iPhones.
- **Never test on the family's real list.** Create a temporary household
  with a random code, test, then delete it.
- Confirm with the owner before deleting any user data.
- Keep it simple; no frameworks, no build step.

## Roadmap (owner's order)
1. Get it working well first.
2. Tune receipt scanning on real receipts.
3. Suggestions learned from purchase history (trip items keep `as`).
4. Show prices and estimated totals.
5. Data from supermarket chains.
