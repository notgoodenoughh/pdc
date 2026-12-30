from .models import Task, Memo


def summary(day):
    tasks = Task.objects.filter(completed__isnull=True, due__lte=day)
    return dict(todo=tasks[:4], task_count=tasks.count(),
                unread=Memo.objects.filter(processed=False).count())
