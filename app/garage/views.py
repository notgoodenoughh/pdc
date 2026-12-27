from django.shortcuts import get_object_or_404, render
from core.dates import today
from core.records import edit_record
from .forms import CarForm, EntryForm
from .models import Car, Entry
from .stats import metrics


def alerts(day):
    from django.db.models import Q
    car = Car.objects.first()
    km = Entry.objects.filter(odometer__isnull=False).values_list("odometer", flat=True).first()
    if km is None and car:
        km = car.odometer
    query = Q(due__lte=day)
    if km is not None:
        query |= Q(next_km__lte=km)
    return Entry.objects.filter(query, settled=False)


def home(request):
    car = Car.objects.first()
    rows = list(Entry.objects.order_by("day", "pk"))
    return render(request, "garage/home.html", dict(
        car=car, stats=metrics(car, rows), rows=reversed(rows), alerts=alerts(today())))


def profile(request):
    obj, _ = Car.objects.get_or_create(pk=1)
    form = CarForm(request.POST if request.method == "POST" else None, instance=obj)
    return edit_record(request, form, "Мой автомобиль", "garage:home", "car")


def entry(request, pk=None):
    item = get_object_or_404(Entry, pk=pk) if pk else None
    kind = request.GET.get("kind", "fuel")
    form = EntryForm(request.POST if request.method == "POST" else None, instance=item,
                     initial={} if pk else {"day": today(), "kind": kind})
    return edit_record(request, form, "Запись об автомобиле", "garage:home", "car-entry")
