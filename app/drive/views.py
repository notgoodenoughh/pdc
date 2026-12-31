import hashlib
import os
import re
import shutil
import time
from uuid import UUID

from django import forms
from django.conf import settings
from django.contrib import messages
from django.core.paginator import Paginator
from django.db import DatabaseError, transaction
from django.db.models import Count, Sum, F, Q
from django.http import FileResponse, Http404, JsonResponse, HttpResponse
from django.shortcuts import get_object_or_404, redirect, render
from django.urls import reverse
from django.views.decorators.http import require_POST, require_safe
from django.utils import timezone

from core.records import RecordForm, persist
from storage import verify_file
from core.modules import enabled
from .models import Blob, Document, Folder

MIB = 1024 ** 2
CHUNK = 4 * MIB
LIMIT = 64 * MIB
RESERVE = 2048 * MIB


def clean_name(name, limit=220):
    name = name.strip()
    if (not name.strip(". ") or len(name) > limit or
            re.search(r'[\\/:*?"<>|\x00-\x1f\x7f\u202a-\u202e\u2066-\u2069]', name)):
        raise forms.ValidationError(f"Проверьте название. До {limit} знаков без специальных символов.")
    return name


TYPES = {
    "pdf": ("PDF", "pdf"),
    "images": ("Изображения", "png jpg jpeg heic heif gif webp avif tif tiff bmp svg"),
    "docs": ("Тексты", "doc docx odt txt md rtf pages"),
    "tables": ("Таблицы", "csv xls xlsx ods numbers"),
    "media": ("Аудио и видео", "mp3 wav ogg m4a aac flac opus mp4 mov mkv webm avi"),
    "archives": ("Архивы", "zip rar 7z tar gz bz2 xz"),
}
SORT = {"size": ("Сначала крупные", "-blob__size"), "old": ("Сначала старые", "created"),
        "name": ("По названию", "name")}


def home(request):
    folders = Folder.objects.annotate(files=Count("document")).order_by("name")
    selected = request.GET.get("folder", "")
    query = request.GET.get("q", "").strip()[:220]
    mode = request.GET.get("view", "")
    items = Document.objects.select_related("folder", "blob")
    current = None
    if selected:
        current = get_object_or_404(folders, pk=number(selected))
        items = items.filter(folder=current)
    if mode == "stars":
        items = items.filter(favorite=True)
    kind = request.GET.get("type", "")
    sort = request.GET.get("sort", "")
    loose = request.GET.get("loose") == "1" and not current
    if loose:
        items = items.filter(folder=None)
    if kind in TYPES:
        extensions = Q()
        for suffix in TYPES[kind][1].split():
            extensions |= Q(name__iendswith="." + suffix)
        items = items.filter(extensions)
    elif kind == "receipts":
        if not enabled("bills"):
            raise Http404
        items = items.filter(receipt_payments__isnull=False).distinct()
    if sort in SORT:
        items = items.order_by(SORT[sort][1], "-pk")
    if query:
        items = [item for item in items if query.casefold() in item.name.casefold()]
    page = Paginator(items, 30).get_page(request.GET.get("page"))
    for item in page:
        ext = item.name.rpartition(".")[2].upper() if "." in item.name else ""
        item.ext = ext if re.fullmatch(r"[A-Z0-9]{1,5}", ext) else "Файл"
    state = getattr(settings, "VAULT_STATE", None)
    if state:
        success = state / "success.json"
        for item in page:
            try:
                stamp = success.stat().st_mtime
                marker = state / "objects" / (item.blob_id.hex + ".ok")
                item.awaiting = (stamp < item.updated.timestamp() or marker.stat().st_mtime > stamp
                                 or marker.read_text() != item.blob.digest)
            except OSError:
                item.awaiting = True
    inbox = []
    if enabled("desk"):
        from desk.models import Memo
        inbox = Memo.objects.filter(content__isnull=False, processed=False).exclude(filename="").defer("content", "text")
    params = request.GET.copy()
    params.pop("page", None)
    used = Blob.objects.aggregate(n=Sum("size"))["n"] or 0
    return render(request, "drive/home.html", dict(
        folders=folders, current=current, page=page, params=params.urlencode(), q=query,
        kind=kind, sort=sort, loose=loose, types=TYPES, sorts=SORT,
        filtered=bool(query or kind or sort or loose),
        stars=mode == "stars", used=used, free=shutil.disk_usage(settings.DATA).free,
        inbox=inbox,
        limit=LIMIT, chunk=CHUNK))


