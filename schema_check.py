import math

SCHEMA = {
    "subscriber_id": {"type": "str", "required": True},
    "plan_id": {"type": "str", "required": True, "allowed": ["P01", "P02", "P03", "P04", "P05", "P06", "P07", "P08"]},
    "contract": {"type": "str", "required": True, "allowed": ["month-to-month", "one-year", "two-year"]},
    "tenure_months": {"type": "int", "required": True, "min": 1, "max": 72},
    "monthly_charges_inr": {"type": "float", "required": True, "min": 1, "max": 3000},
    "support_calls_30d": {"type": "int", "required": True, "min": 0, "max": 20},
    "autopay": {"type": "str", "required": True, "allowed": ["Yes", "No"]},
}


def safe_int(value):
    try:
        n = float(value)
        if not math.isfinite(n) or not n.is_integer():
            return None
        return int(n)
    except (ValueError, TypeError, OverflowError):
        return None


def safe_float(value):
    try:
        n = float(value)
        return n if math.isfinite(n) else None
    except (ValueError, TypeError, OverflowError):
        return None


def validate_record(record, schema):
    errors = []
    for field, rules in schema.items():
        value = record.get(field)
        if value is None or str(value).strip() in ('', 'NA', 'null', 'None'):
            if rules.get('required'):
                errors.append((field, 'required'))
            continue
        kind = rules['type']
        if kind == 'int':
            value = safe_int(value)
        elif kind == 'float':
            value = safe_float(value)
        elif kind == 'str' and not isinstance(value, str):
            value = None
        if value is None:
            errors.append((field, 'type'))
            continue
        if 'min' in rules and value < rules['min']:
            errors.append((field, 'min'))
        if 'max' in rules and value > rules['max']:
            errors.append((field, 'max'))
        if 'allowed' in rules and value not in rules['allowed']:
            errors.append((field, 'allowed'))
    return errors
