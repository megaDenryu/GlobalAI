# 06 · Worlds, 3D and renderers

### 30. The Afterlight starter
*Thomas Ricouard (OpenAI), verbatim, from "Building a photorealistic browser game with GPT-6.3 Astra". Run in Persistent mode.*
```
Build me the most photorealistic first-person experience you can get running in a browser. I want to
see how far we can push a custom game engine with HDR and a global illumination system built from
first principles.

I'm imagining an abandoned municipal swimming pool. It's been empty for years. Broken tiles, graffiti,
a little water left in the deep end, traces of people who've been living there. It's filthy. But
outside it's a beautiful sunny day, late in the afternoon. Low sunlight comes through the broken
windows and holes in the roof. I want to see it hit the wet tiles and light up a wall the sun never
touches.

I want to feel like I'm walking through this place with a body camera. Let me walk right up to
things, look down at my feet, and turn around. The view back into the room should be just as
convincing as the opening shot.

Study real photos for scale, materials, and light. Build the scene in code. Work out what you can
bake ahead of time and what needs to react as I move.
```
Add: `Start with one room. Give me a local link as soon as I can walk around.`

### 31. Your own place
*Template from the same method.*
```
Build <a place you want to explore> as a first-person experience in the browser.
It's <era / state / weather / time of day>. I want to see <one light or material moment>.
I want to be able to <what I can do there>. Study real photos for scale, materials and light.
Decide what to bake and what must react as I move. If I'll want <day-night / destruction>, plan for it now.
One room first, then a local link. WebGL, WebGPU and Blender are examples, not requirements.
```

### 32. Plan the next area, don't build it
*Thomas Ricouard (OpenAI), verbatim.*
```
Walk me through the transition and what I'd see and hear room by room. I want it pristine, full of
pool toys, and increasingly eerie. Don't implement it yet.
```

### 33. Research a lost place, then model it
*Adapted from the Sutro Baths demo (launch night).*
```
Recreate <a lost building / place / object> in Blender.
Research first: find original plans, period photos and descriptions, and list your sources with
what each one tells you. Model it to match the plans. Where sources disagree, say which one you
followed. Render a 20 s flythrough, watch it, fix what's off.
```

### 34. Port and compare engines
*Idea from Thomas Ricouard, who had Astra port Afterlight to Unreal Engine 5.9 overnight and compare.*
```
Port <scene> from <engine A> to <engine B>. Same settings, same resolution, same camera path.
Render matching frames from both and put them side by side. Write what each engine does better
and why, with the frame numbers that show it.
```

### 35. Faster and prettier
*Idea from Thomas Ricouard: Astra reimplemented Afterlight's lighting and some scenes went from 35 to 70 FPS at 5K.*
```
Reimplement <system, e.g. the lighting> so it looks better and runs faster.
Measure FPS at <resolution> on <3 fixed camera positions> before and after.
Keep the change only if both the frames look at least as good and FPS goes up. Show both.
```