def number(value):
    if not re.fullmatch("[0-9]{1,18}", value):
        raise Http404
    return int(value)


def receive(token, name, folder_id, size, offset, part):
    if not 0 <= size <= LIMIT or not 0 <= offset <= size or len(part) > CHUNK:
        raise ValueError("Допустимый размер файла — до 64 МиБ.")
    end = offset + len(part)
    if end > size or (not part and size):
        raise ValueError("Неполная передача. Выберите файл заново.")
    name = clean_name(name)
    root = settings.DATA / "objects"
    root.mkdir(exist_ok=True, mode=0o700)
    # Разные файлы или назначения нельзя склеить даже при повторе идентификатора.
    stamp = hashlib.sha256(f"{name}/{folder_id}/{size}".encode()).hexdigest()[:24]
    stage = root / f"{token.hex}-{stamp}.part"
    with transaction.atomic():
        previous = Document.objects.select_related("blob").filter(token=token).first()
        if previous:
            if (previous.name, previous.folder_id, previous.blob.size) != (name, folder_id, size):
                raise ValueError("Загрузка изменилась. Выберите файл заново.")
            with (root / previous.blob.digest).open("rb") as saved:
                saved.seek(offset)
                if saved.read(len(part)) != part:
                    raise ValueError("Повторная передача отличается.")
            return previous
        if folder_id is not None and not Folder.objects.filter(pk=folder_id).exists():
            raise ValueError("Папка не найдена.")
        if offset == 0:
            for pending in root.glob("*.part"):
                if time.time() - pending.stat().st_mtime > 86400:
                    pending.unlink(missing_ok=True)
        if shutil.disk_usage(root).free < RESERVE + size - offset:
            raise ValueError("Мало места. Для работы PDC оставляем 2 ГиБ.")
        if offset and (not stage.exists() or stage.stat().st_size != offset):
            raise ValueError("Части не совпадают. Выберите файл заново.")
        with stage.open("ab" if offset else "wb") as stream:
            stream.write(part)
            stream.flush()
            os.fsync(stream.fileno())
        if end < size:
            return None
        with stage.open("rb") as stream:
            digest = hashlib.file_digest(stream, "sha256").hexdigest()
        blob, _ = Blob.objects.get_or_create(digest=digest, defaults={"size": size})
        target = root / digest
        if target.exists():
            verify_file(target, digest, size)
            stage.unlink()
        else:
            stage.replace(target)
        item, _ = Document.objects.get_or_create(blob=blob, name=name, folder_id=folder_id,
                                                  defaults={"token": token})
        return item


@require_POST
def upload(request):
    try:
        part = request.FILES["part"]
        if part.size > CHUNK:
            raise ValueError("Слишком большая часть.")
        item = receive(UUID(request.POST["token"]), request.POST["name"],
                       number(request.POST["folder"]) if request.POST.get("folder") else None,
                       int(request.POST["size"]), int(request.POST["offset"]), part.read())
        return JsonResponse({"saved": item.pk if item else None})
    except (KeyError, ValueError, forms.ValidationError) as error:
        return JsonResponse({"error": error.messages[0] if isinstance(error, forms.ValidationError)
                             else "Проверьте параметры загрузки." if isinstance(error, KeyError)
                             else str(error)[:150]}, status=400)
    except (OSError, DatabaseError):
        return JsonResponse({"error": "Ошибка записи. Проверьте место и повторите."}, status=503)


def open_document(pk):
    doc = get_object_or_404(Document.objects.select_related("blob"), pk=pk)
    try:
        path = settings.DATA / "objects" / doc.blob.digest
        verify_file(path, doc.blob.digest, doc.blob.size)
        stream = path.open("rb")
    except (OSError, ValueError):
        raise Http404
    return doc, stream


def download(request, pk):
    doc, stream = open_document(pk)
    return FileResponse(stream, as_attachment=True, filename=doc.name, content_type="application/octet-stream")


