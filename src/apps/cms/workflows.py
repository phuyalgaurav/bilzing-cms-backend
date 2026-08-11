"""Connected tenant workflows built on the concrete CMS domain models."""

from decimal import Decimal
from uuid import uuid4

from django.db import transaction
from django.utils import timezone
from django.utils.text import slugify
from rest_framework.exceptions import ValidationError

from .audit import record_activity
from .models import CmsWorkflowLink
from .resource_models import (
    Appointments,
    Applications,
    Customers,
    Deliveries,
    Invoices,
    Leads,
    Memberships,
    Orders,
    PaymentRequests,
    QuoteRequests,
    Quotations,
    RecurringSubscriptions,
    StockItems,
    StockMovements,
    Students,
    Treatments,
)


def _slug(model, label):
    base = slugify(label)[:180] or model.__name__.lower()
    return f"{base}-{uuid4().hex[:10]}"


def _link(source_path, source, target_path, target, relation):
    return CmsWorkflowLink.objects.get_or_create(
        source_path=source_path,
        source_slug=source.slug,
        target_path=target_path,
        target_slug=target.slug,
        relation=relation,
    )[0]


def _linked_source(payment):
    return CmsWorkflowLink.objects.filter(
        target_path="payment-requests",
        target_slug=payment.slug,
    ).first()


def _customer(name, email="", phone=""):
    if email:
        existing = Customers.objects.filter(email__iexact=email).first()
        if existing:
            return existing
    return Customers.objects.create(
        title=name,
        slug=_slug(Customers, name),
        name=name,
        email=email or None,
        phone=phone or None,
        operational_status="active",
    )


def _payment_for(source_path, source, amount, *, order=None, relation="payment"):
    existing_link = CmsWorkflowLink.objects.filter(
        source_path=source_path,
        source_slug=source.slug,
        target_path="payment-requests",
        relation=relation,
    ).first()
    if existing_link:
        return PaymentRequests.objects.filter(slug=existing_link.target_slug).first()
    amount = Decimal(amount or 0)
    payment = PaymentRequests.objects.create(
        title=f"Payment for {source.title or source.slug}",
        slug=_slug(PaymentRequests, f"payment-{source.slug}"),
        order_record=order,
        order_id=order.order_number if order else source.slug,
        amount=amount,
        currency="USD",
        operational_status="pending",
    )
    _link(source_path, source, "payment-requests", payment, relation)
    return payment


def _mark_order_paid(order, request):
    allocations = []
    requested_by_stock = {}
    for line in order.line_items.select_related("product", "variant"):
        stock_query = StockItems.objects
        if line.variant_id:
            stock_item = stock_query.filter(variant=line.variant).order_by("pk").first()
        elif line.product_id:
            stock_item = stock_query.filter(product=line.product).order_by("pk").first()
        else:
            stock_item = None
        if stock_item:
            allocations.append((line, stock_item.pk))
            requested_by_stock[stock_item.pk] = (
                requested_by_stock.get(stock_item.pk, Decimal("0"))
                + Decimal(line.quantity)
            )

    locked_stock = {
        stock.pk: stock
        for stock in StockItems.objects.select_for_update()
        .filter(pk__in=requested_by_stock)
        .order_by("pk")
    }
    for stock_id, requested in requested_by_stock.items():
        available = locked_stock[stock_id].quantity or Decimal("0")
        if requested > available:
            raise ValidationError(
                {
                    "stock": (
                        f"Insufficient stock for {locked_stock[stock_id].name}: "
                        f"{available} available, {requested} required."
                    )
                }
            )

    if order.operational_status != "paid":
        order.operational_status = "paid"
        order.save(update_fields=("operational_status", "updated_at"))
        record_activity(request, "orders", order, "payment_confirmed")
    for line, stock_id in allocations:
        stock_item = locked_stock[stock_id]
        reference = order.order_number or order.slug
        movement, created = StockMovements.objects.get_or_create(
            stock_item=stock_item,
            reason="order_paid",
            reference=reference,
            defaults={"quantity_delta": -line.quantity, "notes": "Reserved for paid order."},
        )
        if created:
            stock_item.quantity = (stock_item.quantity or Decimal("0")) + movement.quantity_delta
            stock_item.save(update_fields=("quantity", "updated_at"))
    delivery, _ = Deliveries.objects.get_or_create(
        order_record=order,
        defaults={
            "title": f"Delivery for {order.order_number or order.slug}",
            "slug": _slug(Deliveries, f"delivery-{order.slug}"),
            "order_id": order.order_number or order.slug,
            "address": order.shipping_address,
            "operational_status": "pending",
        },
    )
    _link("orders", order, "deliveries", delivery, "delivery")


