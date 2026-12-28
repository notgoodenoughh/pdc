import uuid
from django.db import models
from core.record import Record


class Folder(Record):
    name = models.CharField("Папка", max_length=80, unique=True)

    def __str__(self):
        return self.name


class Blob(models.Model):
    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    digest = models.CharField(max_length=64, unique=True)
    size = models.PositiveBigIntegerField()


class Document(Record):
    name = models.CharField("Название", max_length=220)
    folder = models.ForeignKey(Folder, blank=True, null=True, on_delete=models.PROTECT,
                               verbose_name="Папка")
    blob = models.ForeignKey(Blob, on_delete=models.PROTECT)
    favorite = models.BooleanField("В избранном", default=False)
    created = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ["-created", "-pk"]
        constraints = [models.UniqueConstraint(fields=["name", "folder", "blob"], name="drive_unique")]
