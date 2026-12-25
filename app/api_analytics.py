"""Ручки API: аналитика бюджета (ТЗ 4.13). Расчёты — в analytics.py, они общие с сайтом."""

from typing import Annotated, Literal

from fastapi import APIRouter, Query

from app import analytics
from app.api_common import UNAUTHORIZED, CurrentUser
from app.schemas import Analytics

router = APIRouter(tags=["Аналитика"])


@router.get("/api/analytics", response_model=Analytics, responses=UNAUTHORIZED)
def api_analytics(
    user: CurrentUser,
    period: Annotated[
        Literal["неделя", "месяц"],
        Query(description="По неделям (последние 12) или по месяцам (последние 6)"),
    ] = analytics.DEFAULT_PERIOD,
):
    """План, приготовлено, куплено и бюджет по неделям или месяцам, подсказки,
    самые дорогие продукты и дни в рамках калорий."""
    return analytics.report(user["id"], period)
