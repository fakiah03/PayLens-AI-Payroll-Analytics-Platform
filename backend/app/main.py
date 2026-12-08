from fastapi import FastAPI, Request
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse
from slowapi import Limiter, _rate_limit_exceeded_handler
from slowapi.errors import RateLimitExceeded
from slowapi.middleware import SlowAPIMiddleware
from slowapi.util import get_remote_address

from backend.app.api import admin, analytics, anomalies, assistant, auth, dashboard, employees, forecasts, payroll, reports
from backend.app.core.config import get_settings
from backend.app.db.session import Base, engine

settings = get_settings()

limiter = Limiter(key_func=get_remote_address, default_limits=[settings.RATE_LIMIT_DEFAULT])

app = FastAPI(
    title="PayLens AI — Intelligent Payroll Analytics & Automation API",
    version="1.0.0",
    description=(
        "Enterprise-grade payroll processing, Isolation Forest anomaly detection, "
        "chronological time-series forecasting, and privacy-preserving AI payroll assistant."
    ),
)

app.state.limiter = limiter
app.add_exception_handler(RateLimitExceeded, _rate_limit_exceeded_handler)
app.add_middleware(SlowAPIMiddleware)

app.add_middleware(
    CORSMiddleware,
    allow_origins=settings.cors_origins_list,
    allow_credentials=True,
    allow_methods=["GET", "POST", "PUT", "DELETE", "OPTIONS"],
    allow_headers=["Authorization", "Content-Type"],
)


@app.middleware("http")
async def add_security_headers(request: Request, call_next):
    response = await call_next(request)
    response.headers["X-Content-Type-Options"] = "nosniff"
    response.headers["X-Frame-Options"] = "DENY"
    response.headers["Referrer-Policy"] = "strict-origin-when-cross-origin"
    return response


@app.on_event("startup")
def on_startup():
    Base.metadata.create_all(bind=engine)


@app.get("/api/health", tags=["System"])
def health_check():
    return {
        "status": "healthy",
        "service": settings.APP_NAME,
        "version": "1.0.0",
        "ai_assistant_mode": "gemini" if bool(settings.GEMINI_API_KEY) else "local_analytics",
    }


app.include_router(auth.router)
app.include_router(dashboard.router)
app.include_router(employees.router)
app.include_router(payroll.router)
app.include_router(anomalies.router)
app.include_router(forecasts.router)
app.include_router(analytics.router)
app.include_router(assistant.router)
app.include_router(reports.router)
app.include_router(admin.router)
