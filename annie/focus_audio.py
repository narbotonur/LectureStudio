"""100% local real-time ambient focus sound synthesis (Brown Noise, Soft Rain, Pink Noise)."""
import threading

import numpy as np

AMBIENT_SOUNDS = (
    ('off', 'Off'),
    ('brown', 'Brown'),
    ('rain', 'Rain'),
    ('pink', 'Pink'),
)
VALID_AMBIENT_SOUNDS = frozenset(key for key, _ in AMBIENT_SOUNDS)


def _exp_kernel(decay: float, taps: int) -> np.ndarray:
    idx = np.arange(taps, dtype=np.float32)
    kernel = np.power(np.float32(decay), idx, dtype=np.float32)
    kernel /= np.float32(np.sum(kernel))
    return kernel


class _StreamingFIR:
    """Overlap-save stereo causal FIR filter preserving continuity across blocks."""

    def __init__(self, kernel: np.ndarray):
        self.kernel = np.asarray(kernel, dtype=np.float32)
        self.tail_len = max(0, len(self.kernel) - 1)
        self.tails = np.zeros((2, self.tail_len), dtype=np.float32)

    def reset(self):
        self.tails.fill(0.0)

    def process(self, stereo: np.ndarray) -> np.ndarray:
        if self.tail_len == 0:
            return stereo * self.kernel[0]
        frames = stereo.shape[0]
        out = np.empty_like(stereo, dtype=np.float32)
        for ch in range(2):
            ext = np.concatenate((self.tails[ch], stereo[:, ch]))
            out[:, ch] = np.convolve(ext, self.kernel, mode='valid').astype(np.float32, copy=False)
            self.tails[ch] = ext[-self.tail_len:] if frames > 0 else self.tails[ch]
        return out


