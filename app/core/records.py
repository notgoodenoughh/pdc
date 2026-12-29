"""Запись одной формы без дублей и потери конкурентных изменений."""

from django import forms
from django.db import DatabaseError, transaction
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

    def can_write(self):
        return True

    def groups(self):
        for title, keys in self.sections:
            fields = [self[key] for key in keys.split()]
            yield title, fields, any(f.errors for f in fields)


def persist(form):
    fields = [*form.Meta.fields, *getattr(form, "extra_fields", ())]
    obj = form.save(commit=False)
    model = type(obj)
    revision = form.cleaned_data["revision"]
    token = form.cleaned_data["token"]
    with transaction.atomic():
        if not form.can_write():
            return None
        if obj.pk is None:
            previous = model.objects.filter(token=token).first()
            if previous:
                if getattr(previous, "archived", False):
                    return None
                if all(getattr(previous, k) == getattr(obj, k) for k in fields):
                    return previous
                return None
            obj.token = token
            obj.save(force_insert=True)
            return obj
        if obj.token != token:
            return None
        obj.revision = revision + 1
        values = {k: getattr(obj, k) for k in fields}
        changed = model.objects.filter(pk=obj.pk, revision=revision).update(
            **values, revision=obj.revision, updated=timezone.now())
        return obj if changed else None


def edit_record(request, form, title, back, kind):
    from django.contrib import messages
    from django.shortcuts import redirect, render
    status = 200
    if request.method == "POST" and form.is_valid():
        try:
            result = persist(form)
        except DatabaseError:
            status = 503
            form.add_error(None, "Ошибка сохранения. Повторите позже.")
        else:
            if result:
                messages.success(request, "Сохранено")
                return redirect(back)
            status = 409
            form.add_error(None, "Запись изменилась. Сравните с сохранённой версией.")
    return render(request, "record.html", dict(form=form, title=title, back=back, kind=kind),
                  status=status)
