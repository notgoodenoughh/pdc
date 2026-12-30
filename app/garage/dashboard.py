from .views import alerts


def summary(day):
    return dict(car_due=alerts(day)[:3])
