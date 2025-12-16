#!/bin/bash

# Data Scientist Helper Agent - Startup Script
# =============================================

set -e

echo "🚀 Starting Data Scientist Helper Agent..."
echo ""

# Check if .env exists
if [ ! -f .env ]; then
    echo "📋 Creating .env file from template..."
    cp .env.example .env
    echo "⚠️  Please edit .env and add your OPENAI_API_KEY"
    echo "   Then run this script again."
    exit 1
fi

# Check for required environment variables
if grep -q "sk-your-openai-api-key-here" .env; then
    echo "❌ Error: Please update OPENAI_API_KEY in .env file"
    exit 1
fi

echo "📦 Building and starting services..."
echo ""

# Build and start all services
docker compose up --build -d

echo ""
echo "⏳ Waiting for services to be ready..."
sleep 10

# Check health
echo ""
echo "🔍 Checking service health..."
echo ""

# Wait for services
MAX_RETRIES=30
RETRY_COUNT=0

while [ $RETRY_COUNT -lt $MAX_RETRIES ]; do
    if curl -s http://localhost:8000/health > /dev/null 2>&1; then
        echo "✅ Agent API is ready"
        break
    fi
    echo "   Waiting for Agent API..."
    sleep 5
    RETRY_COUNT=$((RETRY_COUNT + 1))
done

if [ $RETRY_COUNT -eq $MAX_RETRIES ]; then
    echo "❌ Agent API failed to start. Check logs with: docker compose logs agent"
    exit 1
fi

echo ""
echo "============================================"
echo "🎉 Data Scientist Helper Agent is running!"
echo "============================================"
echo ""
echo "📊 Frontend UI:     http://localhost:3000"
echo "🔌 Agent API:       http://localhost:8000"
echo "📈 Langfuse:        http://localhost:3001"
echo ""
echo "MCP Servers:"
echo "   Vega-Lite:       http://localhost:8001"
echo "   Python Executor: http://localhost:8002"
echo "   Pipeline:        http://localhost:8003"
echo ""
echo "============================================"
echo ""
echo "📝 First time setup for Langfuse:"
echo "   1. Go to http://localhost:3001"
echo "   2. Create an account"
echo "   3. Create a new project and get API keys"
echo "   4. Add keys to .env file (LANGFUSE_SECRET_KEY, LANGFUSE_PUBLIC_KEY)"
echo "   5. Restart with: docker compose restart agent"
echo ""
echo "To stop: docker compose down"
echo "To view logs: docker compose logs -f"
echo ""
