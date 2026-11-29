---
name: "HeatShield-AI Analytics"
description: "Modern minimal blue-and-white SaaS analytics design system for urban heat risk assessment and environmental intelligence."
---

# HeatShield-AI Design System

## Overview

HeatShield-AI is an AI-assisted urban heat risk assessment and environmental intelligence platform built on deterministic, rule-based assessment logic. The interface embodies a **Modern Minimal Blue & White SaaS Analytics** aesthetic: pure white card surfaces floating over a cool, airy `#F7F9FC` canvas, accented by crisp sky-blue (`#2998F4`) and cyan (`#65D4EE`) gradients for primary metrics, active navigation pills, and key calls to action.

The visual tone is **competent, clinical, and spacious**—prioritizing data clarity, legible tabular metrics, and generous breathing room over dense admin-panel chrome.

### Do's and Don'ts
- **Do** use pure white (`#FFFFFF`) cards with subtle `1px` borders (`#E8EDF4`) and soft diffused shadows on a `#F7F9FC` main background.
- **Do** reserve blue linear gradients (`#2998F4` to `#65C8F5`) strictly for the primary hero metric card, active navigation pills, selected chart bars, and primary CTA buttons.
- **Do** pair all status colors with explicit text labels and icons (WCAG 2.2 AA).
- **Do** label illustrative prototype values clearly as `Demo Data`.
- **Don't** use dark mode, neo-brutalism, thick black borders, cartoon illustrations, or glassmorphism/backdrop-blur.
- **Don't** invent live IoT sensor feeds, satellite streams, AI confidence percentages, or ward-level boundaries.

## Colors

The palette pairs high-contrast navy-slate ink (`#172033`) with clean sky-blue brand accents (`#2998F4`, `#56B8F5`, `#65D4EE`) and soft neutral surfaces (`#F7F9FC`, `#FFFFFF`, `#F2F5F9`).

```yaml
colors:
  primary-blue: "#2998F4"
  secondary-blue: "#56B8F5"
  light-blue: "#EAF6FF"
  cyan-accent: "#65D4EE"
  cyan-gradient-end: "#65C8F5"
  main-bg: "#F7F9FC"
  card-bg: "#FFFFFF"
  muted-bg: "#F2F5F9"
  border-subtle: "#E8EDF4"
  primary-text: "#172033"
  secondary-text: "#5A6577"
  muted-text: "#7B8495"
  success: "#22B573"
  success-bg: "#E9F9F1"
  success-text: "#127A4B"
  warning: "#F4B740"
  warning-bg: "#FFF8E6"
  warning-text: "#8F5F00"
  danger: "#EF5B64"
  danger-bg: "#FDECEE"
  danger-text: "#B8252F"
  primary: "#095FBD"
  primary-grad-end: "#1570D1"
  on-primary: "#FFFFFF"
  surface: "#F7F9FC"
  on-surface: "#172033"
  surface-card: "#FFFFFF"
  on-surface-card: "#172033"
  surface-container: "#F2F5F9"
  on-surface-container: "#172033"
  outline: "#E8EDF4"
```

## Typography

**Plus Jakarta Sans** anchors page titles and section headings with geometric clarity, while **Inter** handles all body copy, navigation labels, table cells, and tabular numerical metrics. **Source Code Pro** is used for assessment IDs and technical provenance codes.

```yaml
typography:
  display-lg:
    fontFamily: "Plus Jakarta Sans"
    fontSize: 36px
    fontWeight: 700
    lineHeight: 44px
    letterSpacing: -0.5px
  display-lg-mobile:
    fontFamily: "Plus Jakarta Sans"
    fontSize: 28px
    fontWeight: 700
    lineHeight: 34px
    letterSpacing: -0.25px
  headline-lg:
    fontFamily: "Plus Jakarta Sans"
    fontSize: 28px
    fontWeight: 700
    lineHeight: 36px
    letterSpacing: -0.3px
  headline-md:
    fontFamily: "Plus Jakarta Sans"
    fontSize: 20px
    fontWeight: 600
    lineHeight: 28px
    letterSpacing: -0.2px
  title-md:
    fontFamily: "Plus Jakarta Sans"
    fontSize: 16px
    fontWeight: 600
    lineHeight: 24px
    letterSpacing: 0px
  metric-xl:
    fontFamily: "Inter"
    fontSize: 34px
    fontWeight: 700
    lineHeight: 40px
    letterSpacing: -0.5px
  metric-xl-mobile:
    fontFamily: "Inter"
    fontSize: 28px
    fontWeight: 700
    lineHeight: 34px
    letterSpacing: -0.25px
  metric-lg:
    fontFamily: "Inter"
    fontSize: 26px
    fontWeight: 600
    lineHeight: 32px
    letterSpacing: -0.3px
  body-lg:
    fontFamily: "Inter"
    fontSize: 16px
    fontWeight: 400
    lineHeight: 24px
    letterSpacing: 0px
  body-md:
    fontFamily: "Inter"
    fontSize: 14px
    fontWeight: 400
    lineHeight: 20px
    letterSpacing: 0px
  body-sm:
    fontFamily: "Inter"
    fontSize: 12px
    fontWeight: 400
    lineHeight: 18px
    letterSpacing: 0px
  label-lg:
    fontFamily: "Inter"
    fontSize: 14px
    fontWeight: 600
    lineHeight: 20px
    letterSpacing: 0px
  label-md:
    fontFamily: "Inter"
    fontSize: 13px
    fontWeight: 500
    lineHeight: 18px
    letterSpacing: 0px
  label-sm:
    fontFamily: "Inter"
    fontSize: 11px
    fontWeight: 600
    lineHeight: 16px
    letterSpacing: 0.2px
  mono-sm:
    fontFamily: "Source Code Pro"
    fontSize: 12px
    fontWeight: 500
    lineHeight: 16px
    letterSpacing: 0px
```