class AmbientNoiseSynthesizer:
    """Synthesizes smooth, endless, non-repeating ambient focus soundscapes locally."""

    def __init__(self, sample_rate: int = 22050, seed=None):
        self.sample_rate = max(8000, int(sample_rate))
        self._rng = np.random.default_rng(seed)

        # Warm brown noise (deep bass wash minus ultra-slow DC drift)
        self._brown_lp = _StreamingFIR(_exp_kernel(0.985, 192))
        self._dc_lp = _StreamingFIR(_exp_kernel(0.996, 256))

        # Balanced pink-like multi-band shaping
        self._pink_low = _StreamingFIR(_exp_kernel(0.982, 160))
        self._pink_mid = _StreamingFIR(_exp_kernel(0.90, 64))
        self._pink_hi = _StreamingFIR(_exp_kernel(0.55, 24))

        # Rain air bed + gentle droplet envelope
        self._rain_air = _StreamingFIR(_exp_kernel(0.42, 16))
        self._rain_dc = _StreamingFIR(_exp_kernel(0.94, 64))
        self._rain_warm = _StreamingFIR(_exp_kernel(0.96, 96))
        self._drop_fir = _StreamingFIR(_exp_kernel(0.965, 96))

        self._gain = 0.0
        self._last_mode = 'off'

    def reset(self):
        self._gain = 0.0
        self._last_mode = 'off'
        for flt in (
            self._brown_lp, self._dc_lp,
            self._pink_low, self._pink_mid, self._pink_hi,
            self._rain_air, self._rain_dc, self._rain_warm, self._drop_fir,
        ):
            flt.reset()

    def _stereo_white(self, frames: int, width: float = 0.35) -> np.ndarray:
        shared = self._rng.standard_normal(frames).astype(np.float32)
        diff = self._rng.standard_normal(frames).astype(np.float32)
        left = (1.0 - width) * shared + width * diff
        right = (1.0 - width) * shared - width * diff
        return np.column_stack((left, right)).astype(np.float32, copy=False)

    def generate(self, frames: int, mode: str, target_gain: float = 1.0) -> np.ndarray:
        """Return a stereo float32 buffer of shape (frames, 2) bounded within [-0.95, 0.95]."""
        n = max(0, int(frames))
        if n == 0:
            return np.zeros((0, 2), dtype=np.float32)

        kind = mode if mode in VALID_AMBIENT_SOUNDS else 'off'
        if kind != self._last_mode:
            # Smoothly blend from previous volume if turning off or switching soundscape.
            if self._last_mode == 'off':
                self._gain = 0.0
            self._last_mode = kind

        if kind == 'off':
            self._gain = 0.0
            return np.zeros((n, 2), dtype=np.float32)

        raw = self._stereo_white(n, width=0.32 if kind != 'rain' else 0.45)

        if kind == 'brown':
            warm = self._brown_lp.process(raw)
            dry = warm - self._dc_lp.process(warm) * 0.65
            shaped = np.tanh(dry * 3.8).astype(np.float32, copy=False) * 0.55

        elif kind == 'pink':
            low = self._pink_low.process(raw)
            mid = self._pink_mid.process(raw)
            hi = self._pink_hi.process(raw)
            mix = 0.52 * low + 0.33 * mid + 0.15 * hi
            shaped = np.tanh(mix * 2.4).astype(np.float32, copy=False) * 0.52

        else:
            # 'rain': airy canopy wash + soft filtered thunder warmth + sparse raindrops
            air = self._rain_air.process(raw) - 0.85 * self._rain_dc.process(raw)
            warm_bed = self._rain_warm.process(raw)
            drops_raw = np.zeros((n, 2), dtype=np.float32)
            # Sparse soft droplets (~14 droplets/sec across L/R)
            drop_prob = min(0.015, 14.0 / float(self.sample_rate))
            for ch in range(2):
                mask = self._rng.random(n) < drop_prob
                if np.any(mask):
                    amps = self._rng.uniform(0.35, 1.0, size=int(np.sum(mask))).astype(np.float32)
                    signs = self._rng.choice(np.array([-1.0, 1.0], dtype=np.float32), size=len(amps))
                    drops_raw[mask, ch] = amps * signs
            drops = self._drop_fir.process(drops_raw) * 1.9
            mix = 0.44 * air + 0.28 * warm_bed + 0.28 * drops
            shaped = np.tanh(mix * 1.9).astype(np.float32, copy=False) * 0.54

        tgt = max(0.0, min(1.0, float(target_gain)))
        if abs(tgt - self._gain) > 1e-4:
            ramp_len = min(n, max(1, self.sample_rate // 40))  # ~25ms anti-click ramp
            ramp = np.linspace(self._gain, tgt, ramp_len, dtype=np.float32)
            if ramp_len < n:
                env = np.concatenate((ramp, np.full(n - ramp_len, tgt, dtype=np.float32)))
            else:
                env = ramp
            shaped *= env[:, np.newaxis]
            self._gain = tgt
        else:
            shaped *= np.float32(tgt)
            self._gain = tgt

        np.clip(shaped, -0.95, 0.95, out=shaped)
        return shaped


class AmbientSoundEngine:
    """Thread-safe local focus audio player powered by numpy + sounddevice."""

    def __init__(self, sample_rate: int = 22050, blocksize: int = 1024,
                 stream_factory=None, dry_run: bool = False):
        self.sample_rate = max(8000, int(sample_rate))
        self.blocksize = max(128, int(blocksize))
        self._stream_factory = stream_factory
        self.dry_run = bool(dry_run)
        self._lock = threading.Lock()
        self._synth = AmbientNoiseSynthesizer(sample_rate=self.sample_rate)
        self._mode = 'off'
        self._last_active_mode = 'brown'
        self._volume = 35
        self._stream = None
        self.last_error = ''

    @property
    def mode(self) -> str:
        with self._lock:
            return self._mode

    @property
    def last_active_mode(self) -> str:
        with self._lock:
            return self._last_active_mode

    @last_active_mode.setter
    def last_active_mode(self, mode: str):
        with self._lock:
            if mode in VALID_AMBIENT_SOUNDS and mode != 'off':
                self._last_active_mode = mode

    @property
    def volume(self) -> int:
        with self._lock:
            return self._volume

    @property
    def is_playing(self) -> bool:
        with self._lock:
            if self._mode == 'off':
                return False
            return True if self.dry_run else (self._stream is not None)

    def _perceptual_gain(self) -> float:
        vol = max(0, min(100, int(self._volume)))
        return ((vol / 100.0) ** 1.4) * 0.42

    def _audio_callback(self, outdata, frames, _time_info, _status):
        with self._lock:
            mode = self._mode
            gain = self._perceptual_gain()
            buf = self._synth.generate(frames, mode, target_gain=gain)
        outdata[:] = buf

    def _close_stream_locked(self):
        stream = self._stream
        self._stream = None
        if stream is not None:
            for fn in ('stop', 'close'):
                method = getattr(stream, fn, None)
                if callable(method):
                    try:
                        method()
                    except Exception:
                        pass

    def _open_stream_locked(self):
        if self.dry_run or self._stream is not None:
            return
        factory = self._stream_factory
        if factory is None:
            import sounddevice as sd

            def factory(**kwargs):
                return sd.OutputStream(**kwargs)

        stream = factory(
            samplerate=self.sample_rate,
            channels=2,
            dtype='float32',
            blocksize=self.blocksize,
            callback=self._audio_callback,
        )
        start_fn = getattr(stream, 'start', None)
        if callable(start_fn):
            start_fn()
        self._stream = stream

    def set_volume(self, percent: int) -> int:
        clamped = max(0, min(100, int(percent)))
        with self._lock:
            self._volume = clamped
        return clamped

    def set_mode(self, mode: str) -> bool:
        kind = str(mode or 'off').strip().lower()
        if kind not in VALID_AMBIENT_SOUNDS:
            kind = 'off'
        with self._lock:
            self.last_error = ''
            if kind == 'off':
                self._mode = 'off'
                self._close_stream_locked()
                self._synth.reset()
                return True
            prev_mode = self._mode
            self._mode = kind
            self._last_active_mode = kind
            if self.dry_run:
                return True
            try:
                self._open_stream_locked()
                return True
            except Exception as exc:
                self.last_error = str(exc) or 'Audio output unavailable'
                self._mode = 'off' if prev_mode == 'off' else prev_mode
                self._close_stream_locked()
                self._synth.reset()
                return False

    def toggle(self) -> str:
        with self._lock:
            target = 'off' if self._mode != 'off' else self._last_active_mode
        self.set_mode(target)
        return self.mode

    def stop(self):
        with self._lock:
            self._mode = 'off'
            self._close_stream_locked()
            self._synth.reset()

    def state(self) -> dict:
        with self._lock:
            playing = False if self._mode == 'off' else (True if self.dry_run else self._stream is not None)
            return {
                'mode': self._mode,
                'playing': playing,
                'volume': self._volume,
                'last_mode': self._last_active_mode,
            }
