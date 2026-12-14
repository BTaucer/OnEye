set dotenv-load

# Trigger a Dokploy redeploy of the compose stack
deploy:
    curl -sSf -X POST "${DOKPLOY_URL}/api/compose.deploy" \
        -H "Content-Type: application/json" \
        -H "x-api-key: ${DOKPLOY_API_KEY}" \
        -d "{\"composeId\":\"${DOKPLOY_COMPOSE_ID}\"}"
    @echo "Compose deploy triggered."

# Django makemigrations
mm:
    cd backend && uv run manage.py makemigrations

# Backend tests + layer check
test:
    cd backend && uv run pytest -q
    python3 ~/.claude/plugins/cache/toolbox/toolbox/0.20.0/skills/django/scripts/check_layers.py backend
