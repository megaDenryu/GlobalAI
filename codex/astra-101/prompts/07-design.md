# 07 · Design

### 36. Design brief
*Ours, built on OpenAI's guidance to remove broad frontend rules and describe the result.*
```
Build <product> for <audience> who <situation>. It should feel <three words>.
Reference: <one real image or site>. The first screen is the real product, not marketing.
Generate real images, no stock-looking filler.
Before finishing: Playwright screenshots on desktop + 390 px mobile, look at them,
fix overlaps and anything generic. Show me both.
```

### 37. Example: a real product
*Ours.*
```
Build the landing page for Tidepool, a tide-tracking app for surfers in Portugal.
Audience: locals who check conditions at 6am on their phone. Feeling: calm, salty, a bit nerdy
about data. Reference: the attached photo of Nazaré at dawn.
Make the first screen the actual forecast, not marketing.
Before you finish, screenshot desktop and mobile with Playwright, look at them, fix anything
that overlaps or feels generic.
```

### 38. Three directions, then commit
*Adapted from the Codex docs' UI iteration workflow.*
```
Propose 3 visual directions for <page>, each as one screenshot. Don't build the rest yet.
I'll pick one, then we iterate on one region at a time.
```

### 39. Hello world film
*Adapted from Gabriel Chua (OpenAI), who shared his one-shot prompt in the replies of his post.*
```
You are GPT-6.3 Astra. Introduce <product> to the world in one continuous, unbroken cinematic shot.
Leave viewers awestruck by what it helps them do and eager to start today.
Limits: no on-screen text except "<name>" in the final frame. <Other hard limits.>
You have full creative freedom and can use multiple agents. Surprise me.
```
