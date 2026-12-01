"""Pure schedule logic (no Tk, no hardware): validation, persistence clean-up and due-time matching."""
import re
from datetime import datetime, timedelta, time as dtime

DAY_NAMES = ('Mon', 'Tue', 'Wed', 'Thu', 'Fri', 'Sat', 'Sun')
ACTIONS = {'effect': 'Start an effect', 'preset': 'Apply a colour preset', 'on': 'Turn lighting on', 'off': 'Turn lighting off'}
NEEDS_TARGET = frozenset({'effect', 'preset'})
MAX_SCHEDULES = 50
_TIME_RE = re.compile(r'^\s*(\d{1,2}):(\d{2})\s*$')


def parse_time(text):
    match = _TIME_RE.match(str(text))
    if not match:
        raise ValueError('Time must look like 22:30.')
    hour, minute = int(match.group(1)), int(match.group(2))
    if not (0 <= hour <= 23 and 0 <= minute <= 59):
        raise ValueError('Time must be between 00:00 and 23:59.')
    return '%02d:%02d' % (hour, minute)


def parse_date(text):
    try:
        return datetime.strptime(str(text).strip(), '%Y-%m-%d').date()
    except ValueError as exc:
        raise ValueError('Date must look like 2026-12-31.') from exc


def build(name, time_text, days, action, target, enabled=True, schedule_id=None, date=None):
    """Validate user input and return a clean schedule dict (raises ValueError with a friendly message)."""
    name = str(name).strip()
    if not name:
        raise ValueError('Give the schedule a name.')
    if len(name) > 40:
        raise ValueError('Schedule names can be at most 40 characters.')
    date_text = ''
    if date:
        day = parse_date(date)
        date_text = day.isoformat()
        clean_days = [day.weekday()]
    else:
        clean_days = sorted({int(d) for d in days if str(d).isdigit() and 0 <= int(d) <= 6})
    if not clean_days:
        raise ValueError('Choose at least one day.')
    if action not in ACTIONS:
        raise ValueError('Choose what the schedule should do.')
    target = str(target or '')
    if action in NEEDS_TARGET and not target:
        raise ValueError('Choose an effect.' if action == 'effect' else 'Choose a colour preset.')
    return {'id': schedule_id or '', 'name': name, 'time': parse_time(time_text), 'days': clean_days,
            'action': action, 'target': target if action in NEEDS_TARGET else '', 'enabled': bool(enabled), 'date': date_text}


def new_id(existing):
    used = {s['id'] for s in existing}
    number = 1
    while 's%d' % number in used:
        number += 1
    return 's%d' % number


def sanitize(raw):
    """Clean whatever was loaded from disk; invalid entries are dropped, never crash startup."""
    result, seen = [], set()
    if not isinstance(raw, list):
        return result
    for item in raw[:MAX_SCHEDULES]:
        try:
            if not isinstance(item, dict):
                continue
            sid = str(item.get('id') or '')
            if not sid or sid in seen:
                continue
            clean = build(item.get('name', ''), item.get('time', ''), item.get('days', []), item.get('action', ''),
                          item.get('target', ''), item.get('enabled', True) is True, sid, item.get('date') or None)
        except (ValueError, TypeError):
            continue
        seen.add(sid)
        result.append(clean)
    return result


def describe_days(days, date=''):
    if date:
        return 'Once · ' + date
    days = sorted(days)
    if days == list(range(7)):
        return 'Every day'
    if days == [0, 1, 2, 3, 4]:
        return 'Weekdays'
    if days == [5, 6]:
        return 'Weekends'
    return ', '.join(DAY_NAMES[d] for d in days)


def describe(schedule, target_label=None):
    action = ACTIONS[schedule['action']]
    if schedule['action'] in NEEDS_TARGET:
        action += ': ' + (target_label or schedule['target'])
    return '%s  ·  %s  ·  %s' % (schedule['time'], describe_days(schedule['days'], schedule.get('date', '')), action)


