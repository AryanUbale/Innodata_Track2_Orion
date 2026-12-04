---
title: SiteGuard AI Backend
emoji: 🦺
colorFrom: yellow
colorTo: gray
sdk: docker
app_port: 8000
pinned: false
---

# SiteGuard AI: backend API

FastAPI backend for the SiteGuard AI visual benchmark
([source](https://github.com/AryanUbale/track2_temp)). The image rebuilds the
`siteguard_v2` dataset from its seed and preloads saved Gemini evaluation runs,
so the dashboard shows real results without any model API key.

Set a `SITEGUARD_API_KEY` secret in the Space settings to lock the endpoints
that start new jobs; read-only endpoints stay open for the dashboard.
