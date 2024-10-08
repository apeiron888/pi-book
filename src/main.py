from fastapi import FastAPI

from src.middleware import RequestIDMiddleware, TenantContextMiddleware
from src.errors.middleware import ErrorHandlerMiddleware
from src.auth.router import router as auth_router
from src.tenants.router import router as tenants_router
from src.accounts.router import router as accounts_router
from src.transactions.router import router as transactions_router
from src.audit.router import router as audit_router
from src.budgets.router import router as budgets_router
from src.approvals.router import router as approvals_router
from src.ledger.router import router as ledger_router
from src.reports.router import router as reports_router
from src.notifications.router import router as notifications_router


def create_app() -> FastAPI:
    app = FastAPI(title="FlowLedger", version="0.1.0")

    app.add_middleware(ErrorHandlerMiddleware)
    app.add_middleware(RequestIDMiddleware)
    app.add_middleware(TenantContextMiddleware)

    app.include_router(auth_router)
    app.include_router(tenants_router)
    app.include_router(accounts_router)
    app.include_router(transactions_router)
    app.include_router(audit_router)
    app.include_router(budgets_router)
    app.include_router(approvals_router)
    app.include_router(ledger_router)
    app.include_router(reports_router)
    app.include_router(notifications_router)

    return app


app = create_app()
