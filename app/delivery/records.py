"""Запись одной формы без дублей и потери конкурентных изменений."""

from django import forms
from django.contrib import messages
from django.db import DatabaseError, transaction
from django.shortcuts import redirect, render
from django.utils import timezone



class RecordForm(forms.ModelForm):
    revision = forms.IntegerField(widget=forms.HiddenInput, min_value=0)
    token = forms.UUIDField(widget=forms.HiddenInput)

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self.initial.update(token=self.instance.token, revision=self.instance.revision)
        for field in self.fields.values():
            if isinstance(field, forms.DecimalField):
                field.localize = True
                field.widget = forms.TextInput(attrs={"inputmode": "decimal"})
                field.widget.is_localized = True
            elif isinstance(field, forms.IntegerField) and not field.widget.is_hidden:
                field.widget.attrs["inputmode"] = "numeric"
            elif isinstance(field, forms.DateField):
                field.widget = forms.DateInput(format="%Y-%m-%d", attrs={"type": "date"})
            elif isinstance(field, forms.TimeField):
                field.widget = forms.TimeInput(format="%H:%M", attrs={"type": "time"})
            elif isinstance(field.widget, forms.Textarea):
                field.widget.attrs["rows"] = 2

    def groups(self):
        for title, keys in self.sections:
            fields = [self[key] for key in keys.split()]
            yield title, fields, any(f.errors for f in fields)


def persist(form):
    obj = form.save(commit=False)
    model = type(obj)
    revision = form.cleaned_data["revision"]
    token = form.cleaned_data["token"]
    with transaction.atomic():
        if obj.pk is None:
            previous = model.objects.filter(token=token).first()
            if previous:
                if getattr(previous, "archived", False):
                    return None
                if all(getattr(previous, k) == getattr(obj, k) for k in form.Meta.fields):
                    return previous
                return None
            obj.token = token
            obj.save(force_insert=True)
            return obj
        if obj.token != token:
            return None
        obj.revision = revision + 1
        values = {k: getattr(obj, k) for k in form.Meta.fields}
        changed = model.objects.filter(pk=obj.pk, revision=revision).update(
            **values, revision=obj.revision, updated=timezone.now())
        return obj if changed else None


def editor(request, form, heading, success, cancel, **context):
    status = 200
    if request.method == "POST" and form.is_valid():
        try:
            saved = persist(form)
        except DatabaseError:
            status = 503
            form.add_error(None, "Ошибка записи. Данные не сохранены. Повторите позже.")
        else:
            if saved:
                messages.success(request, "Сохранено")
                return redirect(success(saved))
            status = 409
            form.add_error(None, "Запись уже изменилась. Сравните варианты перед повторным вводом.")
    return render(request, "delivery/form.html", dict(
        form=form, heading=heading, groups=form.groups(), conflict=status == 409,
        cancel=cancel, **context), status=status)

