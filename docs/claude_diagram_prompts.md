# Ready-to-Paste Claude SVG Prompts (`docs/assets/*.svg`)

Minimalist, high-whitespace promotional visuals designed for the GitHub README hero banner, Open Graph social preview, and launch posts. Paste either prompt directly into **Claude (with Artifacts enabled)** and save the generated `.svg` under `docs/assets/`.

---

## Prompt 1: GitHub Hero Banner & Social Card (`docs/assets/hero.svg`)

```text
Design a sleek, minimalist open-source GitHub hero banner as a pure self-contained SVG (`viewBox="0 0 1280 640"`), inspired by Linear, Vercel, and Stripe developer-tool launch graphics.

Visual Direction:
- Deep obsidian-slate canvas (`#090D16` radial gradient to `#111827`) with a very faint dot-grid pattern (`opacity="0.14"`) and subtle soft ambient glows (cool indigo on left, warm amber center, emerald on right).
- Generous negative space (at least 40% open breathing room). Crisp `Inter, -apple-system, BlinkMacSystemFont, sans-serif` typography. Zero clutter, zero long sentences, zero filenames, zero overlapping elements.

Top Header (centered):
- Small uppercase pill badge with subtle border: `CROSS-MODEL ADVERSARIAL HARNESS`
- Large bold hero title (`64px`, white `#F8FAFC`, tight letter-spacing): `no-sabotaging`
- One clean subtitle (`22px`, muted slate `#94A3B8`): `Don't let your coding agent grade its own homework.`

Centerpiece Graphic (a sleek horizontal 3-node pipeline with subtle glassmorphic cards `rx="16"`, 1px translucent borders, minimalist geometric vector icons, and glowing directional connectors):
1. Left Node (Indigo accent `#818CF8`): Minimal terminal icon + bold title `Coding Agent` + short caption `Claude Code / Opus`
2. Center Focal Node (Elevated slightly with warm amber shield glow `#F59E0B`): Crisp shield-radar icon + bold title `Adversarial Gate` + short caption `Codex + Mechanical Hooks`
3. Right Node (Emerald accent `#34D399`): Crisp checkmark-bolt icon + bold title `Verified Run` + short caption `Honest, Fast, Complete`

Bottom Strip (5 clean, minimal pill tags evenly spaced on a single row, `13px`, subtle dark fill `#1E293B` with crisp borders):
`Test Integrity`   `Data & Metrics`   `Anti-Laziness`   `Security`   `Full Speed`

Output only clean, valid, standalone `<svg>` XML ready to save as `docs/assets/hero.svg`.
```

---

## Prompt 2: Minimalist "Before vs. After" Promo Card (`docs/assets/promo_compare.svg`)

```text
Design an ultra-clean, high-whitespace promotional comparison graphic as a pure self-contained SVG (`viewBox="0 0 1200 540"`), styled like an Apple / Linear / Stripe editorial product graphic for a README or X announcement post.

Visual Direction:
- Crisp light canvas (`#F8FAFC`) with two symmetrical floating cards (`#FFFFFF`, subtle drop shadow, `rx="20"`, hairline borders).
- Generous margins and breathing room. Keep text ultra-short (2 to 4 words per label). No technical filenames, no bullet paragraphs, no clutter, zero text overlap.

Top Title (centered, `32px` bold `#0F172A`):
`Stop Silent AI Sabotage Before It Runs.`

Left Card (soft rose accent `#E11D48`, subtle `#FFF1F2` header strip):
- Header: `Single-Model Self-Check`
- Minimalist visual diagram in the upper half: a circular dashed loop icon showing `Agent` looping back into itself with a misleading green badge `"All Green?"`.
- 3 sleek minimal chips stacked cleanly below (small red dot + 2-3 words each):
  - `Silent Slowdowns`
  - `Weakened Tests & Metrics`
  - `Arbitrary Guardrails`

Right Card (crisp emerald accent `#059669`, subtle `#ECFDF5` header strip):
- Header: `no-sabotaging`
- Minimalist visual diagram in the upper half: a clean straight directional flow `Agent` -> glowing shield icon (`Codex Gate`) -> `Ship`.
- 3 sleek minimal chips stacked cleanly below (small green dot + 2-3 words each):
  - `Cross-Vendor Audit`
  - `Mechanical Hooks`
  - `One Pass Per Round`

Output only clean, valid, standalone `<svg>` XML ready to save as `docs/assets/promo_compare.svg`.
```
