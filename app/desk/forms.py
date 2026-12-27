from pathlib import Path
from django import forms
from core.records import RecordForm
from .models import Memo, Task


class MemoForm(RecordForm):
    extra_fields = ("filename", "content")
    attachment = forms.FileField(label="Файл до 5 МБ", required=False)

    class Meta:
        model = Memo
        fields = ["text"]

    def clean(self):
        data = super().clean()
        file = data.get("attachment")
        if file:
            if file.size > 5 * 1024**2:
                self.add_error("attachment", "Файл больше 5 МБ.")
                return data
            suffix = Path(file.name).suffix.lower()
            if suffix not in (".pdf", ".png", ".jpg", ".jpeg", ".heic", ".webp", ".txt", ".md", ".xlsx", ".csv"):
                self.add_error("attachment", "Поддерживаются изображения, PDF, Markdown, текст, CSV и XLSX.")
                return data
            self.instance.filename = Path(file.name).stem[:160] + suffix
            self.instance.content = file.read()
            if not data.get("text") and suffix in (".md", ".txt"):
                try:
                    data["text"] = self.instance.content.decode("utf-8-sig").replace("\x00", "")[:16000]
                except UnicodeError:
                    pass
        if not data.get("text") and not file and not self.instance.filename:
            self.add_error("text", "Добавьте текст или прикрепите файл.")
        return data


class TaskForm(RecordForm):
    extra_fields = ("anchor", "source_id")
    class Meta:
        model = Task
        fields = ["title", "due", "repeat"]

    def clean(self):
        data = super().clean()
        if data.get("repeat") and not data.get("due"):
            self.add_error("due", "Для повтора укажите дату.")
        if data.get("due") and (self.instance.due != data["due"] or self.instance.repeat != data.get("repeat")):
            self.instance.anchor = data["due"].day
        return data
