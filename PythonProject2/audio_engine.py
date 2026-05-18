import numpy as np
import sounddevice as sd
import soundfile as sf
import queue


class AudioEngine:
    def __init__(self, sample_rate=44100, buffer_size=512):
        self.sample_rate = sample_rate
        self.buffer_size = buffer_size
        self.bpm = 120
        self.playing = True
        self.position = 0
        self.is_recording = False
        self.record_buffer = []
        self.loops = []
        self.samples = {}
        self.synth_samples = {}
        self.mixer_tracks = [{'volume': 0.8, 'muted': False} for _ in range(6)]
        self.effects = {'reverb': 0.0, 'delay': 0.0}
        self.sample_queue = queue.Queue(maxsize=100)
        self.stream = None
        self.delay_buffer = np.zeros(int(sample_rate * 0.5))
        self.delay_pos = 0

        self._init_default_samples()
        self._load_synth_samples()
        self._start_stream()

    def _init_default_samples(self):
        duration = 0.3
        t = np.linspace(0, duration, int(self.sample_rate * duration))

        kick = np.sin(2 * np.pi * 60 * t) * np.exp(-12 * t) * 0.5
        self.samples['kick'] = kick.astype(np.float32)

        noise = np.random.randn(len(t)) * np.exp(-18 * t)
        tone = np.sin(2 * np.pi * 200 * t) * np.exp(-12 * t)
        snare = (noise + tone) * 0.3
        self.samples['snare'] = snare.astype(np.float32)

        hihat = np.random.randn(len(t[:int(self.sample_rate * 0.15)])) * 0.2
        hihat = np.pad(hihat, (0, len(t) - len(hihat)), 'constant')
        self.samples['hihat'] = hihat.astype(np.float32)

        clap = np.zeros(len(t))
        delays = [0, 0.01, 0.015, 0.022]
        for delay in delays:
            delay_samples = int(delay * self.sample_rate)
            if delay_samples < len(t):
                length = len(t) - delay_samples
                noise_clap = np.random.randn(length) * np.exp(-30 * np.linspace(0, duration, length))
                clap[delay_samples:delay_samples + length] += noise_clap * 0.25
        clap = clap / np.max(np.abs(clap)) * 0.7
        self.samples['clap'] = clap.astype(np.float32)

        tom_t = np.linspace(0, 0.4, int(self.sample_rate * 0.4))
        tom = np.sin(2 * np.pi * 120 * tom_t) * np.exp(-12 * tom_t) * 0.6
        self.samples['tom'] = tom.astype(np.float32)

        crash_t = np.linspace(0, 1.0, int(self.sample_rate * 1.0))
        crash_noise = np.random.randn(len(crash_t)) * np.exp(-4 * crash_t) * 0.4
        self.samples['crash'] = crash_noise.astype(np.float32)

    def _load_synth_samples(self):
        synth_map = {
            'C': 261.63, 'D': 293.66, 'E': 329.63,
            'F': 349.23, 'G': 392.00, 'A': 440.00, 'B': 493.88
        }

        duration = 0.8
        t = np.linspace(0, duration, int(self.sample_rate * duration))

        for note, freq in synth_map.items():
            signal = np.sin(2 * np.pi * freq * t)
            attack = int(0.01 * self.sample_rate)
            release = int(0.1 * self.sample_rate)
            envelope = np.ones(len(t))
            envelope[:attack] = np.linspace(0, 1, attack)
            envelope[-release:] = np.linspace(1, 0, release)
            signal = signal * envelope * 0.4
            self.synth_samples[note] = signal.astype(np.float32)

    def load_sample(self, name, filepath):
        try:
            data, sr = sf.read(filepath, dtype='float32')
            if len(data.shape) > 1:
                data = np.mean(data, axis=1)
            if sr != self.sample_rate:
                ratio = self.sample_rate / sr
                indices = np.round(np.arange(0, len(data), ratio)).astype(int)
                indices = indices[indices < len(data)]
                data = data[indices]
            self.samples[name] = data.astype(np.float32)
            return True
        except:
            return False

    def play_synth_note(self, note):
        if note in self.synth_samples:
            try:
                self.sample_queue.put_nowait(self.synth_samples[note])
            except queue.Full:
                pass

    def play_sample(self, name, volume=0.7):
        if name not in self.samples:
            return
        try:
            self.sample_queue.put_nowait((self.samples[name] * volume))
        except queue.Full:
            pass

    def start_recording(self):
        self.is_recording = True
        self.record_buffer = []

    def stop_recording(self):
        self.is_recording = False
        if len(self.record_buffer) > 0:
            loop = np.concatenate(self.record_buffer)
            self.loops.append({
                'data': loop.astype(np.float32),
                'active': True,
                'volume': 0.7,
                'position': 0
            })
            return True
        return False

    def clear_loop(self, index):
        if index < len(self.loops):
            self.loops.pop(index)

    def toggle_loop(self, index):
        if index < len(self.loops):
            self.loops[index]['active'] = not self.loops[index]['active']

    def set_loop_volume(self, index, volume):
        if index < len(self.loops):
            self.loops[index]['volume'] = max(0, min(1, volume))

    def set_track_volume(self, track, volume):
        if track < len(self.mixer_tracks):
            self.mixer_tracks[track]['volume'] = max(0, min(1, volume))

    def set_effect(self, effect, value):
        if effect in self.effects:
            self.effects[effect] = max(0, min(1, value))

    def _apply_reverb(self, signal):
        if self.effects['reverb'] < 0.01:
            return signal
        reverb_len = int(0.05 * self.sample_rate)
        if len(signal) > reverb_len:
            reverb = np.zeros_like(signal)
            reverb[reverb_len:reverb_len + len(signal) - reverb_len] = signal[:-reverb_len] * 0.25
            return signal + reverb * self.effects['reverb']
        return signal

    def _apply_delay(self, signal):
        if self.effects['delay'] < 0.01:
            return signal
        delay_samples = int(0.3 * self.sample_rate)
        delayed = np.zeros_like(signal)
        for i in range(len(signal)):
            delayed[i] = self.delay_buffer[(self.delay_pos - delay_samples) % len(self.delay_buffer)] * self.effects[
                'delay']
            self.delay_buffer[self.delay_pos] = signal[i] + delayed[i] * 0.5
            self.delay_pos = (self.delay_pos + 1) % len(self.delay_buffer)
        return signal + delayed

    def _process_signal(self, signal):
        signal = self._apply_delay(signal)
        signal = self._apply_reverb(signal)
        return signal

    def _audio_callback(self, outdata, frames, time, status):
        if status:
            return

        output = np.zeros((frames, 2), dtype=np.float32)

        samples_to_play = []
        try:
            while not self.sample_queue.empty():
                samples_to_play.append(self.sample_queue.get_nowait())
        except queue.Empty:
            pass

        if samples_to_play:
            combined = np.zeros(frames, dtype=np.float32)
            for sample in samples_to_play:
                sample_len = min(len(sample), frames)
                combined[:sample_len] += sample[:sample_len]
            output[:, 0] = combined
            output[:, 1] = combined

        if self.playing:
            for loop in self.loops:
                if not loop['active']:
                    continue
                loop_data = loop['data']
                loop_len = len(loop_data)
                if loop_len == 0:
                    continue

                pos = loop['position']
                remaining = frames
                read_pos = pos
                written = 0

                while remaining > 0:
                    chunk_size = min(loop_len - read_pos, remaining)
                    output[written:written + chunk_size, 0] += loop_data[read_pos:read_pos + chunk_size] * loop[
                        'volume']
                    output[written:written + chunk_size, 1] += loop_data[read_pos:read_pos + chunk_size] * loop[
                        'volume']
                    remaining -= chunk_size
                    written += chunk_size
                    read_pos = (read_pos + chunk_size) % loop_len

                loop['position'] = (pos + frames) % loop_len

        if self.is_recording:
            self.record_buffer.append(output[:, 0].copy())
            if len(self.record_buffer) > int(8 * self.sample_rate / self.buffer_size):
                self.stop_recording()

        mono = np.mean(output, axis=1)
        mono = self._process_signal(mono)

        max_val = np.max(np.abs(mono))
        if max_val > 0.95:
            mono = mono * 0.9 / max_val

        outdata[:, 0] = mono
        outdata[:, 1] = mono

    def _start_stream(self):
        self.stream = sd.OutputStream(
            samplerate=self.sample_rate,
            channels=2,
            callback=self._audio_callback,
            blocksize=self.buffer_size,
            dtype=np.float32
        )
        self.stream.start()

    def start(self):
        self.playing = True

    def stop(self):
        self.playing = False

    def set_bpm(self, bpm):
        self.bpm = max(60, min(180, bpm))

    def shutdown(self):
        self.playing = False
        if self.stream:
            self.stream.stop()
            self.stream.close()
