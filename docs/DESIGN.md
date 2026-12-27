# 🎨 Offload - Private Memory Assistant

> Offload is a private AI memory assistant that turns natural notes and voice input into memories, reminders, tasks, and searchable context.

## 1. Colors

The color system is defined by scales from 50 (lightest) to 950 (darkest), alongside semantic colors for specific intents.

### Primary

| Shade | Hex | Token Variable |
|-------|-----|----------------|
| 50 | `#f5f8fa` | `--color-primary-50` |
| 100 | `#ebf0f5` | `--color-primary-100` |
| 200 | `#d0dce7` | `--color-primary-200` |
| 300 | `#abc4d8` | `--color-primary-300` |
| 400 | `#79a2c3` | `--color-primary-400` |
| 500 | `#5184ae` | `--color-primary-500` |
| 600 | `#446f92` | `--color-primary-600` |
| 700 | `#375a76` | `--color-primary-700` |
| 800 | `#2e4b63` | `--color-primary-800` |
| 900 | `#233543` | `--color-primary-900` |
| 950 | `#17222b` | `--color-primary-950` |

### Secondary

| Shade | Hex | Token Variable |
|-------|-----|----------------|
| 50 | `#fcf9f2` | `--color-secondary-50` |
| 100 | `#faf2e6` | `--color-secondary-100` |
| 200 | `#f3e1c4` | `--color-secondary-200` |
| 300 | `#efcc95` | `--color-secondary-300` |
| 400 | `#e3a94a` | `--color-secondary-400` |
| 500 | `#dd9522` | `--color-secondary-500` |
| 600 | `#ba7d1d` | `--color-secondary-600` |
| 700 | `#966617` | `--color-secondary-700` |
| 800 | `#734e12` | `--color-secondary-800` |
| 900 | `#533a13` | `--color-secondary-900` |
| 950 | `#36260d` | `--color-secondary-950` |

### Accent

| Shade | Hex | Token Variable |
|-------|-----|----------------|
| 50 | `#fbf9f3` | `--color-accent-50` |
| 100 | `#f8f2e7` | `--color-accent-100` |
| 200 | `#efe2c8` | `--color-accent-200` |
| 300 | `#e7ce9d` | `--color-accent-300` |
| 400 | `#D4A853` | `--color-accent-400` |
| 500 | `#cc9933` | `--color-accent-500` |
| 600 | `#ab812b` | `--color-accent-600` |
| 700 | `#8b6823` | `--color-accent-700` |
| 800 | `#6a501b` | `--color-accent-800` |
| 900 | `#4d3c19` | `--color-accent-900` |
| 950 | `#322710` | `--color-accent-950` |

### Neutral

| Shade | Hex | Token Variable |
|-------|-----|----------------|
| 50 | `#f8f7f7` | `--color-neutral-50` |
| 100 | `#f1f0ef` | `--color-neutral-100` |
| 200 | `#dddcd9` | `--color-neutral-200` |
| 300 | `#c6c3be` | `--color-neutral-300` |
| 400 | `#a4a098` | `--color-neutral-400` |
| 500 | `#878278` | `--color-neutral-500` |
| 600 | `#726d65` | `--color-neutral-600` |
| 700 | `#5c5851` | `--color-neutral-700` |
| 800 | `#46443e` | `--color-neutral-800` |
| 900 | `#363430` | `--color-neutral-900` |
| 950 | `#1a1917` | `--color-neutral-950` |

### Semantic Intents

| Intent | Hex | Token Variable |
|--------|-----|----------------|
| Success | `#22c55e` | `--color-success` |
| Warning | `#f59e0b` | `--color-warning` |
| Error   | `#D96B4A` | `--color-error` |

## 2. Typography

### Font Families

- **Sans (Body):** `Inter, -apple-system, BlinkMacSystemFont, sans-serif`
- **Display (Headings):** `Fraunces`
- **Mono (Code):** `ui-monospace`

### Font Sizes

| Scale | Value | Token Variable |
|-------|-------|----------------|
| xs | `0.5rem` | `--font-size-xs` |
| sm | `0.594rem` | `--font-size-sm` |
| base | `0.781rem` | `--font-size-base` |
| lg | `0.875rem` | `--font-size-lg` |
| xl | `1.1rem` | `--font-size-xl` |
| 2xl | `1.5rem` | `--font-size-2xl` |
| 3xl | `2.625rem` | `--font-size-3xl` |
| 4xl | `2.75rem` | `--font-size-4xl` |

### Font Weights

| Name | Weight | Token Variable |
|------|--------|----------------|
| normal | `400` | `--font-weight-normal` |
| medium | `500` | `--font-weight-medium` |
| semibold | `600` | `--font-weight-semibold` |
| bold | `700` | `--font-weight-bold` |
| extrabold | `800` | `--font-weight-extrabold` |

## 3. Spacing & Sizing

| Scale | Value | Token Variable |
|-------|-------|----------------|
| 0 | `0` | `--spacing-0` |
| 1 | `0.125rem` | `--spacing-1` |
| 3 | `0.625rem` | `--spacing-3` |
| 4 | `1rem` | `--spacing-4` |
| 6 | `1.375rem` | `--spacing-6` |
| 10 | `2.5rem` | `--spacing-10` |
| 14 | `3.5rem` | `--spacing-14` |

## 4. Borders & Shadows

### Border Radius

| Name | Value | Token Variable |
|------|-------|----------------|
| none | `0` | `--radius-none` |
| sm | `0.4375rem` | `--radius-sm` |
| md | `0.75rem` | `--radius-md` |
| lg | `1rem` | `--radius-lg` |
| xl | `1.5rem` | `--radius-xl` |
| 2xl | `6.25rem` | `--radius-2xl` |
| full | `9999px` | `--radius-full` |

### Shadows

| Name | Value | Token Variable |
|------|-------|----------------|
| sm | `rgba(0, 0, 0, 0.03) 0px 1px 0px 0px, rgba(0, 0, 0, 0.05) 0px 8px 18px 0px` | `--shadow-sm` |
| md | `rgba(26, 25, 23, 0.05) 0px 2px 8px 0px` | `--shadow-md` |
| lg | `rgba(26, 25, 23, 0.04) 0px 2px 12px 0px, rgba(212, 168, 83, 0.06) 0px 0px 0px 1px` | `--shadow-lg` |
| xl | `rgba(26, 25, 23, 0.06) 0px 2px 20px 0px` | `--shadow-xl` |
