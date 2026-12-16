"""Portable iCalendar snapshots of local classes and confirmed deadlines."""
import datetime as dt
import hashlib

from annie.deadlines import DeadlineStore, TZ
from annie.planner import LocalCalendarStore


def _text(value):
    return str(value or '').replace('\\', '\\\\').replace('\r\n', '\n').replace('\r', '\n')\
        .replace('\n', '\\n').replace(';', '\\;').replace(',', '\\,')


def _utc(value):
    return value.astimezone(dt.timezone.utc).strftime('%Y%m%dT%H%M%SZ')


def _fold(line):
    pieces = []
    current = ''
    size = 0
    for char in line:
        length = len(char.encode())
        if size + length > 75:
            pieces.append(current)
            current, size = ' ', 1
        current += char
        size += length
    return '\r\n'.join(pieces + [current])


def export_calendar(root, first, weeks=4, *, now=None):
    if weeks not in range(1, 17):
        raise ValueError('Choose from 1 to 16 weeks.')
    start = dt.datetime.combine(first, dt.time(), TZ)
    end = start + dt.timedelta(weeks=weeks)
    calendar = LocalCalendarStore(root)
    events = {}
    for offset in range(weeks):
        for row in calendar.events(first + dt.timedelta(weeks=offset)):
            events[row['id']] = (
                row['summary'], row.get('location', ''),
                dt.datetime.fromisoformat(row['start']['dateTime']),
                dt.datetime.fromisoformat(row['end']['dateTime']))
    for row in DeadlineStore(root).load():
        if row.get('status', 'open') != 'open':
            continue
        try:
            due = dt.datetime.fromisoformat(row.get('due_at') or '')
            if due.utcoffset() is None or not start <= due < end:
                continue
        except (TypeError, ValueError):
            continue
        title = ' · '.join(part for part in (row.get('course'), row.get('title')) if part)
        events['deadline-' + row['id']] = (f'Due: {title}', '', due, None)

    lines = ['BEGIN:VCALENDAR', 'VERSION:2.0', 'PRODID:-//Lecture Studio//Local Plan//EN', 'CALSCALE:GREGORIAN']
    stamp = _utc(now or dt.datetime.now(dt.timezone.utc))
    for key, (title, room, starts, ends) in sorted(events.items(), key=lambda item: item[1][2]):
        identity = hashlib.sha256(key.encode()).hexdigest()[:32]
        lines.extend(('BEGIN:VEVENT', f'UID:{identity}@lecturestudio.local', f'DTSTAMP:{stamp}',
                      f'DTSTART:{_utc(starts)}', f'SUMMARY:{_text(title)}'))
        if ends is not None:
            lines.append(f'DTEND:{_utc(ends)}')
        if room:
            lines.append(f'LOCATION:{_text(room)}')
        lines.append('END:VEVENT')
    lines.append('END:VCALENDAR')
    return ('\r\n'.join(map(_fold, lines)) + '\r\n').encode(), len(events)
