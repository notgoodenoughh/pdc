from django import forms
from core.dates import today
from core.records import RecordForm
from .models import Car, Entry


class CarForm(RecordForm):
    class Meta:
        model = Car
        fields = "make model year odometer engine gearbox fuel obd note".split()

    def clean_year(self):
        value = self.cleaned_data["year"]
        if value and value > today().year + 1:
            raise forms.ValidationError("Проверьте год выпуска.")
        return value


class EntryForm(RecordForm):
    class Meta:
        model = Entry
        fields = "kind day odometer paid litres station full note work_km due next_km settled".split()

    def clean(self):
        data = super().clean()
        if data.get("day") and data["day"] > today():
            self.add_error("day", "Для будущего события используйте напоминание.")
        if (data.get("kind") == "meter" or data.get("work_km") is not None) and data.get("odometer") is None:
            self.add_error("odometer", "Укажите показания одометра.")
        if data.get("kind") != "fuel" and any(data.get(k) for k in ("station", "litres", "full")):
            self.add_error("kind", "Уберите данные заправки или выберите «Заправка».")
        if not any(data.get(k) is not None for k in ("paid", "odometer", "litres", "due", "next_km")) and not data.get("note"):
            raise forms.ValidationError("Укажите хотя бы одно значение или описание.")
        return data
