"""Pydantic v2 DTOs for real database-aggregated dashboard and salesperson reports."""

from __future__ import annotations

import uuid
from decimal import Decimal

from pydantic import BaseModel


class SalespersonStatsSummary(BaseModel):
    salesperson_id: uuid.UUID
    full_name: str
    email: str
    assigned_leads_total: int
    active_leads: int
    converted_leads: int
    upcoming_follow_ups: int
    overdue_follow_ups: int
    pending_bookings: int
    approved_bookings: int
    booked_property_value_inr: Decimal
    collected_revenue_inr: Decimal


class AdminDashboardSummaryResponse(BaseModel):
    total_projects: int
    published_projects: int
    total_units: int
    available_units: int
    on_hold_units: int
    reserved_units: int
    booked_units: int
    sold_units: int
    total_customers: int
    active_leads: int
    leads_by_status: dict[str, int]
    upcoming_follow_ups: int
    overdue_follow_ups: int
    pending_booking_approvals: int
    average_construction_progress_percent: Decimal
    booked_property_value_inr: Decimal
    pending_booking_value_inr: Decimal
    requested_booking_amount_inr: Decimal
    collected_revenue_inr: Decimal
    revenue_classification_note: str
    salesperson_breakdown: list[SalespersonStatsSummary]
