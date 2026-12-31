"""
Sınav Haftası — Ses ve Alarm Kontrolcüsü
- Dahili WAV ses üretimi (harici ses dosyası bağımlılığı yok)
- Bluetooth/kulaklık tuzağına karşı Windows COM IPolicyConfig ile çıkış cihazını dahili hoparlöre zorlama
- pycaw ile sistem sesini %100'e çekme ve susturmayı (mute) kaldırma döngüsü
- 90 saniyelik geçici sessize alma (erteleme değil) desteği
"""
from __future__ import annotations

import ctypes
import logging
import math
import struct
import threading
import time
import wave
import winsound
from pathlib import Path
from typing import Any

from config import ALARM_MUTE_DURATION_SEC, ASSETS_DIR

logger = logging.getLogger("sinav_haftasi.audio")


def _ensure_wav_files() -> dict[str, Path]:
    ASSETS_DIR.mkdir(parents=True, exist_ok=True)
    paths = {
        "alarm": ASSETS_DIR / "alarm_siren.wav",
        "checkin": ASSETS_DIR / "checkin_chime.wav",
        "camp_start": ASSETS_DIR / "camp_started.wav",
        "warning": ASSETS_DIR / "warning_beep.wav",
    }

    if not paths["alarm"].exists():
        _generate_alarm_wav(paths["alarm"])
    if not paths["checkin"].exists():
        _generate_tone_sequence(
            paths["checkin"],
            [(587.33, 0.14, 0.45), (0.0, 0.05, 0.0), (880.0, 0.22, 0.45)],
        )
    if not paths["camp_start"].exists():
        _generate_tone_sequence(
            paths["camp_start"],
            [
                (523.25, 0.16, 0.65),
                (659.25, 0.16, 0.65),
                (783.99, 0.18, 0.70),
                (1046.50, 0.42, 0.80),
            ],
        )
    if not paths["warning"].exists():
        _generate_tone_sequence(
            paths["warning"],
            [(440.0, 0.18, 0.70), (0.0, 0.08, 0.0), (440.0, 0.18, 0.70)],
        )
    return paths


def _generate_alarm_wav(target: Path, sample_rate: int = 44100) -> None:
    duration = 2.4
    total_samples = int(sample_rate * duration)
    frames = bytearray()

    for i in range(total_samples):
        t = i / sample_rate
        cycle_pos = t % 0.6
        if cycle_pos < 0.26:
            freq, amp = 920.0, 0.92
        elif cycle_pos < 0.30:
            freq, amp = 0.0, 0.0
        elif cycle_pos < 0.56:
            freq, amp = 1380.0, 0.95
        else:
            freq, amp = 0.0, 0.0

        if amp > 0.0:
            val = (
                0.65 * math.sin(2.0 * math.pi * freq * t)
                + 0.25 * math.sin(2.0 * math.pi * (freq * 2.0) * t)
                + 0.10 * math.sin(2.0 * math.pi * (freq * 1.5) * t)
            ) * amp
        else:
            val = 0.0

        sample_int = max(-32767, min(32767, int(val * 32767)))
        frames.extend(struct.pack("<h", sample_int))

    with wave.open(str(target), "wb") as wf:
        wf.setnchannels(1)
        wf.setsampwidth(2)
        wf.setframerate(sample_rate)
        wf.writeframes(bytes(frames))