def _payment_paid(payment, request):
    if payment.order_record_id:
        _mark_order_paid(payment.order_record, request)
    link = _linked_source(payment)
    if not link:
        return
    if link.source_path == "memberships":
        membership = Memberships.objects.filter(slug=link.source_slug).first()
        if membership:
            membership.operational_status = "active"
            membership.save(update_fields=("operational_status", "updated_at"))
            record_activity(request, "memberships", membership, "membership_activated")
    elif link.source_path == "recurring-subscriptions":
        subscription = RecurringSubscriptions.objects.filter(slug=link.source_slug).first()
        if subscription:
            subscription.operational_status = "active"
            subscription.save(update_fields=("operational_status", "updated_at"))
            record_activity(request, "recurring-subscriptions", subscription, "subscription_activated")
    elif link.source_path == "appointments":
        appointment = Appointments.objects.filter(slug=link.source_slug).first()
        if appointment:
            appointment.operational_status = "confirmed"
            appointment.save(update_fields=("operational_status", "updated_at"))
            record_activity(request, "appointments", appointment, "booking_paid")
    elif link.source_path == "invoices":
        invoice = Invoices.objects.filter(slug=link.source_slug).first()
        if invoice:
            invoice.operational_status = "paid"
            invoice.paid_at = timezone.now()
            invoice.save(update_fields=("operational_status", "paid_at", "updated_at"))
            record_activity(request, "invoices", invoice, "invoice_paid")


