from django.contrib import messages
from django.db import DatabaseError
from django.shortcuts import redirect, render
from core.records import RecordForm, persist


def editor(request, form, heading, success, cancel, store=persist, **context):
    status = 200
    if request.method == "POST" and form.is_valid():
        try:
            saved = store(form)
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

