"""Everything here is behind the admin login: it shows what the owner holds."""

from datetime import timedelta

from django.contrib.auth.decorators import login_required
from django.http import Http404, JsonResponse
from django.shortcuts import get_object_or_404, redirect, render
from django.urls import reverse
from django.utils import timezone
from django.views.decorators.http import require_POST

from arrows import health
from arrows.views import arrow_rows

from . import rules
from .alerts import company_message
from .forms import CloseForm, CompanyForm, PositionForm, RulesForm
from .models import Candidate, Company, Position, RulesFile, book, install

NEW_SIGNAL = timedelta(days=7)


def overview(request):
    """Open to anyone for the arrows; trades and companies only show to the owner."""
    today, rows = timezone.localdate(), arrow_rows()
    todo = [
        {
            "title": f"{row['ticker'].symbol} turned {row['stance'].signal}",
            "text": f"All three arrows turned {row['stance'].color} on {row['stance'].since:%b} {row['stance'].since.day}.",
            "url": reverse("ticker", args=[row["ticker"].symbol]),
        }
        for row in rows
        if row["stance"] and today - row["stance"].since <= NEW_SIGNAL
    ]
    context = {"rows": rows, "todo": todo, "problems": health.problems()}
    if request.user.is_authenticated:
        positions = list(Position.objects.filter(closed_on=None))
        companies = list(Company.objects.filter(is_active=True))
        for item in positions:
            text = "Expired. Close it to record the result." if item.is_expired else item.alert
            if text:
                todo.append({"title": str(item), "text": text, "url": reverse("trades")})
        for company in companies:
            if company.outside:
                todo.append(
                    {"title": "", "text": f"{company_message(company)}.", "url": reverse("companies")}
                )
        order = list(book().trades)
        found = Candidate.objects.filter(qualifies=True, kind__in=order)
        context |= {
            "positions": positions,
            "companies": companies,
            "found": sorted(found, key=lambda item: (order.index(item.kind), item.symbol)),
        }
    return render(request, "trades/overview.html", context)


@login_required
def trades(request):
    kinds = book().trades
    order = list(kinds)
    positions = list(Position.objects.all())
    closed = sorted(
        (item for item in positions if not item.is_open), key=lambda item: item.closed_on, reverse=True
    )
    context = {
        "open": [item for item in positions if item.is_open],
        "closed": closed,
        "closed_total": sum(item.profit or 0 for item in closed),
        "candidates": sorted(
            Candidate.objects.filter(kind__in=order), key=lambda item: (order.index(item.kind), item.symbol)
        ),
        "kinds": kinds.values(),
        "problems": health.problems(),
    }
    return render(request, "trades/trades.html", context)


def _form_page(request, form, title, back, **extra):
    return render(request, "trades/form.html", {"form": form, "title": title, "back": back, **extra})


@login_required
def add_position(request, kind):
    kind = book().trades.get(kind)
    if kind is None:
        raise Http404
    initial = {"opened_on": timezone.localdate()}
    if found := Candidate.objects.filter(pk=request.GET.get("from") or None, kind=kind.key).first():
        initial |= found.data["legs"] | {
            "symbol": found.symbol,
            "expiry": found.data["expiry"],
            "money": abs(found.data["credit"]),
        }
    form = PositionForm(request.POST or None, kind=kind, initial=initial)
    if form.is_valid():
        form.save()
        return redirect("trades")
    return _form_page(request, form, f"Add {kind.name}", "trades", about=kind.about)


@login_required
def edit_position(request, pk):
    position = get_object_or_404(Position, pk=pk)
    form = PositionForm(request.POST or None, instance=position, kind=position.rule)
    if form.is_valid():
        form.save()
        return redirect("trades")
    return _form_page(request, form, f"Edit {position}", "trades")


@login_required
def close_position(request, pk):
    position = get_object_or_404(Position, pk=pk, closed_on=None)
    form = CloseForm(request.POST or None, kind=position.rule, initial={"closed_on": timezone.localdate()})
    if form.is_valid():
        form.apply(position)
        return redirect("trades")
    return _form_page(request, form, f"Close {position}", "trades")


@login_required
def companies(request):
    everyone, zones = Company.objects.all(), {}
    for company in everyone:
        if zone := company.zone:
            zones.setdefault(zone["number"], zone | {"companies": []})["companies"].append(company.symbol)
    context = {"companies": everyone, "zones": [zones[number] for number in sorted(zones)]}
    return render(request, "trades/companies.html", context)


@login_required
def edit_company(request, pk=None):
    company = get_object_or_404(Company, pk=pk) if pk else None
    form = CompanyForm(request.POST or None, instance=company)
    if form.is_valid():
        form.save()
        return redirect("companies")
    title = f"Edit {company}" if company else "Add a company"
    return _form_page(request, form, title, "companies", remove=company)


@login_required
@require_POST
def remove_company(request, pk):
    get_object_or_404(Company, pk=pk).delete()
    return redirect("companies")


@login_required
def rules_file(request):
    form = RulesForm(request.POST or None, request.FILES or None)
    if form.is_valid():
        try:
            install(form.cleaned_data["file"], request.FILES["file"].name)
        except rules.RulesError as exc:
            form.add_error("file", str(exc))
        else:
            return redirect("rules_file")
    context = {"form": form, "stored": RulesFile.objects.filter(pk=1).first(), "book": book()}
    return render(request, "trades/rules.html", context)


@login_required
def download_rules(request):
    stored = get_object_or_404(RulesFile, pk=1)
    response = JsonResponse(stored.data, json_dumps_params={"indent": 2, "ensure_ascii": False})
    response["Content-Disposition"] = 'attachment; filename="rules.json"'
    return response