def run_connected_workflow(resource_path, instance, target, request):
    """Apply deterministic cross-module effects after a validated transition."""

    with transaction.atomic():
        if resource_path == "orders":
            if target == "confirmed":
                payment = _payment_for("orders", instance, instance.amount, order=instance)
                record_activity(request, "orders", instance, "payment_requested", {"payment": payment.slug})
            elif target == "paid":
                _mark_order_paid(instance, request)
        elif resource_path == "payment-requests" and target == "paid":
            _payment_paid(instance, request)
        elif resource_path == "appointments" and target == "requested":
            service_price = instance.service_record.price if instance.service_record_id else 0
            payment = _payment_for("appointments", instance, service_price)
            record_activity(request, "appointments", instance, "payment_requested", {"payment": payment.slug})
        elif resource_path == "memberships" and target == "pending":
            plan_price = instance.plan_record.price if instance.plan_record_id else 0
            payment = _payment_for("memberships", instance, plan_price)
            record_activity(request, "memberships", instance, "payment_requested", {"payment": payment.slug})
        elif resource_path == "recurring-subscriptions" and target == "pending":
            plan_price = instance.plan_record.price if instance.plan_record_id else 0
            payment = _payment_for("recurring-subscriptions", instance, plan_price)
            record_activity(request, "recurring-subscriptions", instance, "payment_requested", {"payment": payment.slug})
        elif resource_path == "invoices" and target == "sent":
            payment = _payment_for("invoices", instance, instance.amount)
            record_activity(request, "invoices", instance, "payment_requested", {"payment": payment.slug})
        elif resource_path == "leads" and target == "qualified":
            customer = _customer(instance.name, instance.email or "", instance.phone or "")
            _link("leads", instance, "customers", customer, "customer")
            record_activity(request, "leads", instance, "customer_created", {"customer": customer.slug})
        elif resource_path == "leads" and target == "proposal":
            customer_link = CmsWorkflowLink.objects.filter(
                source_path="leads", source_slug=instance.slug, target_path="customers", relation="customer"
            ).first()
            customer = Customers.objects.filter(slug=customer_link.target_slug).first() if customer_link else _customer(instance.name, instance.email or "", instance.phone or "")
            quote_request = QuoteRequests.objects.create(
                title=f"Quote request for {instance.name}",
                slug=_slug(QuoteRequests, f"quote-request-{instance.slug}"),
                customer=customer,
                name=instance.name,
                email=instance.email,
                requirements=instance.notes or "",
                operational_status="reviewing",
            )
            _link("leads", instance, "quote-requests", quote_request, "quote_request")
            record_activity(request, "leads", instance, "quote_request_created", {"quote_request": quote_request.slug})
        elif resource_path == "quote-requests" and target == "quoted":
            quotation = Quotations.objects.create(
                title=f"Quote for {instance.name}",
                slug=_slug(Quotations, f"quotation-{instance.slug}"),
                customer_record=instance.customer,
                quote_request=instance,
                customer=instance.customer.name if instance.customer_id else instance.name,
                operational_status="draft",
            )
            _link("quote-requests", instance, "quotations", quotation, "quotation")
            record_activity(request, "quote-requests", instance, "quotation_created", {"quotation": quotation.slug})
        elif resource_path == "quotations" and target == "accepted":
            invoice = Invoices.objects.create(
                title=f"Invoice for {instance.customer}",
                slug=_slug(Invoices, f"invoice-{instance.slug}"),
                customer_record=instance.customer_record,
                customer=instance.customer,
                amount=instance.amount,
                subtotal=instance.amount or 0,
                operational_status="draft",
            )
            _link("quotations", instance, "invoices", invoice, "invoice")
            record_activity(request, "quotations", instance, "invoice_created", {"invoice": invoice.slug})
        elif resource_path == "applications" and target == "enrolled":
            student = None
            if instance.email:
                student = Students.objects.filter(
                    email__iexact=instance.email,
                    program_record=instance.program_record,
                ).first()
            if student is None:
                student = Students.objects.create(
                    title=instance.applicant,
                    slug=_slug(Students, instance.applicant),
                    name=instance.applicant,
                    email=instance.email,
                    program=instance.program,
                    program_record=instance.program_record,
                    operational_status="active",
                    enrolled_at=timezone.localdate(),
                )
            _link("applications", instance, "students", student, "enrollment")
            record_activity(request, "applications", instance, "student_enrolled", {"student": student.slug})
        elif resource_path == "treatments" and target == "completed":
            patient = instance.patient_record
            if patient and patient.customer_id and instance.cost:
                invoice = Invoices.objects.create(
                    title=f"Treatment invoice for {patient.name}",
                    slug=_slug(Invoices, f"treatment-{instance.slug}"),
                    customer_record=patient.customer,
                    customer=patient.name,
                    amount=instance.cost,
                    subtotal=instance.cost,
                    operational_status="draft",
                )
                _link("treatments", instance, "invoices", invoice, "treatment_invoice")
                record_activity(request, "treatments", instance, "invoice_created", {"invoice": invoice.slug})
        elif resource_path == "property-inquiries" and target == "viewing":
            customer = instance.customer or _customer(instance.name, instance.email or "", instance.phone or "")
            if not instance.customer_id:
                instance.customer = customer
                instance.save(update_fields=("customer", "updated_at"))
            appointment = Appointments.objects.create(
                title=f"Viewing: {instance.property or instance.name}",
                slug=_slug(Appointments, f"viewing-{instance.slug}"),
                customer_record=customer,
                customer=customer.name,
                date=instance.preferred_viewing_at.date() if instance.preferred_viewing_at else None,
                start_time=(instance.preferred_viewing_at.strftime("%H:%M") if instance.preferred_viewing_at else ""),
                service="Property viewing",
                operational_status="requested",
            )
            _link("property-inquiries", instance, "appointments", appointment, "viewing")
            record_activity(request, "property-inquiries", instance, "viewing_scheduled", {"appointment": appointment.slug})
