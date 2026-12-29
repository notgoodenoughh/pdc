import django.core.validators
import uuid
from decimal import Decimal
from django.db import migrations, models


class Migration(migrations.Migration):

    dependencies = [
        ('bills', '0003_payment_receipt'),
    ]

    operations = [
        migrations.CreateModel(
            name='Paycheck',
            fields=[
                ('id', models.BigAutoField(auto_created=True, primary_key=True, serialize=False, verbose_name='ID')),
                ('token', models.UUIDField(default=uuid.uuid4, editable=False, unique=True)),
                ('revision', models.PositiveIntegerField(default=0, editable=False)),
                ('updated', models.DateTimeField(auto_now=True)),
                ('day', models.DateField(verbose_name='Дата поступления')),
                ('kind', models.CharField(choices=[('salary', 'Зарплата'), ('advance', 'Аванс')], max_length=8, verbose_name='Выплата')),
                ('amount', models.DecimalField(decimal_places=2, max_digits=13, validators=[django.core.validators.MinValueValidator(Decimal('0.01'))], verbose_name='Получено на руки, ₽')),
                ('archived', models.BooleanField(default=False, verbose_name='Убрать из итогов')),
            ],
            options={
                'ordering': ['-day', '-pk'],
            },
        ),
    ]
