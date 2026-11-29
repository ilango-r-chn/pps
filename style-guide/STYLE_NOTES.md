# Style notes — RFP Workbench

Written in phase 2 from `style-guide/style-guide.pdf` (5 pages, "UI Style Guide v1.0 / Proposed design") and the
reference prototype in `style-guide/reference-screens/` (`index.html`, `styles.css`, `app.js`; one page app whose
screens are the render functions in `app.js`). Implemented in `frontend/src/styles/tokens.css`,
`frontend/src/components/` and `frontend/src/layout/`; showcased at **`/dev/styleguide`**.

**Precedence** (design.md §9): the style guide wins on exact values (colours, fonts, sizes, spacing); the reference
screens win on layout and composition. Every conflict or gap and the decision taken is in §4.

Enforcement: `npm run lint:styles` fails on hex/rgb colours, px values, font families or numeric icon sizes anywhere in
`src/` except `tokens.css` (breakpoints in `@media` are the documented exception).

---

## 1. Rules from the style guide

### 1.1 Palette (PDF p.1)

| Token | Value | Name | Use |
|---|---|---|---|
| `--color-brand-500` | `#0092D7` | Brand blue | Accent, selection, progress. **Not** for small white text (3.45:1) |
| `--color-ink-900` | `#0B0D0E` | Near black | Navigation background, main text |
| `--color-action-600` | `#006FA6` | Action blue | Buttons and links (5.49:1 with white) |
| `--color-canvas-50` | `#F4F7FA` | Canvas | Page background |
| `--color-tint-50` | `#E5F5FC` | Blue tint | Citation chips, selection, hover |
| `--color-border-200` | `#DCE4EA` | Border | Dividers and card outlines |

"Keep the primary reading surface white": cards and tables are white (`--color-surface`) on the canvas.

Status colours are shown in the PDF (p.3) as swatches; exact values come from the reference CSS:

| Status | Text | Background | Contrast | Meaning (PDF p.3) |
|---|---|---|---|---|
| Confirmed / success | `#16633F` | `#E5F5EB` | 6.43:1 | Human-reviewed data; ready or successful |
| Verify / warning | `#865500` | `#FFF0D3` | 5.63:1 | Low confidence, unverified citation or conflict |
| Failed / danger | `#A72C36` | `#FCE9EB` | 5.89:1 | Processing error; give reason and retry |
| AI-extracted / neutral | `#475866` | `#EAF0F4` | 6.40:1 | Machine-extracted, awaiting review |
| Edited / info | `#006FA6` | `#E5F5FC` | 4.92:1 | Human override; kept on reprocessing |

### 1.2 Typography (PDF p.2)

> Sizes below are the PDF's. The app uses the compact scale in **D17** (titles ≤ 20 px).

Font **Inter**, system sans-serif fallback (`--font-sans`).

| Role | Size / line height | Token | Weight |
|---|---|---|---|
| Page title | 28 / 34 | `--font-size-page-title` | 700, letter-spacing −0.7px |
| Section | 18 / 24 | `--font-size-section` | 700 |
| Card title | 15 / 20 | `--font-size-card-title` | 700 |
| Body | 14 / 22 | `--font-size-body` | 400 |
| Metadata | 12 / 18 | `--font-size-meta` | 400 (labels 500) |

Roles the PDF doesn't define (from the reference, see D2): table 13, badge 11, nav label 10 (uppercase, +1.4px), brand 17,
metric number 30.

### 1.3 Spacing, layout, shape (PDF p.2–3)

> Navigation, header and padding values are superseded by **D16** and **D17**.

- Spacing scale **4, 8, 12, 16, 24, 32, 48** → `--space-1 … --space-12`. All component padding/gaps use it (D1).
- Navigation **232 px**, header **68 px**, card radius **8 px**, desktop page padding **32 px**.
- Inputs: visible labels, **1 px** borders, **7 px** corners. Focus: **3 px** outline (brand blue, 4 px offset).
- Radii: badge 4, input/button 7, card 8, dialog 12.
- Shadows: only on overlays (drawer, dialog, popover). Cards are flat with a 1 px border.

### 1.4 Components and feedback (PDF p.3)

- Buttons: **Primary** (action blue fill, white text), **Secondary** (white, border), **Disabled** (45 % opacity).
  Only one primary action per area.
- Citation chip: `D1 · p. 28 ↗`, blue tint background, action-blue text.
- Status badges: the five above. **Pair colour with text, never colour alone.**
- "Long-running operations show step status and progress; empty states explain the next action."

