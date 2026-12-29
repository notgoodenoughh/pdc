import django.db.models.deletion
from django.db import migrations, models


def seed(apps, schema_editor):
    Goal = apps.get_model("delivery", "Goal")
    Reading = apps.get_model("delivery", "CounterReading")
    for goal in Goal.objects.filter(kind="offer", confirmed__isnull=False):
        Reading.objects.create(goal=goal, day=goal.checked, total=goal.confirmed)


class Migration(migrations.Migration):

    dependencies = [
        ('delivery', '0004_delivery_goals'),
    ]

    operations = [
        migrations.CreateModel(
            name='CounterReading',
            fields=[
                ('id', models.BigAutoField(auto_created=True, primary_key=True, serialize=False, verbose_name='ID')),
                ('recorded', models.DateTimeField(auto_now_add=True)),
                ('day', models.DateField(null=True)),
                ('total', models.PositiveIntegerField(null=True)),
                ('delta', models.IntegerField(null=True)),
                ('goal', models.ForeignKey(on_delete=django.db.models.deletion.CASCADE, related_name='readings', to='delivery.goal')),
            ],
            options={
                'ordering': ['-pk'],
            },
        ),
        migrations.RunPython(seed, migrations.RunPython.noop),
    ]
