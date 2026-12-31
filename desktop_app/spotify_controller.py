"""
Sınav Haftası — Spotify Odak Müziği Kontrolcüsü
"""
from __future__ import annotations

import ctypes
import logging
import os
import time
from typing import Any

import psutil

from config import SPOTIFY_FOCUS_PRESETS
from database import CampDatabase

logger = logging.getLogger("sinav_haftasi.spotify")

VK_MEDIA_NEXT_TRACK = 0xB0
VK_MEDIA_PLAY_PAUSE = 0xB3
KEYEVENTF_KEYUP = 0x0002


def _send_media_key(vk_code: int) -> None:
    try:
        ctypes.windll.user32.keybd_event(vk_code, 0, 0, 0)
        time.sleep(0.03)
        ctypes.windll.user32.keybd_event(vk_code, 0, KEYEVENTF_KEYUP, 0)
    except Exception as exc:
        logger.debug("Medya tuşu gönderilemedi: %s", exc)


class SpotifyController:
    def __init__(self, db: CampDatabase) -> None:
        self.db = db
        self._last_state_playing = False

    def get_spotify_window_track(self) -> str:
        try:
            user32 = ctypes.windll.user32
            titles: list[str] = []
            spotify_pids = {
                p.info["pid"]
                for p in psutil.process_iter(["pid", "name"])
                if (p.info.get("name") or "").lower() == "spotify.exe"
            }
            if not spotify_pids:
                return "Spotify kapalı"

            WNDENUMPROC = ctypes.WINFUNCTYPE(ctypes.c_bool, ctypes.c_void_p, ctypes.c_void_p)

            def enum_cb(hwnd: int, _lparam: int) -> bool:
                if user32.IsWindowVisible(hwnd):
                    pid = ctypes.c_ulong()
                    user32.GetWindowThreadProcessId(hwnd, ctypes.byref(pid))
                    if pid.value in spotify_pids:
                        length = user32.GetWindowTextLengthW(hwnd)
                        if length > 0:
                            buf = ctypes.create_unicode_buffer(length + 1)
                            user32.GetWindowTextW(hwnd, buf, length + 1)
                            val = buf.value.strip()
                            if val and val not in ("GDI+ Window (Spotify.exe)", "Default IME", "MSCTFIME UI"):
                                titles.append(val)
                return True

            user32.EnumWindows(WNDENUMPROC(enum_cb), 0)
            for t in titles:
                if " - " in t:
                    self._last_state_playing = True
                    return t
            if titles:
                self._last_state_playing = False
                return "Spotify Hazır (Duraklatıldı)"
        except Exception:
            pass
        return "Spotify Hazır"

    def _get_spotipy_client(self) -> Any | None:
        client_id = self.db.get_setting("spotify_client_id", "").strip()
        client_secret = self.db.get_setting("spotify_client_secret", "").strip()
        if not client_id or not client_secret:
            return None
        try:
            import spotipy
            from spotipy.oauth2 import SpotifyOAuth

            cache_path = str(self.db.db_path.parent / ".spotify_token_cache")
            auth_manager = SpotifyOAuth(
                client_id=client_id,
                client_secret=client_secret,
                redirect_uri="http://127.0.0.1:8765/spotify/callback",
                scope="user-modify-playback-state user-read-playback-state",
                cache_path=cache_path,
                open_browser=True,
            )
            return spotipy.Spotify(auth_manager=auth_manager)
        except Exception as exc:
            logger.warning("Spotipy istemci hatası: %s", exc)
            return None

    def start_focus_playlist(self, uri: str | None = None) -> tuple[bool, str]:
        target_uri = (uri or self.db.get_setting("spotify_uri", SPOTIFY_FOCUS_PRESETS[0][1])).strip()
        if uri:
            self.db.set_setting("spotify_uri", target_uri)

        sp = self._get_spotipy_client()
        if sp is not None:
            try:
                sp.start_playback(context_uri=target_uri)
                self._last_state_playing = True
                return True, "Spotify Web API ile odak listesi başlatıldı."
            except Exception:
                pass

        try:
            os.startfile(target_uri)
            self._last_state_playing = True
            return True, f"Odak listesi açıldı: {target_uri}"
        except Exception:
            _send_media_key(VK_MEDIA_PLAY_PAUSE)
            return False, "Spotify bulunamadı; sistem medya tuşu tetiklendi."

    def toggle_play_pause(self) -> str:
        sp = self._get_spotipy_client()
        if sp is not None:
            try:
                playback = sp.current_playback()
                if playback and playback.get("is_playing"):
                    sp.pause_playback()
                    self._last_state_playing = False
                    return "Duraklatıldı"
                sp.start_playback()
                self._last_state_playing = True
                return "Çalıyor"
            except Exception:
                pass

        _send_media_key(VK_MEDIA_PLAY_PAUSE)
        self._last_state_playing = not self._last_state_playing
        return "Çal / Duraklat gönderildi"

    def pause_if_playing(self) -> None:
        sp = self._get_spotipy_client()
        if sp is not None:
            try:
                playback = sp.current_playback()
                if playback and playback.get("is_playing"):
                    sp.pause_playback()
                    self._last_state_playing = False
                return
            except Exception:
                pass

        if " - " in self.get_spotify_window_track():
            _send_media_key(VK_MEDIA_PLAY_PAUSE)
            self._last_state_playing = False

    def on_study_block_started(self) -> None:
        if self.db.get_setting("spotify_auto_play", "0") == "1":
            self.start_focus_playlist()

    def on_break_started(self) -> None:
        if self.db.get_setting("spotify_pause_on_break", "1") == "1":
            self.pause_if_playing()