### 1.5 Evidence and role-aware design (PDF p.5)

- **Citation pattern:** document + page chips on every extracted fact and answer; click opens the canonical PDF at the
  page with the quote highlighted; unverified evidence is flagged (dashed chip + "Verify" badge).
- **Human override:** extracted values carry no status badge; a user's values show Edited / Added (D18); keep edits on re-run; show a "New AI value" indicator
  with the new value when it differs.
- **Addendum precedence:** show the amended value; keep the original visible, struck through, labelled superseded.
  Conflicts without addenda: show both with a "Conflict" badge and ask for a decision.
- **Missing and processing:** "Not found in RFP" (never blank, never guessed); scanned-file limitation, job status,
  failure reason and retry.
- **Permissions:** hide actions the user can't perform (API enforcement is mandatory regardless).
- **Accessibility:** keyboard-accessible native controls, meaningful labels, visible focus, textual state indicators.

### 1.6 Iconography

The PDF names no icon set; the prototype uses Unicode glyphs (▤ ⌕ ▧ ⚙ ◈ ↗). We use **lucide-react** (design.md §2)
at `--size-icon` (16 px), always `aria-hidden` next to a text label; empty-state icons at `--size-icon-lg` (28 px)
in brand blue. Sizes are set in CSS, not as props.

### 1.7 Do / don't

- Do keep white reading surfaces; do use action blue for anything clickable; do use brand blue for progress bars,
  active tab underline, active nav inset and focus rings.
- Don't put white small text on brand blue; don't use colour alone for state; don't add shadows to cards; don't invent
  new badge colours — every state maps to one of the five tones (`STATUS` in `StatusBadge.tsx`).

---

## 2. Patterns from the reference screens

Source for all: `reference-screens/styles.css` and the named function in `reference-screens/app.js`.

| ID | Pattern | Reference | Implementation |
|---|---|---|---|
| P-Shell | (Adapted by D16.) Dark 232 px side nav (brand, uppercase section labels WORKSPACE / ADMINISTRATION, items with icon; active = nav-active bg + 3 px brand inset), footer status; white 68 px header with breadcrumb left and "Dev identity" badge + **Switch user** select right; content max 1600 px | `index.html`, `.shell aside header main` | `layout/AppShell.tsx`, `layout/shell.css`, `auth/UserSwitcher.tsx` |
| P-PageHeader | Muted crumb, 28 px title, muted one-line description; actions right-aligned on the title row | `head()` | `PageHeader` |
| P-Metrics | Row of 4 white metric cards: small label, 30 px number, small sub-label | `list()` `.metrics` | `MetricCard` in `.metrics` |
| P-Card | White, 1 px border, 8 px radius; 18 px section title with optional actions right | `card()` | `Card` |
| P-Toolbar | Search input that grows + native selects + buttons, 12 px gaps | `.toolbar` | `FilterBar` |
| P-Table | Full-width, 13 px text; header row on canvas with 12 px muted semibold labels; 1 px row dividers; first cell = bold link + muted secondary line | `table()`, `proposalTable()` | `Table`, `DataTable` (sortable) |
| P-Tabs | Underline tabs, 24 px apart, muted labels, active = action-blue text + 3 px brand underline | `tabs()` | `RouteTabs` (URL tabs), `Tabs` (Radix in-page) |
| P-Field | Label (12 px muted) / bold value + status badge right / citation chips below; rows separated by dividers | `field()` in `overview()` | `ValueField` |
| P-Timeline | Horizontal date steps, each with a 3 px brand top rule | `overview()` `.timeline` | `Timeline` |
| P-Notice | 3 px amber left rule on pale amber; bold lead phrase, plain-language next step | `.notice` | `Notice` (warning / danger / info / success) |
| P-Citation | Tint chip `D1 · p. 12 ↗` opening a right drawer with "Source evidence", document/page, verification badge and a paper view with `<mark>` highlight | `cite()`, drawer in click handler | `CitationChip`, `Drawer` (+ PDF viewer in phase 4) |
| P-Badges | Small 11 px semibold badges, 4 px radius, five tones; category tags use the info tone | `badge()` | `Badge`, `StatusBadge` |
| P-Dialog | 520 px modal, 12 px radius, title, form, right-aligned Cancel + primary | `modal()` | `Dialog`, `DialogActions` |
| P-Drawer | 480 px right panel, shadow, close button top right | `#drawer` | `Drawer` (560 px, see D6) |
| P-Toast | Dark pill bottom-right, 3 s | `toast()` | `ToastProvider` / `useToast` |
| P-Progress | 7 px rounded track, brand fill; processing details as step list | `.bar`, "Processing details" modal | `ProgressBar`, `ScoreBar`, `JobSteps` |
| P-Split | Two columns 1.7 : 1 (main list + side panel) | `qa()` | `.split` |
| P-Grid | Two equal card columns for grouped facts; full-width cards for tables | `overview()` `.grid` | `.grid-2` |
| P-Disclosure | Native `<details>` for "1 duplicate removed" and the category tree | `qa()`, `settings()` | `Disclosure` |
| P-Empty | Muted sentence explaining what to do next + the action | Key Considerations empty text in `overview()` | `EmptyState`, `Loading` |
| P-Forms | Visible labels, native inputs/selects, 1 px borders | `modal()` bodies, `guide()` | `Field`, `Input`, `Select`, `Textarea`, `Checkbox` |

