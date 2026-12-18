# ADR-002: Hybrid LiteLLM + Custom Adapters for Provider Integration

## Status
Accepted

## Context
The AI Gateway must support multiple LLM provider types:
1. **API Providers** (OpenRouter, OpenAI, Anthropic, Azure OpenAI, etc.) - Standard REST APIs with OpenAI-compatible interfaces
2. **Browser Providers** (ChatGPT.com, GapGPT.ir, etc.) - Web-based interfaces requiring browser automation
3. **Local Models** (Ollama, vLLM, etc.) - Self-hosted inference endpoints

The Gateway owns routing decisions (project → provider account → model), while provider adapters handle protocol normalization.

## Decision
Use a **hybrid approach**:
- **LiteLLM Proxy** for all API providers (OpenAI-compatible normalization, load balancing, fallbacks, callbacks)
- **Custom Provider Adapters** for browser providers and any API providers not supported by LiteLLM
- Gateway routes to LiteLLM for API providers, directly to custom adapters for browser providers

## Rationale
| Approach | Pros | Cons |
|----------|------|------|
| **LiteLLM only** | Unified interface, built-in fallbacks, cost tracking, 100+ providers | No browser provider support, opaque routing, single point of failure |
| **Custom only** | Full control, browser support | Reinventing 100+ provider integrations, maintenance burden |
| **Hybrid (Chosen)** | Best of both: LiteLLM handles API complexity, custom handles browser | Two integration paths, routing logic in Gateway |

LiteLLM excels at API provider normalization (100+ providers, streaming, tool calling, cost tracking, callbacks). Browser providers fundamentally require Playwright-based automation which LiteLLM cannot provide. The Gateway's routing engine decides the path per project route.

## Consequences
### Positive
- Leverage LiteLLM's mature provider ecosystem for API providers
- Custom browser worker framework for web-based providers
- Gateway maintains routing authority (STRICT/MANUAL_FALLBACK/AUTHORIZED_AUTO_FALLBACK)
- Clear separation: LiteLLM = API normalization, Gateway = routing + authZ + audit

### Negative
- Two integration patterns to maintain
- LiteLLM config must stay in sync with Gateway's provider/account registry
- Potential version drift between LiteLLM and Gateway expectations
- LiteLLM adds a network hop for API providers

### Mitigations
- Gateway syncs provider/account/model data to LiteLLM config.yaml on changes
- Version-pinned LiteLLM image in Docker Compose
- Health checks for both LiteLLM and custom adapters
- Gateway falls back to direct provider calls if LiteLLM unhealthy (configurable)

## Architecture
```
Gateway Routing Engine
    │
    ├── Project Route → API Provider Account
    │       └──→ LiteLLM Proxy (http://litellm:4000)
    │                └──→ OpenRouter / OpenAI / Anthropic / etc.
    │
    └── Project Route → Browser Provider Account
            └──→ Browser Worker (WebSocket)
                     └──→ Playwright → ChatGPT.com / GapGPT.ir
```

## LiteLLM Integration Details
- Gateway writes `litellm_config.yaml` with model list mapped to provider accounts
- Each model entry includes `model_info` with `provider_account_id` for audit trail
- LiteLLM callbacks push usage/cost to Gateway audit log
- LiteLLM router handles provider-level fallbacks (NOT project-level - Gateway owns that)
- Gateway calls LiteLLM `/v1/chat/completions` with `model=project-route-id`

## Custom Provider Adapter Protocol
See `packages/contracts/provider_adapter.py` (ProviderAdapter Protocol).

## Related Decisions
- ADR-012: OpenWebUI integration via virtual models + Pipe Functions
- ADR-013: Routing policy engine
- TASK-OWU-006/015: Provider Adapter Interface
- TASK-OWU-601/606: Browser Adapter Interface