## Layout & Spacing

The application uses a **Fixed-Max-Width Responsive Grid** (`max-w-[1440px]` centered on large desktops, fluid below) with a consistent 8px base rhythm (`4px` half-step for micro-adjustments).

- **Desktop (1280px–1440px)**: Spacious top pill navigation, 12-column grid with `24px` gutters (`gutter-lg`), and `32px` page padding.
- **Tablet (768px–1024px)**: Reflows 4-column or 2×2 metric grids into 2 columns; stacks multi-column chart sections cleanly.
- **Mobile (390px)**: Collapses top navigation into a slide-down drawer menu, stacks all cards to 1 column, makes data tables horizontally scrollable inside their card container, and uses full-width CTA buttons.

```yaml
spacing:
  gutter-xs: 4px
  gutter-sm: 8px
  gutter-md: 16px
  gutter-lg: 24px
  gutter-xl: 32px
  section: 32px
  page-margin: 24px
```

## Elevation & Depth

Hierarchy relies on **tonal surface separation + hairline borders + soft ambient shadows**:
- Primary canvas sits at `#F7F9FC`.
- Cards sit on pure white `#FFFFFF` with a `1px solid #E8EDF4` border and a subtle ambient shadow (`0 4px 20px -2px rgba(23, 32, 51, 0.04)`).
- Primary hero metric card and active pill buttons use a soft blue linear gradient (`135deg, #2998F4 0%, #65C8F5 100%`) with a gentle sky-blue glow (`0 8px 20px -4px rgba(41, 152, 244, 0.28)`).
- No backdrop-blur or heavy dark drop shadows.

## Shapes

Generous, modern rounded corners define the SaaS analytics feel:
- Dashboard cards & panels: `20px` (`rounded-xl`)
- Inner metric tiles, chart containers, & modals: `16px` (`rounded-lg`)
- Inputs, search bars, & secondary buttons: `12px` (`rounded-md`)
- Navigation pills, primary CTAs, & status badges: `9999px` (`rounded-full`)

```yaml
rounded:
  sm: 8px
  DEFAULT: 12px
  md: 12px
  lg: 16px
  xl: 20px
  full: 9999px
```

## Motion & Micro-interaction

Motion is crisp, understated, and functional. Interactive hover states on buttons, nav pills, and table rows resolve in `150ms`. Dropdowns and modal panels enter over `200ms` with a smooth decelerating curve.

```yaml
motion:
  state-change:
    duration: 150ms
    delay: 0ms
    timingFunction: ease-out
  surface-enter:
    duration: 200ms
    delay: 0ms
    timingFunction: cubic-bezier(0.2, 0, 0, 1)
  surface-exit:
    duration: 150ms
    delay: 0ms
    timingFunction: cubic-bezier(0.3, 0, 1, 1)
```

## Voice & Content Strategy

- **Tone**: Analytical, transparent, and plain-spoken. Clearly distinguish between **Area Readiness**, **Environmental Indicator Availability**, **Heat-Risk Assessment Result**, **Data Quality**, and **Data Freshness**.
- **Capitalisation**: Sentence case for descriptions, table cells, and alerts; Title Case for page headings, navigation items, and button labels.
- **Action labels**: Verb-first (`+ New Assessment`, `Export CSV`, `Run Assessment`, `View Details`).
- **Transparency**: Clearly state deterministic rule-based logic and label all illustrative prototype figures as `Demo Data`.

## Components

Component implementations live as individual HTML sticker sheet files in
`components/`. Each file contains the canonical, styled HTML components with
`<!-- COMPONENT: name -->` comment markers. Read each file before use.

- **Badge** → `@components/badge.html` — `badge-numeric`, `badge-dot`
- **Button** → `@components/button.html` — `button-primary`, `button-icon`, `button-with-icon`
- **Card** → `@components/card.html` — `card-elevated`, `card-action`, `card-interactive`, `card-interactive-2`
- **Input Field** → `@components/input-field.html` — `input-field-text`, `input-field-icon`
- **Table** → `@components/table.html` — `table-standard`, `table-interactive`, `table-selectable`
