"""Handler package. Import order determines which handler sees an update first."""

from __future__ import annotations

from aiogram import Router

from . import admin, feedback, matching, media, onboarding, payments, profile


def build_router() -> Router:
    root = Router(name="root")
    root.include_router(admin.router)
    root.include_router(onboarding.router)
    root.include_router(profile.router)
    root.include_router(media.router)
    root.include_router(feedback.router)
    root.include_router(payments.router)
    # matching.router contains the generic catch-all relay handler, so it must be last.
    root.include_router(matching.router)
    return root
