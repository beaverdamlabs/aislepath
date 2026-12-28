# Data sources: store maps and aisle locations

Research as of 2026-12-27. Nothing here calls Walmart: no API, no scraping. Options beyond
hand-drawn data need a decision before any code is written.

## What the router needs

1. **A layout per store**: where the aisles, departments, entrances and checkouts are
   (`data/stores/<store>/layout.yaml`).
2. **Where products sit in that store**: today a product category table
   (`categories.yaml`, the same for every store) plus each store's category → aisle table
   (`stores/<store>/categories.yaml`), with exact per-item overrides (`items.yaml`).

For the included store, **option A is done for the layout**: it is
traced from the app's store map (screenshot, 2026-12-27). Areas and their positions are
real. Distances are scaled by estimate, aisle counts come from the drawing, and aisles are
named by area because the map shows no codes. Which aisle each kind of product is in,
within its area, is still a guess. **Option B is built on the phone**: moving an item to
the right area is remembered in the browser.

## What Walmart exposes

### 1. The Walmart app: Store Map and item aisles

- Store maps launched in the app in November 2018. You search for an item and it shows
  the aisle, with a pin on the store map. Walmart has called it Item Finder, and in 2026 it
  added shelf-label LEDs that the app can make flash
  ([2019 post](https://corporate.walmart.com/news/2019/11/27/walmart-apps-store-maps-help-customers-find-time-and-products-this-holiday-season),
  [2023 post](https://corporate.walmart.com/news/2023/09/20/life-hacks-unleashed-5-ways-the-walmart-app-simplifies-life),
  [2026 post](https://corporate.walmart.com/news/2026/10/cant-find-it-walmart-can-light-the-way)).
- **Access:** inside the app only, for the store you choose. There's no export and no
  public endpoint.
- **Auth:** the app's own session. Its backend calls are private and undocumented.
- **Use for us:** the best ground truth, but by hand: screenshots of a store's map to
  correct `layout.yaml`, and aisle codes read off the app for specific items.

### 2. walmart.com product pages: aisle for the selected store

- **Checked 2026-12-27:** with a store selected, a product page shows an aisle code. One
  page opened by hand showed "Aisle A16" for a box of cereal.
  Search result pages didn't show aisles.
- **Access:** an ordinary web page. The aisle depends on the store selected in the session
  (a cookie). Signing in isn't required to select a store.
- **Use for us:** reading an aisle by hand is fine. Collecting aisles with a program is
  scraping, which the terms forbid (below).

### 3. Official developer APIs (walmart.io / developer.api.walmart.com)

- **Affiliate APIs** ([Store Locator](https://walmart.io/apidocs/affiliates/stores),
  product lookup and search): stores near a zip code or a point, and product data. No aisle
  or map fields that I could find.
- **Store Service Locator**
  ([docs](https://walmart.io/docs/opd/v1/catalog-store-service-locator)): a store's
  services and access points (pickup, delivery), not its floor plan.
- **Auth:** an approved developer account. Calls are signed with a consumer ID and a key;
  the OAuth variant uses a client ID and secret. Approval is aimed at affiliates, sellers
  and partners.
- **Use for us:** store lookup at most (store number, address), if we ever support more
  stores. Not aisles.

### 4. Undocumented or unofficial

- **The app's in-store map service.** Google indexes pages on developer.api.walmart.com
  titled "In-store Maps", under paths like `service/store/map`. Their snippets list aisle
  codes and department names, so it looks like the web view the app loads its map from.
  Nothing documents it as a public API, and I didn't open it. **Off limits** under the
  brief: it's a private, undocumented endpoint.
- **Third-party scrapers.** An [Apify actor](https://apify.com/mysteriousshadow/bulk-download-walmart-in-store-maps/api/javascript)
  bulk-downloads in-store maps by store ID, and paid scraping APIs
  ([SerpApi](https://serpapi.com/walmart-product-api), Oxylabs, ScrapingBee) return product
  data localized to a store. All of them scrape walmart.com, so they inherit the terms
  problem below. They cost money and could break at any time.

## Walmart's Terms of Use on automated access

From the [walmart.com Terms of Use](https://www.walmart.com/help/article/walmart-com-terms-of-use/3b75080af40340d6bbd596f116fae5a0)
(last updated October 26, 2026):

- **No robots or scraping.** Using robots, spiders or other automatic devices to
  retrieve, index, scrape, data-mine or otherwise gather the site's materials is
  prohibited. So is using the materials to train AI models. The one exception is an agent
  authorized under Section 16.L. A separate clause says any collection of product listings,
  and any use of data mining or extraction tools, is strictly prohibited.
- **Section 16.L, Authorized Agents.** A shopper may authorize an agent to browse, compare,
  fill a cart or buy on their behalf, and is responsible for what it does. Such agents fall
  under Walmart's separate **Agentic Access Terms**: they must identify themselves as
  agents, must not hide that they're automated, and must follow Walmart's rate limits. I
  haven't read the Agentic Access Terms themselves.
- **The official APIs** have their own developer terms and are the sanctioned route for
  data access.

**Reading:** collecting aisle data in bulk (a crawler, a scheduled job, a scraping API)
is clearly prohibited. A shopper-authorized agent looking up that shopper's own list one
page at a time is what 16.L contemplates. Whether it covers this use depends on the Agentic Access
Terms, which need reading first. This is my reading, not legal advice.

## Options

| | Option | Accuracy | Effort | Terms |
|---|---|---|---|---|
| A | Correct the layout and category tables by hand from app screenshots | Good per store, once done | One sitting per store | Fine |
| B | Learn from use: when the shopper corrects where an item is, keep it as a store-specific override | Gets exact for things actually bought | Small (done on the phone; server-side needs storage) | Fine: the shopper's own data |
| C | On-demand lookup by a user-authorized agent (one product page per unknown item, identified as an agent, rate-limited) | Exact, current | Medium; fragile when pages change | Possibly allowed under 16.L; read the Agentic Access Terms first |
| D | Official APIs | No aisle data | — | Fine, but doesn't help |
| E | The undocumented map service, or third-party scrapers | Exact | Medium; paid or fragile | Not allowed: private API, or prohibited scraping |

**Recommendation:** A now (it fixes the guessed layout, which matters most for route
quality), plus B so the item table converges on real purchases. Revisit C only after
reading the Agentic Access Terms. Rule out E.

## Open questions

1. The app's aisle codes (A16...) aren't mapped to the traced areas. A zoomed-in view of
   the map with aisle numbers showing, if the app has one, would let typed codes land
   exactly.
2. Should learned places move from the phone to the server (option B), so they survive a
   new phone or browser? That needs a small file or database on the server.
3. Does option C fit Walmart's Agentic Access Terms? They haven't been read yet.
