# Deployment

Docker Compose starts the API, web app, and Qdrant with a persistent Qdrant volume and mounted local `data/` artifacts. Qdrant is optional for API capability: search falls back to lexical mode if its index or model is unavailable.

This Compose configuration is intended for local development. It is not a hardened production deployment. A production deployment needs pinned image and dependency versions, managed secrets, network policy, backups, retention controls, request limits, authentication for administrative functions, and load testing. The application can run locally without a paid cloud or AI service.