Density (reference): controls 36 px high, table cells 12 px padding, card padding 24 px, 16 px between cards. **App (D17):** controls 30 px, cells 6×8 px, card padding 16 px, 12 px between cards.

---

## 3. Screen mapping (spec §12)

| Screen | Reference | Patterns |
|---|---|---|
| 1. Proposals list | `list()` | P-PageHeader (+ New proposal, Bid Team only), P-Metrics, P-Card › P-Toolbar (search, status, department) › P-Table |
| 2. Proposal workspace header | `workspace()`, adapted by D16 | Top bar: `<Proposal> — <Section>` + client · deadline; status badge, Processing details, Reprocess on the right. Sections are the proposal menu in the left nav (not P-Tabs) |
| 2a. Overview | `overview()` | P-Notice (addendum applied) · P-Grid of P-Card with P-Field rows (Client, Technical score with three metric figures, Submission incl. POC/demo, Bid security) · Key dates = full-width tile card on top, everything per tile, Tiles/Chart switch in the header (D18, D19) · Departments and team card (assigned departments with people chips; Assign dialog) |
| 2a-0000. Mandatory Roles | `overview()` | P-Card › P-Table roles |
| 2a-0. Key Considerations | `overview()` Key Considerations card | The Key Considerations card as the whole section |
| 2a-00. Evaluation | `overview()` | P-Grid: P-Card method (P-Field) + P-Card technical score (metric figures) · P-Card › P-Table criteria with a number input per row; Save as card action |
| 2a-000. Timelines | `overview()` | P-Card › P-Tabs Chart/Milestones list (time chart, D18) · P-Grid of Implementation and O&M P-Cards |
| 2a-i. Scope | `overview()` + `matches()` requirements card | P-Card scope summary (P-Field) · P-Card › P-Table in-scope items (must-have checkbox, category badge, chips) · P-Card › P-Table out-of-scope items |
| 2a-ii. Eligibility | `overview()` | P-Card consortium (P-Field rows) · P-Card › P-Table criteria grouped by category (category = info badge), evidence as muted list, chips |
| 2b. Pricing | `pricing()` | Toolbar with Export to Excel · P-Card › P-Table (rate cards, payment milestones with tfoot totals + P-Notice when ≠ 100 %) · pricing template cards (instructions + table + source chip) · Commercial terms as P-Grid of P-Field |
| 2b-i. Penalties | `pricing()` | P-Grid of P-Field (overall cap, termination threshold) · P-Card with P-Toolbar (type filter) › P-Table penalties |
| 2b-ii. SLAs | `pricing()` | P-Card › P-Table service levels grouped by service · P-Card › P-Table support coverage · P-Field reporting |
| 2c. Q&A | `qa()` | P-Toolbar (owner role, status, source; Add question; **Suggest with AI** primary; Export to Word) · P-Split: category cards with badges, question, answer, chips, actions / AI suggestions card with Accept/Reject + P-Disclosure |
| 2d. Case Studies | `matches()` | Toolbar (Re-run matching primary, state filter) · P-Grid: requirements card (P-Field rows + must-have checkbox) / ranked case-study cards (badges, ScoreBar, coverage badges, rationale, evidence chips, Map/Dismiss) |
| 2e. Documents | `docs()` | P-Card › P-Table (document, kind, pages, text status, parse status, open) + Upload primary · P-Notice for no-text documents |
| 2f. Search (proposal) | `search(false)` | P-Card with toolbar (query, Search, **Ask** primary) + mode badges · answer card (Save as Key Consideration) · passages card |
| 3. Document viewer | drawer in `app.js` | P-Drawer with PDF.js canvas replacing the paper mock; page nav; highlights (D7) |
| 4. Global search | `search(true)` | P-PageHeader + same as 2f, proposal column, save asks for proposal |
| 5. Case study library | `lib()`, adapted by D16 | Top bar (Upload ZIP for Practice) · Library menu in the left nav (Library / Batches, not P-Tabs) · library P-Toolbar + P-Table · batch P-Table with status badges and Retry / Resolve version · detail card |
| 6. Setup | `settings()`, adapted by D16 | Setup menu in the left nav (Common questions / Departments / Users / AI models, not P-Tabs) · P-Table, P-Disclosure tree, read-only AI table with profile badge |
| Dev: style guide | `guide()` | `/dev/styleguide` |
| Dev: developer tools | — (new, D8) | P-PageHeader + P-Card + JobSteps |

