# AI Codebase Archaeologist

Evidence-first codebase exploration and change intelligence. Full source upgrade based on the team's existing project, not a mockup or patch installer.

**Bắt đầu:** [BAT_DAU.md](BAT_DAU.md) · [OAuth GitHub & Google](docs/OAUTH_SETUP.md) · [Cấu hình tham số Qwen](docs/QWEN_MODEL_CONFIG.md) · [AI training](research/README.md) · [Verification](TEST_RESULTS.md) · [Current scope](docs/IMPLEMENTATION_STATUS.md).

```powershell
ollama pull qwen3:4b
py -3 scripts/configure_local.py
docker compose up -d --build
```

Open http://localhost:3000. Existing `.env` is never overwritten. Read the startup guide for port conflicts, OAuth, optional semantic embeddings, and GPU training.

Stack: Next.js / React / TypeScript; FastAPI / Python; PostgreSQL; parser worker; Qwen through Ollama or a configured OpenAI-compatible provider. Local development only; production deployment requires independent security and load testing.

**Bàn giao Qwen đã train cho thành viên:** [docs/AI_HANDOFF.md](docs/AI_HANDOFF.md).
