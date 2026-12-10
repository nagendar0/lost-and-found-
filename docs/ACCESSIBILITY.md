# Accessibility & WCAG 2.2 AA Compliance

## Implemented Controls

- **Semantic structure:** Every page declares `lang="en"`, a skip-to-content link (`#main-content`), `<header>`, `<nav aria-label="Primary navigation">`, `<main id="main-content" tabindex="-1">`, and `<footer>`, with exactly one `<h1>` per page.
- **Forms & labels:** Every `<input>`, `<select>`, and `<textarea>` has a visible `<label for="...">`. Radio groups use `<fieldset><legend>`. Validation errors are linked via `aria-describedby` and announced with `aria-live="polite"`.
- **Dynamic updates:** Auth state, report submission, verification verdicts, and notifications announce changes via `aria-live="polite"` / `role="status"` regions.
- **Images:** Upload previews generate an editable `alt`-text `<label>` and `<input>` for each photo.
- **Visual & motion:** Contrast meets >= 4.5:1 (`#111827` / `#374151` on `#ffffff`/`#f8f9fa`, `#ffffff` on `#0f766e`). Focus indicators use a `3px solid #0f766e` outline with `2px` offset. `@media (prefers-reduced-motion: reduce)` disables transitions/animations. Status badges always include text labels (never color alone).

## Automated Audit Status

- **Template-level structural a11y tests (`tests/a11y/test_templates_a11y.py`):** Automated `pytest` checks verify `lang="en"`, skip links, all 4 landmarks, single `<h1>`, label association for every form control, `alt` attributes, `aria-live` regions, and zero inline `<script>` tags across all 5 routes.
- **Browser Lighthouse / axe-core:** Headless Chrome / Lighthouse CLI is not installed in this local Windows environment; rely on the automated template-level `tests/a11y` suite plus the keyboard-only walkthrough checklist below once deployed to Cloud Run.

## Keyboard-Only Walkthrough Checklist

1. Press `Tab` from the address bar on `/` -> verify "Skip to main content" link appears clearly and pressing `Enter` moves focus to `<main>`.
2. `Tab` through header navigation (`Home`, `Report Item`, `Dashboard`, `Notifications`, `Sign in with Google`) -> verify visible `3px` focus ring on every item.
3. On `/report/new`, use `ArrowUp`/`ArrowDown` on the `Lost` / `Found` radio group -> verify `Private Verification Details` toggles when `Found` is selected.
4. Submit `/report/new` with empty fields -> verify inline error messages appear and are announced.
5. On `/report/new`, select 1–3 images -> `Tab` into each generated `Photo N alt text` input and type a description.
6. On `/dashboard` and `/matches/{id}`, navigate all buttons (`View Agent Activity`, `Start Ownership Verification`, `Submit Answers`, `Propose Handover`, `Confirm Handover`, `Mark Item Recovered`) using `Tab` + `Enter` / `Space` only.
7. Zoom browser to `200%` and narrow viewport to `375px` -> verify zero horizontal overflow and all controls remain usable.
