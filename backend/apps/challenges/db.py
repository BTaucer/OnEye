from django.db.models import IntegerField, Subquery


class SubqueryCount(Subquery):
    """Correlated `COUNT(*)` over a queryset that contains an `OuterRef`; no GROUP BY tricks."""

    template = "(SELECT COUNT(*) FROM (%(subquery)s) _count)"
    output_field = IntegerField()
