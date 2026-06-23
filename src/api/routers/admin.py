"""Admin observability endpoints (plan-improvements W3/W8): cost · latency ·
route mix · model-drift · error log. Guarded by officer/admin role for now;
W8 swaps this for JWT admin auth (``require_admin``)."""

from __future__ import annotations

from fastapi import APIRouter, Depends, HTTPException, Request
from pydantic import BaseModel

from src.infrastructure import telemetry
from src.infrastructure.security.admin_auth import (
    create_token,
    require_admin,
    verify_credentials,
)
from src.infrastructure.security.ratelimit import RateLimiter

router = APIRouter(prefix="/admin", tags=["admin"])

# Throttle login to blunt online brute force: 5 attempts / 5 min per client IP.
_login_limiter = RateLimiter(max_events=5, per_seconds=300)


class LoginIn(BaseModel):
    username: str
    password: str


@router.post("/login")
async def login(body: LoginIn, request: Request):
    client_ip = request.client.host if request.client else "unknown"
    allowed, retry_after = _login_limiter.check(f"login:{client_ip}")
    if not allowed:
        raise HTTPException(
            429, "Too many login attempts. Try again later.",
            headers={"Retry-After": str(int(retry_after) + 1)},
        )
    if not verify_credentials(body.username, body.password):
        raise HTTPException(401, "Invalid admin credentials.")
    return {"token": create_token(body.username), "username": body.username}


@router.get("/me")
async def me(admin: dict = Depends(require_admin)):
    return {"username": admin.get("sub"), "role": admin.get("role")}


@router.get("/observability/latency")
async def latency(admin: dict = Depends(require_admin)):
    return telemetry.latency_summary()


@router.get("/observability/cost")
async def cost(admin: dict = Depends(require_admin)):
    return telemetry.cost_summary()


@router.get("/observability/routes")
async def routes(admin: dict = Depends(require_admin)):
    return telemetry.route_distribution()


@router.get("/observability/drift")
async def drift(admin: dict = Depends(require_admin)):
    return telemetry.drift_summary()


@router.get("/observability/errors")
async def errors(admin: dict = Depends(require_admin)):
    return {"errors": telemetry.recent_errors()}


@router.get("/observability/overview")
async def overview(admin: dict = Depends(require_admin)):
    from src.services.analytics_service.aggregator import service_quality

    return {
        "latency": telemetry.latency_summary(),
        "cost": telemetry.cost_summary(),
        "routes": telemetry.route_distribution(),
        "drift": telemetry.drift_summary(),
        "errors": telemetry.recent_errors(20),
        "service_quality": await service_quality(),
        "forecast": telemetry.forecast(),
    }


@router.get("/observability/forecast")
async def forecast(
    days: int = 14, horizon: int = 7, admin: dict = Depends(require_admin)
):
    """Trend-based prediction of query volume + cost for capacity/cost planning."""
    return telemetry.forecast(days=max(2, min(days, 60)), horizon=max(1, min(horizon, 30)))


@router.post("/seed-demo")
async def seed_demo(admin: dict = Depends(require_admin)):
    """Populate dashboards with realistic demo data (telemetry rings + analytics
    tables) for a live demonstration."""
    telem = telemetry.seed_demo()
    db: dict = {}
    try:
        from src.services.analytics_service.demo import seed_demo_analytics

        db = await seed_demo_analytics()
    except Exception as exc:  # pragma: no cover
        db = {"error": str(exc)}
    return {"telemetry": telem, "analytics": db}