def due(schedules, now, fired):
    """Schedules that should run at `now` (minute precision); `fired` maps id -> 'YYYY-MM-DD HH:MM' already run."""
    stamp = now.strftime('%Y-%m-%d %H:%M')
    clock = now.strftime('%H:%M')
    today = now.strftime('%Y-%m-%d')
    return [s for s in schedules if s['enabled'] and s['time'] == clock and now.weekday() in s['days'] and (not s.get('date') or s['date'] == today) and fired.get(s['id']) != stamp]


def _at(day, time_text):
    hour, minute = (int(part) for part in time_text.split(':'))
    return datetime.combine(day, dtime(hour, minute))


def next_run(schedule, now):
    """Next datetime this schedule will fire strictly after `now`, or None (expired one-time schedule)."""
    if schedule.get('date'):
        candidate = _at(parse_date(schedule['date']), schedule['time'])
        return candidate if candidate > now else None
    for offset in range(8):
        day = now.date() + timedelta(days=offset)
        if day.weekday() in schedule['days']:
            candidate = _at(day, schedule['time'])
            if candidate > now:
                return candidate
    return None


def is_expired(schedule, now):
    return bool(schedule.get('date')) and _at(parse_date(schedule['date']), schedule['time']) <= now


def describe_next(moment, now):
    minutes = int((moment - now).total_seconds() // 60)
    if moment.date() == now.date():
        day = 'Today'
    elif moment.date() == now.date() + timedelta(days=1):
        day = 'Tomorrow'
    else:
        day = DAY_NAMES[moment.weekday()] + moment.strftime(' %d %b')
    if minutes >= 1440:
        relative = '%dd %dh' % (minutes // 1440, (minutes % 1440) // 60)
    elif minutes >= 60:
        relative = '%dh %dm' % (minutes // 60, minutes % 60)
    elif minutes >= 1:
        relative = '%dm' % minutes
    else:
        relative = 'under a minute'
    return '%s %s  ·  in %s' % (day, moment.strftime('%H:%M'), relative)


def conflict_partners(schedules):
    """Map schedule id -> names of enabled schedules that would fire in the same minute on a shared day."""
    live = [s for s in schedules if s['enabled']]
    result = {}
    for index, first in enumerate(live):
        for second in live[index + 1:]:
            if first['time'] != second['time'] or not (set(first['days']) & set(second['days'])):
                continue
            if first.get('date') and second.get('date') and first['date'] != second['date']:
                continue
            result.setdefault(first['id'], []).append(second['name'])
            result.setdefault(second['id'], []).append(first['name'])
    return result


def active_id(schedules, fired):
    """The enabled schedule that fired most recently in this session (what the keyboard is currently set to)."""
    best, best_stamp = None, ''
    for item in schedules:
        stamp = fired.get(item['id'], '')
        if item['enabled'] and stamp and stamp > best_stamp:
            best, best_stamp = item['id'], stamp
    return best


def status(schedule, now, current_active, conflicted):
    if not schedule['enabled'] or is_expired(schedule, now):
        return 'disabled'
    if schedule['id'] in conflicted:
        return 'conflict'
    if schedule['id'] == current_active:
        return 'active'
    return 'upcoming'


def duplicate(schedule, existing):
    name = (schedule['name'][:34] + ' copy') if len(schedule['name']) > 34 else schedule['name'] + ' copy'
    return build(name, schedule['time'], schedule['days'], schedule['action'], schedule['target'], False, new_id(existing), schedule.get('date') or None)


def summary(schedules, now, fired):
    conflicted = conflict_partners(schedules)
    current = active_id(schedules, fired)
    counts = {'active': 0, 'upcoming': 0, 'disabled': 0, 'conflict': 0}
    soonest = None
    for item in schedules:
        state = status(item, now, current, conflicted)
        counts[state] += 1
        if item['enabled']:
            moment = next_run(item, now)
            if moment and (soonest is None or moment < soonest[1]):
                soonest = (item, moment)
    return counts, soonest