def image_type(header):
    for signature, fmt in ((b"\xff\xd8\xff", "jpeg"), (b"\x89PNG\r\n\x1a\n", "png"),
                           (b"GIF87a", "gif"), (b"GIF89a", "gif")):
        if header.startswith(signature):
            return "image/" + fmt
    if header.startswith(b"RIFF") and header[8:12] == b"WEBP":
        return "image/webp"
    if header[4:8] == b"ftyp":
        return {b"avif":"image/avif", b"avis":"image/avif", b"heic":"image/heic",
                b"heix":"image/heic", b"mif1":"image/heif"}.get(header[8:12])


@require_safe
def preview(request, pk):
    doc, stream = open_document(pk)
    mime = image_type(stream.read(16))
    stream.seek(0)
    if mime:
        response = FileResponse(stream, content_type=mime)
        response["X-Content-Type-Options"] = "nosniff"
        response["Content-Disposition"] = "inline"
        return response
    with stream:
        if doc.name.lower().endswith((".txt", ".md", ".csv", ".json", ".log")) and doc.blob.size <= 1024**2:
            try:
                return JsonResponse({"text": stream.read().decode("utf-8-sig")})
            except UnicodeDecodeError:
                pass
    return HttpResponse(status=415)


class FileForm(RecordForm):
    class Meta:
        model = Document
        fields = ["name", "folder", "favorite"]

    def clean_name(self):
        return clean_name(self.cleaned_data["name"])

    def clean(self):
        values = super().clean()
        if Document.objects.filter(blob=self.instance.blob, folder=values.get("folder"),
                                   name=values.get("name")).exclude(pk=self.instance.pk).exists():
            raise forms.ValidationError("Этот файл уже есть в папке.")
        return values


class FolderForm(RecordForm):
    class Meta:
        model = Folder
        fields = ["name"]

    def clean_name(self):
        return clean_name(self.cleaned_data["name"], 80)


def editor(request, form, title):
    if request.method == "POST" and form.is_valid():
        try:
            item = persist(form)
            if item:
                folder = item.pk if isinstance(item, Folder) else item.folder_id
                return redirect(reverse("files:home") + (f"?folder={folder}" if folder else ""))
            form.add_error(None, "Запись изменилась. Обновите страницу.")
        except DatabaseError:
            form.add_error(None, "Изменения не сохранены. Повторите позже.")
    return render(request, "drive/edit.html", {"form": form, "title": title})


def edit(request, pk):
    doc = get_object_or_404(Document, pk=pk)
    return editor(request, FileForm(request.POST or None, instance=doc), "Изменить файл")


def folder(request, pk=None):
    item = get_object_or_404(Folder, pk=pk) if pk else None
    return editor(request, FolderForm(request.POST or None, instance=item), "Название папки")


@require_POST
def star(request, pk):
    Document.objects.filter(pk=pk, revision=number(request.POST.get("revision", ""))).update(
        favorite=not bool(request.POST.get("remove")), revision=F("revision")+1, updated=timezone.now())
    return redirect(reverse("files:home") + "?" + request.GET.urlencode())


@require_POST
def import_memo(request, pk):
    if not enabled("desk"):
        raise Http404
    from desk.models import Memo
    item = get_object_or_404(Memo, pk=pk, content__isnull=False)
    revision = request.POST.get("process_revision")
    if revision is not None and (item.processed or str(item.revision) != revision):
        return HttpResponse("Запись изменилась. Обновите входящие.", status=409)
    try:
        data = bytes(item.content)
        token = UUID(bytes=hashlib.sha256(item.token.bytes + data).digest()[:16])
        for offset in range(0, len(data) or 1, CHUNK):
            receive(token, item.filename, None, len(data), offset, data[offset:offset+CHUNK])
        if revision is not None:
            changed = Memo.objects.filter(pk=item.pk, revision=item.revision, processed=False).update(
                processed=True, revision=F("revision") + 1, updated=timezone.now())
            if not changed:
                return HttpResponse("Файл сохранён. Запись изменилась, проверьте входящие.", status=409)
            messages.success(request, "Вложение сохранено. Исходная запись в разобранных.")
        else:
            messages.success(request, "Сохранено в файлах")
    except (OSError, ValueError, DatabaseError, forms.ValidationError):
        messages.error(request, "Не удалось сохранить вложение. Оригинал остался во входящих.")
    return redirect("/desk/?inbox=1" if revision is not None else "files:home")
