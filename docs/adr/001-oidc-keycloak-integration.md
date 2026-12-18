# ADR-001: OIDC Provider - Keycloak

## Status
Accepted

## Context
The AI Gateway requires an identity provider for authentication and authorization. The system must support:
- Single Sign-On (SSO) for users accessing OpenWebUI and Management Dashboard
- Role-Based Access Control (RBAC) with roles: Administrator, Project Owner, Developer, Viewer
- Token-based authentication for API access
- Self-hosted deployment on a single VPS
- Integration with existing infrastructure (Caddy reverse proxy)

## Decision
Use **Keycloak** as the OIDC provider.

## Rationale
| Factor | Keycloak | Alternatives (Authentik, Authelia, Dex) |
|--------|----------|----------------------------------------|
| Maturity | 10+ years, production-hardened | Newer, less battle-tested |
| Features | Full OIDC/SAML, user federation, fine-grained RBAC, admin UI | Limited RBAC, no user federation |
| Self-hosted | First-class support | Varies |
| Resource usage | Moderate (JVM, ~1-2GB RAM) | Lower (Go/Rust) but fewer features |
| Community/Enterprise | Large ecosystem, Red Hat backing | Smaller communities |
| Integration | Standard OIDC, well-documented APIs | Standard OIDC but fewer extensions |

Keycloak's comprehensive feature set (user federation, protocol mappers, fine-grained permissions, admin console) outweighs its higher resource footprint. The single VPS (8-16GB RAM) can accommodate Keycloak with tuned JVM heap settings.

## Consequences
### Positive
- Complete OIDC/OAuth2/SAML support out of the box
- Admin UI for user/role/client management
- User federation (LDAP, Active Directory) for future enterprise needs
- Protocol mappers for custom claims (roles, project memberships)
- Standard token introspection and revocation endpoints

### Negative
- Higher memory usage (~1-2GB JVM heap)
- JVM startup latency
- More complex configuration than lightweight alternatives
- Requires PostgreSQL database (shared with Gateway)

### Mitigations
- Tune JVM heap: `-Xms512m -Xmx1g` for VPS constraints
- Run Keycloak in dev mode with optimized settings for development
- Share PostgreSQL instance with Gateway (separate schema)
- Use Keycloak's built-in health checks for monitoring

## Implementation Notes
- Realm: `ai-gateway`
- Clients: `openwebui` (public), `management-ui` (confidential), `gateway-api` (bearer-only)
- Roles: `administrator`, `project_owner`, `developer`, `viewer` (realm roles)
- Group-based project membership mapped via protocol mappers
- Token lifetime: Access 15min, Refresh 24h
- Caddy handles TLS termination, forwards to Keycloak on HTTP 8080

## Related Decisions
- ADR-011: Secret encryption with libsodium (Keycloak client secrets)
- ADR-012: OpenWebUI integration via virtual models + Pipe Functions