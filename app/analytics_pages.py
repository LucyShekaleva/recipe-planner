"""Страница сайта «Аналитика»: план, приготовлено, куплено и бюджет (ТЗ 4.13)."""

from fastapi import APIRouter, Request

from app import analytics
from app.account_pages import redirect
from app.templating import site_user, templates

router = APIRouter(include_in_schema=False)


@router.get("/analytics")
def analytics_page(request: Request, period: str = analytics.DEFAULT_PERIOD):
    user = site_user(request)
    if user is None:
        return redirect("/login")
    if period not in analytics.PERIODS:
        period = analytics.DEFAULT_PERIOD
    report = analytics.report(user["id"], period)
    return templates.TemplateResponse(
        request,
        "analytics.html",
        {
            "report": report,
            "chart": analytics.chart(report["periods"]),
            "series": analytics.SERIES,
        },
        headers={"Cache-Control": "no-store"},
    )
