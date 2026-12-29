from calendar import Calendar
from datetime import date, timedelta

from django import forms
from django.contrib import messages
from django.db import DatabaseError
from django.http import Http404
from django.shortcuts import get_object_or_404, redirect, render
from django.urls import reverse

from core.records import RecordForm, persist
from .models import Goal, Schedule
from .periods import bounds, today
from .progress import cards
from .records import editor


class GoalForm(RecordForm):
    class Meta:
        model = Goal
        fields = "first last amount target checked confirmed archived".split()

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        if self.instance.kind == "offer":
            self.fields["target"].required = True
            self.fields["amount"].label = "Бонус сверх заказов, ₽"
            self.sections = [("", "first last target amount"),
                             ("Сверить с Яндекс Про", "checked confirmed")]
            self.fields["checked"].help_text = "Включая все смены этой даты."
        else:
            self.fields["first"].label = "Любой день нужного периода"
            self.sections = [("", "amount first")]
            self.fields["last"].required = False
        if self.instance.pk:
            self.sections.append(("", "archived"))

    def can_write(self):
        # SQLite IMMEDIATE исключает вторую запись между повторной проверкой и INSERT.
        obj = self.instance
        if obj.archived or obj.kind == "offer":
            return True
        matches = Goal.objects.filter(first=obj.first, kind=obj.kind, archived=False)
        matches = matches.exclude(pk=obj.pk) if obj.pk else matches.exclude(token=self.cleaned_data["token"])
        if matches.exists():
            self.add_error(None, "На этот период уже сохранена другая цель.")
            return False
        return True

    def clean(self):
        data = super().clean()
        kind = self.instance.kind
        if data.get("amount") is not None and data["amount"] <= 0:
            self.add_error("amount", "Укажите положительную сумму.")
        first = data.get("first")
        if not first:
            return data
        if kind != "offer":
            try:
                first, last = bounds({"on": first.isoformat(), "period": kind})
            except OverflowError:
                raise forms.ValidationError("Проверьте дату.")
            data.update(first=first, last=last, target=None, checked=None, confirmed=None)
            if not data.get("archived") and Goal.objects.filter(
                    first=first, kind=kind, archived=False).exclude(
                        token=data.get("token")).exists():
                raise forms.ValidationError("На этот период уже есть цель. Измените её.")
        else:
            last = data.get("last")
            if last and last < first:
                self.add_error("last", "Укажите дату не раньше начала.")
            if data.get("target") == 0:
                self.add_error("target", "Нужно хотя бы одно вручение.")
            checked = data.get("checked")
            if bool(checked) != (data.get("confirmed") is not None):
                raise forms.ValidationError("Для сверки заполните и дату, и счётчик.")
            if checked and last and not first <= checked <= min(today(), last):
                self.add_error("checked", "Нужен прошедший день цели или сегодня.")
        return data


def edit(request, kind=None, pk=None):
    if pk:
        goal = get_object_or_404(Goal, pk=pk)
    else:
        if kind not in ("offer", "week", "month"):
            raise Http404
        goal = Goal(kind=kind, first=today())
    form = GoalForm(request.POST if request.method == "POST" else None, instance=goal)
    back = reverse("delivery:goals")
    intro = ("Укажите условия предложения. Если цель уже началась, можно сверить счётчик ниже."
             if goal.kind == "offer" else
             "Остаток после топлива, вывода и прочих расходов. Выходы отметьте в календаре целей.")
    return editor(request, form, goal.get_kind_display(), lambda _: back, back, intro=intro)


class ScheduleForm(RecordForm):
    days = forms.MultipleChoiceField(required=False, widget=forms.CheckboxSelectMultiple)

    class Meta:
        model = Schedule
        fields = ["days"]

    def clean_days(self):
        return sorted(set(self.cleaned_data["days"]))


def goals(request):
    now = today()
    try:
        month = date.fromisoformat(request.GET.get("month", now.isoformat())).replace(day=1)
        if not 2 <= month.year <= 9998:
            raise ValueError
    except ValueError:
        raise Http404
    weeks = Calendar().monthdayscalendar(month.year, month.month)
    days = [month.replace(day=d) for week in weeks for d in week if d]
    schedule = Schedule.objects.filter(month=month).first() or Schedule(month=month)
    form = ScheduleForm(request.POST if request.method == "POST" else None, instance=schedule)
    form.fields["days"].choices = [(d.isoformat(), d.day) for d in days]
    status = 200
    if request.method == "POST" and form.is_valid():
        try:
            if persist(form):
                messages.success(request, "Выходы обновлены")
                return redirect(request.get_full_path())
            status = 409
            form.add_error(None, "График изменился. Обновите страницу.")
        except DatabaseError:
            status = 503
            form.add_error(None, "График не сохранён. Обновите страницу и повторите.")
    archive = request.GET.get("archive") == "1"
    items = Goal.objects.filter(archived=archive).order_by("-last", "-pk")
    if not archive:
        items = list(items.filter(last__gte=now).order_by("last", "pk")) + list(items.filter(last__lt=now))
    return render(request, "delivery/goals.html", dict(
        kinds=Goal._meta.get_field("kind").choices, weekdays="Пн Вт Ср Чт Пт Сб Вс".split(),
        cards=cards(list(items), now), archive=archive, form=form, month=month,
        offset=range(month.weekday()), previous=month-timedelta(days=1),
        following=days[-1]+timedelta(days=1), now=now), status=status)