def _generate_tone_sequence(
    target: Path, notes: list[tuple[float, float, float]], sample_rate: int = 44100
) -> None:
    frames = bytearray()
    for freq, dur, amp in notes:
        n_samples = int(sample_rate * dur)
        for i in range(n_samples):
            t = i / sample_rate
            env = 1.0
            fade = min(int(0.015 * sample_rate), max(1, n_samples // 4))
            if i < fade:
                env = i / fade
            elif i > n_samples - fade:
                env = (n_samples - i) / fade

            val = math.sin(2.0 * math.pi * freq * t) * amp * env if (freq > 0.0 and amp > 0.0) else 0.0
            sample_int = max(-32767, min(32767, int(val * 32767)))
            frames.extend(struct.pack("<h", sample_int))

    with wave.open(str(target), "wb") as wf:
        wf.setnchannels(1)
        wf.setsampwidth(2)
        wf.setframerate(sample_rate)
        wf.writeframes(bytes(frames))


def _switch_default_endpoint_windows(device_id: str) -> bool:
    try:
        import comtypes
        from comtypes import COMMETHOD, GUID, HRESULT, IUnknown
        from ctypes import wintypes

        class IPolicyConfig(IUnknown):
            _iid_ = GUID("{f8679f50-850a-41cf-9c72-430f290290c8}")
            _methods_ = [
                COMMETHOD([], HRESULT, "GetMixFormat", (["in"], wintypes.LPCWSTR, "pwstrDeviceId"), (["out"], ctypes.POINTER(ctypes.c_void_p), "ppFormat")),
                COMMETHOD([], HRESULT, "GetDeviceFormat", (["in"], wintypes.LPCWSTR, "pwstrDeviceId"), (["in"], wintypes.INT, "bDefault"), (["out"], ctypes.POINTER(ctypes.c_void_p), "ppFormat")),
                COMMETHOD([], HRESULT, "ResetDeviceFormat", (["in"], wintypes.LPCWSTR, "pwstrDeviceId")),
                COMMETHOD([], HRESULT, "SetDeviceFormat", (["in"], wintypes.LPCWSTR, "pwstrDeviceId"), (["in"], ctypes.c_void_p, "pEndpointFormat"), (["in"], ctypes.c_void_p, "MixFormat")),
                COMMETHOD([], HRESULT, "GetProcessingPeriod", (["in"], wintypes.LPCWSTR, "pwstrDeviceId"), (["in"], wintypes.INT, "bDefault"), (["out"], ctypes.POINTER(ctypes.c_longlong), "pmftDefaultPeriod"), (["out"], ctypes.POINTER(ctypes.c_longlong), "pmftMinimumPeriod")),
                COMMETHOD([], HRESULT, "SetProcessingPeriod", (["in"], wintypes.LPCWSTR, "pwstrDeviceId"), (["in"], ctypes.POINTER(ctypes.c_longlong), "pmftPeriod")),
                COMMETHOD([], HRESULT, "GetShareMode", (["in"], wintypes.LPCWSTR, "pwstrDeviceId"), (["out"], ctypes.POINTER(ctypes.c_void_p), "pMode")),
                COMMETHOD([], HRESULT, "SetShareMode", (["in"], wintypes.LPCWSTR, "pwstrDeviceId"), (["in"], ctypes.c_void_p, "mode")),
                COMMETHOD([], HRESULT, "GetPropertyValue", (["in"], wintypes.LPCWSTR, "pwstrDeviceId"), (["in"], wintypes.BOOL, "bFxStore"), (["in"], ctypes.c_void_p, "key"), (["out"], ctypes.POINTER(ctypes.c_void_p), "pv")),
                COMMETHOD([], HRESULT, "SetPropertyValue", (["in"], wintypes.LPCWSTR, "pwstrDeviceId"), (["in"], wintypes.BOOL, "bFxStore"), (["in"], ctypes.c_void_p, "key"), (["in"], ctypes.c_void_p, "pv")),
                COMMETHOD([], HRESULT, "SetDefaultEndpoint", (["in"], wintypes.LPCWSTR, "wszDeviceId"), (["in"], wintypes.UINT, "role")),
                COMMETHOD([], HRESULT, "SetEndpointVisibility", (["in"], wintypes.LPCWSTR, "wszDeviceId"), (["in"], wintypes.INT, "bVisible")),
            ]

        clsid_policy_config = GUID("{870af99c-171d-4f9e-af0d-e63df40c2bc9}")
        policy_config = comtypes.CoCreateInstance(
            clsid_policy_config, interface=IPolicyConfig, clsctx=comtypes.CLSCTX_ALL
        )
        for role in (0, 1, 2):
            policy_config.SetDefaultEndpoint(device_id, role)
        return True
    except Exception as exc:
        logger.debug("IPolicyConfig cihaz geçişi hatası: %s", exc)
        return False


def _score_speaker_device(friendly_name: str) -> int:
    name = (friendly_name or "").lower()
    score = 50
    headset_keywords = (
        "bluetooth", "kulaklık", "headphone", "headset", "earphone",
        "airpods", "buds", "hands-free", "handsfree", "bth", "wireless",
    )
    if any(k in name for k in headset_keywords):
        score -= 100
    if "usb" in name:
        score -= 25
    if "hoparlör" in name or "speaker" in name:
        score += 40
    if "realtek" in name:
        score += 35
    if "dahili" in name or "internal" in name:
        score += 30
    if "high definition audio" in name:
        score += 15
    return score


class AudioAlarmController:
    def __init__(self) -> None:
        self._wavs = _ensure_wav_files()
        self._lock = threading.RLock()
        self._alarm_active = False
        self._muted_until_epoch: float = 0.0
        self._sound_playing = False
        self._enforcer_thread: threading.Thread | None = None
        self._last_forced_speaker: str = ""

    @property
    def is_alarm_active(self) -> bool:
        return self._alarm_active

    def get_mute_remaining_seconds(self) -> int:
        if not self._alarm_active:
            return 0
        return max(0, int(round(self._muted_until_epoch - time.time())))

    def force_internal_speaker_and_max_volume(self, set_max_volume: bool = True) -> dict[str, Any]:
        result: dict[str, Any] = {"switched_to": "", "volume_forced": False}
        try:
            import comtypes
            from ctypes import POINTER, cast
            from comtypes import CLSCTX_ALL
            from pycaw.pycaw import AudioUtilities, IAudioEndpointVolume

            comtypes.CoInitialize()
            try:
                all_devices = AudioUtilities.GetAllDevices()
                active_render = []
                for dev in all_devices:
                    dev_id = getattr(dev, "id", "") or ""
                    dev_state = getattr(dev, "state", None)
                    state_str = str(dev_state).lower() if dev_state is not None else ""
                    if dev_id.startswith("{0.0.0.00000000}.") and ("active" in state_str or dev_state == 1):
                        fname = getattr(dev, "FriendlyName", "") or "Speaker"
                        active_render.append((dev_id, fname, _score_speaker_device(fname)))

                if active_render:
                    active_render.sort(key=lambda x: x[2], reverse=True)
                    best_id, best_name, _ = active_render[0]
                    if _switch_default_endpoint_windows(best_id):
                        self._last_forced_speaker = best_name
                        result["switched_to"] = best_name

                if set_max_volume:
                    speakers = AudioUtilities.GetSpeakers()
                    if hasattr(speakers, "EndpointVolume"):
                        volume = speakers.EndpointVolume
                    else:
                        interface = speakers.Activate(IAudioEndpointVolume._iid_, CLSCTX_ALL, None)
                        volume = cast(interface, POINTER(IAudioEndpointVolume))
                    volume.SetMute(0, None)
                    volume.SetMasterVolumeLevelScalar(1.0, None)
                    result["volume_forced"] = True
            finally:
                comtypes.CoUninitialize()
        except Exception as exc:
            logger.warning("Ses zorlama hatası: %s", exc)
        return result

    def start_alarm(self) -> None:
        with self._lock:
            if self._alarm_active:
                return
            self._alarm_active = True
            self._muted_until_epoch = 0.0

        self.force_internal_speaker_and_max_volume(set_max_volume=True)
        self._start_loop_playback()

        self._enforcer_thread = threading.Thread(
            target=self._volume_enforcement_loop, name="AlarmAudioEnforcer", daemon=True
        )
        self._enforcer_thread.start()

    def mute_temporarily_90s(self) -> int:
        with self._lock:
            if not self._alarm_active:
                return 0
            self._muted_until_epoch = time.time() + ALARM_MUTE_DURATION_SEC
            self._stop_playback()
            return ALARM_MUTE_DURATION_SEC

    def stop_alarm(self) -> None:
        with self._lock:
            self._alarm_active = False
            self._muted_until_epoch = 0.0
            self._stop_playback()

    def _start_loop_playback(self) -> None:
        with self._lock:
            if not self._alarm_active:
                return
            try:
                winsound.PlaySound(
                    str(self._wavs["alarm"]),
                    winsound.SND_FILENAME | winsound.SND_ASYNC | winsound.SND_LOOP,
                )
                self._sound_playing = True
            except Exception as exc:
                logger.error("Alarm WAV çalma hatası: %s", exc)

    def _stop_playback(self) -> None:
        try:
            winsound.PlaySound(None, winsound.SND_PURGE)
        except Exception:
            pass
        self._sound_playing = False

    def _volume_enforcement_loop(self) -> None:
        tick = 0
        while True:
            with self._lock:
                if not self._alarm_active:
                    self._stop_playback()
                    break
                in_mute_window = time.time() < self._muted_until_epoch
                currently_playing = self._sound_playing

            if in_mute_window:
                if currently_playing:
                    self._stop_playback()
            else:
                if tick % 5 == 0:
                    self.force_internal_speaker_and_max_volume(set_max_volume=True)
                else:
                    self._quick_max_volume()
                if not currently_playing:
                    self._start_loop_playback()

            tick += 1
            time.sleep(0.7)

    def _quick_max_volume(self) -> None:
        try:
            import comtypes
            from ctypes import POINTER, cast
            from comtypes import CLSCTX_ALL
            from pycaw.pycaw import AudioUtilities, IAudioEndpointVolume

            comtypes.CoInitialize()
            try:
                speakers = AudioUtilities.GetSpeakers()
                if hasattr(speakers, "EndpointVolume"):
                    volume = speakers.EndpointVolume
                else:
                    interface = speakers.Activate(IAudioEndpointVolume._iid_, CLSCTX_ALL, None)
                    volume = cast(interface, POINTER(IAudioEndpointVolume))
                if volume.GetMute():
                    volume.SetMute(0, None)
                if volume.GetMasterVolumeLevelScalar() < 0.99:
                    volume.SetMasterVolumeLevelScalar(1.0, None)
            finally:
                comtypes.CoUninitialize()
        except Exception:
            pass

    def play_checkin_chime(self) -> None:
        if self._alarm_active:
            return
        try:
            winsound.PlaySound(str(self._wavs["checkin"]), winsound.SND_FILENAME | winsound.SND_ASYNC)
        except Exception:
            pass

    def play_camp_started_sound(self) -> None:
        if self._alarm_active:
            return
        try:
            winsound.PlaySound(str(self._wavs["camp_start"]), winsound.SND_FILENAME | winsound.SND_ASYNC)
        except Exception:
            pass

    def play_warning_beep(self) -> None:
        if self._alarm_active:
            return
        try:
            winsound.PlaySound(str(self._wavs["warning"]), winsound.SND_FILENAME | winsound.SND_ASYNC)
        except Exception:
            pass
