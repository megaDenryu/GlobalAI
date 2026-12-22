---
name: astra-design-brief
description: Build or redesign a page, app screen or brand surface with GPT-6.3 Astra from audience, feeling and one real reference, then screenshot desktop and mobile and fix what looks generic. Use for UI and web design. Skip for backend work.
---

# Design brief

OpenAI reports that reviewers preferred 6.3's sites over 6.2's in nearly 4 of 5 comparisons across 855 website prompts. The gain shows up when you stop dictating CSS and start describing people and feelings. An early tester who burned 18B tokens put it this way: for web design, 3D and animation he gets better results describing how it should look and feel and letting Astra pick the tools.

## Procedure

1. Delete the old "design rules" block from your prompt or AGENTS.md (keep real design tokens of a shipped product).
2. Write the brief:

```
Build <product> for <audience> who <situation>.
It should feel <three words>. Reference: <one real image, site or photo>.
The first screen is the real product, not marketing.
Generate real images where they help; no stock-looking filler.
Keep <tokens / components / copy> that already exist.
```

3. Build it, then run Playwright: desktop and 390 px mobile, light and dark if the product has both.
4. Look at the screenshots yourself. Fix overlap, cut-off text, weak contrast, empty states, and anything that looks like every other AI landing page.
5. Show both screenshots in the report.

## Two directions?

If you can't decide, use `$astra-two-options` and look at both side by side.

Sources: openai.com/index/introducing-gpt-6-3-astra (855 website prompts); developers.openai.com/api/docs/guides/latest-model; x.com/p_rabtsevich/status/2131502816808362351.
