"""Resolve task record fields without inventing records that were never saved."""

# Older tasks may predate these fields; absence means no record is available.
OPTIONAL_TASK_FIELDS = frozenset({'last_report', 'review', 'experiments', 'attempts'})
TASK_FIELD_ALIASES = {'qa': 'review'}


def task_field_value(task, field):
    """Return the saved value, or None for a recognized absent optional field.

    Known fields retain their exact values and types. Invalid names raise a
    ValueError with available field names, rather than implying an empty record.
    """
    canonical = TASK_FIELD_ALIASES.get(field, field)
    if canonical in task:
        return task[canonical]
    if canonical in OPTIONAL_TASK_FIELDS:
        return None
    fields = sorted(set(task) | OPTIONAL_TASK_FIELDS)
    raise ValueError('Task field not found. Available task fields: ' + ', '.join(fields) + '. Alias: qa = review.')
