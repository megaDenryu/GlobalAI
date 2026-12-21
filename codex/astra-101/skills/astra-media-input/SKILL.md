---
name: astra-media-input
description: Use audio, screen recordings, whiteboard videos and reference footage as input to GPT-6.3 Astra - find moments, extract specs, turn a sketch-and-talk video into a working mockup. Use when the user hands over a recording or video. Skip for text-only tasks.
---

# Media as input

Astra understands audio and video natively, so tone, background sounds and what happens on screen reach it without a transcript. Peter Steinberger (OpenAI): many use cases "just got significantly better, faster and cheaper" now that Astra hears and watches instead of relying on transcription.

## Patterns that work

**Talk-through to prototype.** Thariq Shihipar (OpenAI) filmed himself drawing mockups on a whiteboard and talking over the user flow; Astra turned it into a fully interactive mockup.

```
Watch the attached video with sound. I sketch a <product> and talk through the flow.
Build it as a clickable prototype. Where my drawing and my words disagree, follow
my words and list the conflicts. Screenshot each screen and compare it to the
frame where I drew it.
```

**Find the moment, then zoom in.** OpenAI's video guide: use the audio to find the moment, then inspect those seconds at a higher frame rate instead of reading the whole file.

```
Listen for <the moment>. Then inspect the 5 seconds around it at a higher frame rate.
Answer with mm:ss and what you saw frame by frame.
```

**Study real motion.** Thomas Ricouard had Astra study walking, running, jumping and swimming in reference footage with video understanding before animating, and study underwater photography for the water shader.

**Review a call.** Ask for the 5 moments that matter (mm:ss + quote), tone shifts and background events a transcript would miss. Mark unsure speakers as unknown.

## Limits (API)

- Audio: up to 20 min per recording; 100 MiB upload, 50 MiB inline; wav, mp3, m4a, webm, ogg, pcm (8–48 kHz). For an hour, split into four 15-minute clips and add each clip's offset to timestamps.
- Video: `tools=[{"type": "video_read", "execution": "server"}]` with an `input_video_reference`.
- Asking several questions about one file: keep the instructions and media identical and put the question last so prompt caching kicks in.

Sources: developers.openai.com/api/docs/guides/latest-model; audio and video understanding guides (read 2026-12-12); x.com/trq212/status/2131482656366121032; x.com/steipete/status/2132570587646365909; x.com/Dimillian/status/2132850781275505054.