---

## 4. Decisions, conflicts and gaps

| # | Topic | Decision |
|---|---|---|
| D1 | Spacing: PDF scale is 4/8/12/16/24/32/48, reference CSS uses off-scale values (button 9×13, cells 13, card 20, input 10, tabs gap 20, content top 28) | Style guide wins on exact values → snapped to the scale: buttons/inputs 8×12 (36 px controls), cells 12, card 24, tab gap 24, content top 24. Visual difference ≤ 4 px. |
| D2 | Type sizes for roles the PDF doesn't define | Use the reference values (table 13, badge 11, nav label 10, brand 17, metric 30) as named tokens. |
| D3 | Supporting neutrals (muted text, row dividers, nav colours) not in the PDF | Taken from the reference CSS; all text pairs checked ≥ 4.5:1 (muted 6.10:1 on white, 5.67:1 on canvas; nav text 12.79:1, nav labels 9.59:1). |
| D4 | Input border `#BAC8D2` (reference) is 1.71:1 on white, below WCAG 1.4.11 (3:1) | Darkened to `#7D8E9B` (`--color-border-control`): 3.38:1 on white, 3.14:1 on canvas. Card/divider borders stay `#DCE4EA` (decorative). |
| D5 | Font loading | Inter (OFL, free) loaded from Google Fonts in `index.html`; if offline, the stack falls back to system-ui. No licensed font files needed. |
| D6 | Drawer width 480 px (reference) | 560 px (`--layout-drawer-width`) so a PDF page is legible next to its citation; still full-width on small screens. |
| D7 | PDF viewer with highlights (not in references) | Composed from P-Drawer + paper surface + `--color-highlight` `<mark>`; page navigation uses secondary buttons. Phase 4. |
| D8 | Developer tools page (not in references) | Composed from P-PageHeader, P-Card and JobSteps; listed under ADMINISTRATION after "Design system". |
| D9 | Reference bug: proposal name and client run together in the first table cell | Fixed: bold link on one line, muted client on the next (as the `td strong { display:block }` rule intends). |
| D10 | Links | Action blue. In tables and breadcrumbs: no underline until hover (reference look; bold + colour + position identify them). In running text: underlined (WCAG 1.4.1). |
| D11 | Status dot in nav footer | Reference uses white; we use green `#3FB27F` (ok) / amber (degraded), paired with text ("All services up"). |
| D12 | Icon set | lucide-react (design.md default); PDF specifies none. |
| D13 | Select styling | Native `<select>` (PDF p.5 "keyboard-accessible native controls"; reference uses native). Radix Select is available for future multi-value pickers. |
| D14 | Unverified citations | Dashed chip border **and** a "Verify" badge — two non-colour cues. |
| D15 | Breakpoints | Reference: 900 px (compact nav 176 px, 2-column grids) and 650 px (stacked, horizontal nav). Documented as `--bp-compact` / `--bp-mobile`; used literally in `@media` because CSS can't read variables there. |
| D16 | Maximise the working area (user request, 2026-11-27) | Overrides P-Shell and the workspace P-Tabs. Left nav is **icon-only by default** (56 px, `--layout-nav-width-collapsed`) with right-side tooltips; an Expand/Collapse toggle at the bottom shows labels at 232 px and is remembered per browser. Landing menu (Workspace / Administration); pages with sub-sections switch it to a **context menu**: Back + separator + heading + sections, with no tab strip — proposal (**Back to proposals**; Overview, Key Considerations, Evaluation, Timelines, Mandatory Roles, Scope, Eligibility, Pricing, Penalties, SLAs, Q&A, Case Studies, Documents, Search), Setup (**Back to main menu**; Common questions, Departments, Users, AI models) and Case study library (**Back to main menu**; Library, Batches). Sections are defined once per feature (`features/*/sections.ts`). The 68 px header becomes a thin sticky 44 px bar (`--layout-topbar-height`) showing `<Page or proposal> — <Section>` (for proposals, client · deadline when there's room; always in the name's hover text) with page actions portalled in via `TopBarActions`; the page headers of the workspace, Setup and Library are removed. Content is full width (no 1600 px cap). ≤ 650 px: nav becomes a horizontal icon row. |
| D17 | Compact density (user request, 2026-11-28): maximise usable area | Overrides the PDF sizes in §1.2–1.3 and the density note in §2. **Type:** page title 20/26 (was 28/34), section 16/22, card title 14/20, body 13/20, meta 12/16; titles never exceed 20 px — only dashboard metric cards (P-Metrics, 30 px) are larger. **Spacing:** controls 30 px (6 px vertical padding, `--space-1-5`), table cells 6×8, card padding 16 and 12 between cards, page padding 16, top bar 40, tighter heading/paragraph/toolbar/notice/field margins. Page headers drop the crumb line (the top bar names the page). Colours, radii, borders and focus rings are unchanged. |
| D18 | Overview feedback (user request, 2026-11-28) | No "AI-extracted" or "Confirmed" badges and no "Confirm group" action: a value is in the RFP (with citations) or "Not found in RFP"; only a user's Edited/Added values are badged, and editors aren't named. Key dates appear once, as a full-width bar of tiles at the top of the Overview (date large, event small), each key-date type in its own hue (`--color-kd-<type>-rule/-bg/-text`, text ≥ 6:1 on its tint; the tile's event name is the label, so no legend), submission = the one solid `--color-date-strong` tile; "–" for a date the RFP doesn't give. Each tile carries its wording, source, status and edit/delete; dates kept out of the bar sit on an "Other dates" line; the chart is a Tiles/Chart switch in the card header (no details section). Time charts (`TimeChart`): labelled rows on the left, bars for periods and points for events on one axis, recessive grid, dashed today rule, tooltips on hover and focus, always beside a list view (P-Tabs). |
| D19 | Visual refresh (user request, 2026-11-28, after a shadcn/ui + Tremor prototype) | The prototype's look is applied through the app's own components and tokens; no Tailwind or component library was added. Cards: an icon tile, title and one-line description in a header with a divider, then a padded body, with a soft `--shadow-card`. Fields: label left and value right in wide cards, stacked below 420 px of card width (container query); values are medium weight, edit pencils stay quiet until hover. Badges are pills; the `badge-outline` variant was added. Tabs and filters use a segmented control (`Tabs`, `Segmented`). Tables: roomier cells, full card width, row hover `--color-row-hover`, selected rows `--color-row-selected`, quiet row actions. Citation chips show a document icon. `Meter` (progress with a labelled marker, e.g. the cut-off) and `Tracker` (one block per item) back the score card. Key-date tiles have a coloured left edge, the event name above the date, and lift on hover. In narrow cards (phones, side columns; container query on `.card`) the header actions wrap below the title. Eligibility gets summary cards, filters with counts, search, a threshold box, and category and mandatory badges. Proposals list: metric tiles with a coloured icon that filter the list when clicked (two per row on phones), a status `Segmented` with counts, a search box with an icon, and rows that open the proposal, each with an initials tile, a deadline badge coloured by urgency (≤ 7 days danger, ≤ 21 warning), category pills (+N) and a chevron. |

---

## 5. Review checklist (every screen, from phase 4 on)

1. Starts from its mapped pattern in §3; compared with a screenshot of the reference screen
   (`app.js` render function) at 1440 px before the phase is done.
2. Only tokens and base components; `npm run lint:styles` passes.
3. Every AI value has citation chips; missing values say "Not found in RFP"; statuses use `StatusBadge`.
4. Actions the user can't perform are hidden (`<Can permission=…>`).
5. Loading, empty and error states present, in plain language.
6. Keyboard: tab order, visible focus, Esc closes overlays.
