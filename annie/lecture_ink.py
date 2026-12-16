"""Timestamped ink stored independently of the current transcript revision."""
import json
import math
from pathlib import Path
from shutil import copyfileobj
from tempfile import NamedTemporaryFile

from annie.lecture_archive import LECTURE_ID
from annie.secure_storage import atomic_write


ASSETS = ('.pdf', '.png', '.jpg', '.jpeg', '.webp', '.bmp')
COLORS = ('#2359A4', '#C03844', '#166949', '#191919')
MAX_RECORD_BYTES = 12 * 1024 * 1024


class InkStore:
    def __init__(self, root, identity):
        if not isinstance(identity, str) or not LECTURE_ID.fullmatch(identity):
            raise ValueError('Open a valid lecture before annotating.')
        self.folder = Path(root) / 'lecture-ink' / identity
        self.index = self.folder / 'annotations.json'

    def load(self):
        if not self.index.exists():
            return {'version': 1, 'asset': '', 'strokes': []}
        try:
            if self.index.stat().st_size > MAX_RECORD_BYTES:
                raise ValueError
            state = json.loads(self.index.read_bytes())
            self._validate(state)
            return state
        except (TypeError, KeyError, ValueError):
            raise ValueError('The lecture annotations could not be read. The saved file was left unchanged.') from None

    @staticmethod
    def _validate(state):
        if (not isinstance(state, dict) or state.get('version') != 1 or
                state.get('asset') not in ('', *('slides' + ext for ext in ASSETS)) or
                not isinstance(state.get('strokes'), list)):
            raise ValueError('Invalid lecture annotations.')
        for stroke in state['strokes']:
            if not isinstance(stroke, dict):
                raise ValueError('Invalid annotation stroke.')
            time, page, points = stroke.get('time'), stroke.get('page'), stroke.get('points')
            if (type(page) is not int or not 0 <= page < 10_000 or
                stroke.get('color') not in COLORS or (time is not None and
                (type(time) not in (float, int) or not math.isfinite(time) or time < 0)) or
                not isinstance(points, list) or not 1 <= len(points) <= 1200 or
                any(not isinstance(point, list) or len(point) != 2 or
                    any(type(value) not in (float, int) or not 0 <= value <= 1 for value in point)
                    for point in points)):
                raise ValueError('Invalid annotation stroke.')

    def save(self, state):
        self._validate(state)
        data = json.dumps(state, separators=(',', ':'), allow_nan=False).encode()
        if len(data) > MAX_RECORD_BYTES:
            raise ValueError('This lecture has reached the annotation storage limit.')
        self.folder.mkdir(parents=True, exist_ok=True)
        atomic_write(self.index, data)

    def attach(self, state, source):
        source = Path(source)
        if state['strokes'] or state['asset']:
            raise ValueError('This lecture already has a canvas. Its slides and ink stay together.')
        extension = source.suffix.lower()
        if extension not in ASSETS or source.stat().st_size > (80 << 20):
            raise ValueError('Choose a PDF or slide image up to 80 MB.')
        self.folder.mkdir(parents=True, exist_ok=True)
        target = self.folder / ('slides' + extension)
        temporary = None
        try:
            with NamedTemporaryFile(dir=self.folder, delete=False) as output, source.open('rb') as input_file:
                temporary = Path(output.name)
                copyfileobj(input_file, output)
            temporary.replace(target)
            self.save({**state, 'asset': target.name})
        finally:
            if temporary:
                temporary.unlink(missing_ok=True)
        return target
