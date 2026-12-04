---
title: SiteGuard AI Backend
emoji: 🦺
colorFrom: yellow
colorTo: gray
sdk: gradio
app_file: app.py
pinned: false
---

# SiteGuard AI: backend API

FastAPI backend for the SiteGuard AI visual benchmark
([source](https://github.com/AryanUbale/track2_temp)). On start it rebuilds the
`siteguard_v2` dataset from its seed and loads saved Gemini evaluation runs, so
the dashboard shows real results without any model API key.
