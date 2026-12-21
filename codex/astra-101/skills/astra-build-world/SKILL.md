---
name: astra-build-world
description: Build a photoreal 3D world, scene or game in the browser (or Blender/Unreal) the way OpenAI's Afterlight was built - describe the place and feeling, one room first, a playable link early, then steer from inside it. Use for 3D scenes, games and interactive films. Skip for flat UI.
---

# Build a world (the Afterlight method)

Thomas Ricouard (OpenAI) built Afterlight, a photoreal abandoned pool you can walk around in the browser, with GPT-6.3 Astra in Persistent mode. The first walkable room arrived 28 minutes after the first prompt; the pool was being tested at 4K inside the first hour.

## 1. Describe the place, not the tools

Say what you want to see, feel and do. Leave the engine choice to Astra; tell it WebGL or Blender are examples, not requirements. In Afterlight, Astra chose Three.js and wrote its own C++ path tracer for baked light.

```
Build me the most photorealistic first-person experience you can get running in a
browser. <What tech you want pushed, e.g. a global illumination system built from
first principles, with HDR.>

I'm imagining <the place, its history, its state, the time of day, the light>.
I want to see <one specific light or material moment>.

I want to feel like <how I move through it>. Let me walk right up to things, look
down at my feet and turn around. The view back should be as convincing as the
opening shot.

Study real photos for scale, materials and light. Build the scene in code. Work out
what you can bake ahead of time and what needs to react as I move.

Start with one room. Give me a local link as soon as I can walk around.
```

## 2. Decide early what moves

Baked light is fast and beautiful but fixed. If you want a day-night cycle, a moving sun or walls you can knock down, say it in the first prompt; it changes what can be computed ahead of time.

## 3. Steer from inside

Play it, then send short, specific feedback (see `$astra-steer-run`): "The wall textures are too repetitive", "Put as much detail into the yard I can see through the hole as into the pool", "Can we have 100 times as much clutter?" For bugs, send a screenshot plus where you were walking and which way you looked.

## 4. Check it like a player

Run `$astra-watch-own-work`. Ask for the resolution actually rendered (Afterlight added a native-resolution setting after the image looked soft on 4K).

## Ask for a plan when the next area is big

```
Walk me through the transition and what I'd see and hear room by room.
Don't implement it yet.
```

Sources: developers.openai.com/blog/building-afterlight-with-astra (Dec 14, 2026); x.com/Dimillian/status/2132153148768985162; developers.openai.com/api/docs/guides/latest-model.
