---
name: astra-watch-own-work
description: Before reporting visual, 3D, animation, video or audio work, render it, watch and listen to the result the way a reviewer would, fix what's wrong and check again from the same view. Use on any task whose output is seen or heard. Skip for pure backend changes.
---

# Watch your own work

GPT-6.3 Astra takes video and audio in natively. Use that on your own output. Every frame can look fine while the motion is wrong: in OpenAI's launch video run, the piano hands moved at 24 fps inside a 60 fps video, and Astra caught it only by watching the clip.

## Procedure

1. Decide the check before you render: what the viewer should see and hear, and for how long.
2. Render or record the real thing: a Playwright screenshot set (desktop + 390 px), a 10–20 s capture with sound, or the frames of a render.
3. Watch the full clip with audio. Then check:
   - **Motion between frames:** no jitter, no frame-rate mismatch, no morphing. A character's foot stays planted until the next step.
   - **Contact:** hands touch what they press, objects rest on surfaces, nothing floats or clips.
   - **Sync:** audio lands on the visual hit.
   - **Readability:** on-screen text stays up for 2+ seconds.
   - **Light and material:** wet vs dry surfaces react differently, no repeating texture patch visible across the room.
4. Write findings with timestamps or exact views (URL, viewport, camera position).
5. Fix, then check again **from the same view with the same movement**. Keep that check as a test if it can recur.
6. Stop only when a second full watch finds nothing new.

## The Afterlight trick

When the user reports a bug with a screenshot, ask where they were walking and which way they were looking. Save that view, reproduce the movement, fix it, and repeat the same movement. In Afterlight, a flicker at a doorway became a browser test that put the camera on both sides of the threshold ten micrometers apart and compared frames. The test later caught the same bug in new rooms.

## Don't

- Don't report "looks good" from one still frame.
- Don't warp or morph a generated image to fake motion. OpenAI's guidance for code-driven animation: realistic physics, accurate anatomy, compositional scenes.

Sources: developers.openai.com/api/docs/guides/latest-model (Code-driven animation); developers.openai.com/blog/building-afterlight-with-astra; x.com/dkundel/status/2131522632688291959.
