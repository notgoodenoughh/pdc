from .models import Bill, Paycheck
from .plan import schedule


def summary(day):
    bills = Bill.objects.filter(closed=False)
    due = list(bills.filter(due__lte=day))
    nearest = due[0] if due else bills.first()
    for bill in due or ([nearest] if nearest else []):
        plan = schedule(bill)
        bill.next_amount = plan[0].amount if plan else bill.amount
    return dict(wages=sum(w.amount for w in Paycheck.in_month(day)), next_bill=nearest,
                due_bills=due, due_sum=sum(b.next_amount for b in due))
