"""
Sınav Haftası — Yerel FastAPI Sunucusu (0.0.0.0:8765) & UDP Discovery Beacon (Port 8766)
Tüm Android cihazlar ve Firefox eklentisi ile gerçek zamanlı senkronizasyon köprüsü.
"""
from __future__ import annotations

import ipaddress
import json
import logging
import socket
import threading
import time
from typing import Any

import psutil
import uvicorn
from fastapi import FastAPI, HTTPException, Query, Request
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import FileResponse, HTMLResponse
from pydantic import BaseModel

from camp_engine import CampEngine
from config import (
    API_HOST,
    API_PORT,
    APK_PATH,
    DISCOVERY_MAGIC,
    THEME_COLORS,
    UDP_DISCOVERY_PORT,
)
from system_enforcer import get_local_lan_ips, resolve_localhost_client_exe

logger = logging.getLogger("sinav_haftasi.api")


class ViolationInput(BaseModel):
    source: str = "FIREFOX"
    category: str = "BLACKLIST_URL"
    detail: str
    url: str | None = None


class SubjectInput(BaseModel):
    subject: str


class HeartbeatInput(BaseModel):
    source: str = "firefox"
    incognito_allowed: bool | None = None
    device_model: str | None = None


def create_fastapi_app(engine: CampEngine, api_port: int = API_PORT, udp_port: int = UDP_DISCOVERY_PORT) -> FastAPI:
    app = FastAPI(
        title="Sınav Haftası Odak & Disiplin API",
        version="1.0.0",
        docs_url=None,
        redoc_url=None,
    )

    app.add_middleware(
        CORSMiddleware,
        allow_origins=["*"],
        allow_credentials=False,
        allow_methods=["*"],
        allow_headers=["*"],
    )

    @app.get("/status")
    def get_status(
        request: Request,
        source: str | None = Query(default=None),
        browser: str | None = Query(default=None),
        incognito: bool | None = Query(default=None),
        device_model: str | None = Query(default=None),
    ) -> dict[str, Any]:
        origin = (request.headers.get("origin") or "").lower()
        client_ip = request.client.host if request.client else ""
        client_port = request.client.port if request.client else 0

        is_ext = (
            source in ("extension", "firefox")
            or origin.startswith("moz-extension://")
            or origin.startswith("chrome-extension://")
        )
        if is_ext:
            detected_exe = resolve_localhost_client_exe(client_port, api_port)
            engine.record_extension_heartbeat(
                browser_slug=browser or ("firefox" if origin.startswith("moz-extension://") else "chrome"),
                browser_exe=detected_exe,
                incognito_allowed=incognito,
            )
        elif source == "android" or request.headers.get("x-device-source") == "android":
            engine.record_phone_heartbeat(
                client_ip=client_ip,
                device_model=device_model or "Android Telefon",
            )

        return engine.get_status_payload()

    @app.post("/firefox/heartbeat")
    @app.post("/extension/heartbeat")
    def post_extension_heartbeat(request: Request, payload: HeartbeatInput) -> dict[str, Any]:
        client_port = request.client.port if request.client else 0
        detected_exe = resolve_localhost_client_exe(client_port, api_port)
        engine.record_extension_heartbeat(
            browser_slug=payload.source,
            browser_exe=detected_exe,
            incognito_allowed=payload.incognito_allowed,
        )
        return {"ok": True, "mode": engine.mode}

    @app.post("/android/pair")
    def post_android_pair(request: Request, payload: HeartbeatInput) -> dict[str, Any]:
        client_ip = request.client.host if request.client else ""
        engine.record_phone_heartbeat(
            client_ip=client_ip,
            device_model=payload.device_model or "Android Telefon",
        )
        return {
            "ok": True,
            "paired_pc_ips": get_local_lan_ips(),
            "api_port": api_port,
            "status": engine.get_status_payload(),
        }

    @app.post("/violation")
    def post_violation(payload: ViolationInput) -> dict[str, Any]:
        detail_msg = payload.detail
        if payload.url and payload.url not in detail_msg:
            detail_msg = f"{detail_msg} ({payload.url})"
        vid = engine.db.log_violation(
            source=payload.source.upper(),
            category=payload.category.upper(),
            detail=detail_msg,
            camp_date=engine.active_camp_date,
            block_index=engine.active_block_index,
        )
        engine.audio.play_warning_beep()
        return {"ok": True, "violation_id": vid}

    @app.post("/subject")
    def update_subject(payload: SubjectInput) -> dict[str, Any]:
        chosen = engine.select_subject(payload.subject)
        return {"ok": True, "selected_subject": chosen}

    @app.get("/download/apk")
    @app.get("/apk")
    def download_apk():
        if not APK_PATH.exists():
            raise HTTPException(
                status_code=404,
                detail="SinavHaftasi-Universal.apk bulunamadı.",
            )
        return FileResponse(
            path=str(APK_PATH),
            media_type="application/vnd.android.package-archive",
            filename="SinavHaftasi-Universal.apk",
        )

    @app.get("/pair", response_class=HTMLResponse)
    def mobile_pair_page(request: Request) -> str:
        ips = get_local_lan_ips()
        host_header = request.headers.get("host") or f"{ips[0]}:{api_port}"
        pc_ip = host_header.split(":")[0]
        c = THEME_COLORS
        camp_title = engine.profile.camp_name
        apk_ready = APK_PATH.exists()
        apk_btn = (
            '<a class="btn emerald" href="/download/apk">1. Android APK İndir (Tüm Cihazlarla Uyumlu)</a>'
            if apk_ready
            else '<div class="note">APK dosyası derlendiğinde buradan tek tıkla indirilebilir.</div>'
        )
        return f"""<!DOCTYPE html>
<html lang="tr">
<head>
<meta charset="UTF-8">
<meta name="viewport" content="width=device-width, initial-scale=1.0">
<title>{camp_title} — Android Kurulum & Eşleşme</title>
<style>
  body {{ margin: 0; padding: 24px; background: {c['bg_main']}; color: {c['text_primary']}; font-family: system-ui, -apple-system, sans-serif; }}
  .card {{ max-width: 460px; margin: 20px auto; background: {c['bg_card']}; border: 1px solid {c['border']}; border-radius: 14px; padding: 24px; }}
  h1 {{ font-size: 20px; margin: 0 0 8px 0; }}
  p {{ color: {c['text_secondary']}; font-size: 14px; line-height: 1.5; }}
  .ip-box {{ background: #0D0E11; border: 1px solid {c['border']}; border-radius: 8px; padding: 12px; font-family: monospace; font-size: 16px; text-align: center; margin: 14px 0; color: {c['emerald']}; }}
  .btn {{ display: block; text-decoration: none; text-align: center; padding: 14px 16px; border-radius: 10px; font-weight: 700; margin-top: 12px; font-size: 15px; }}
  .emerald {{ background: {c['emerald']}; color: #FFFFFF; }}
  .dark {{ background: #20242E; color: {c['text_primary']}; border: 1px solid {c['border']}; }}
  .note {{ color: {c['amber']}; font-size: 13px; margin-top: 10px; }}
</style>
</head>
<body>
  <div class="card">
    <h1>{camp_title}</h1>
    <p>Evrensel Android Telefon Kilidi & Otomatik Ağ Eşleşmesi (Samsung, Xiaomi, Pixel, Oppo, Vivo, Huawei...)</p>
    <div class="ip-box">PC Yerel IP: {pc_ip}:{api_port}</div>
    {apk_btn}
    <a class="btn dark" href="sinavhaftasi://pair?ip={pc_ip}&port={api_port}">2. Kurulu Uygulamayı Otomatik Eşleştir</a>
    <p style="margin-top:16px;font-size:12px;">
      Not: APK açıldığında UDP Port {udp_port} üzerinden bilgisayarınızı IP değişse bile otomatik bulur.
    </p>
  </div>
</body>
</html>"""

    return app


def _get_subnet_broadcast_addresses() -> list[str]:
    targets = {"255.255.255.255"}
    try:
        for _, snics in psutil.net_if_addrs().items():
            for snic in snics:
                if snic.family == socket.AF_INET and snic.address and snic.netmask:
                    addr = snic.address
                    if addr.startswith("127.") or addr.startswith("169.254."):
                        continue
                    try:
                        net = ipaddress.IPv4Network(f"{addr}/{snic.netmask}", strict=False)
                        targets.add(str(net.broadcast_address))
                    except Exception:
                        pass
    except Exception:
        pass
    return list(targets)


class LocalNetworkServices:
    def __init__(
        self,
        engine: CampEngine,
        api_port: int = API_PORT,
        udp_port: int = UDP_DISCOVERY_PORT,
    ) -> None:
        self.engine = engine
        self.api_port = api_port
        self.udp_port = udp_port
        self.app = create_fastapi_app(engine, api_port=api_port, udp_port=udp_port)
        self._running = False
        self._uvicorn_server: uvicorn.Server | None = None
        self._api_thread: threading.Thread | None = None
        self._udp_beacon_thread: threading.Thread | None = None
        self._udp_responder_thread: threading.Thread | None = None

    def start(self) -> None:
        if self._running:
            return
        self._running = True

        cfg = uvicorn.Config(
            app=self.app,
            host=API_HOST,
            port=self.api_port,
            log_level="warning",
            access_log=False,
            log_config=None,
        )
        self._uvicorn_server = uvicorn.Server(cfg)
        self._api_thread = threading.Thread(
            target=self._run_uvicorn, name="FastAPIServerThread", daemon=True
        )
        self._api_thread.start()

        self._udp_beacon_thread = threading.Thread(
            target=self._udp_broadcast_loop, name="UDPBeaconBroadcast", daemon=True
        )
        self._udp_beacon_thread.start()

        self._udp_responder_thread = threading.Thread(
            target=self._udp_responder_loop, name="UDPBeaconResponder", daemon=True
        )
        self._udp_responder_thread.start()

    def stop(self) -> None:
        self._running = False
        if self._uvicorn_server is not None:
            self._uvicorn_server.should_exit = True

    def _run_uvicorn(self) -> None:
        try:
            if self._uvicorn_server is not None:
                self._uvicorn_server.run()
        except Exception as exc:
            logger.error("FastAPI sunucu hatası: %s", exc)

    def _build_beacon_bytes(self) -> bytes:
        payload = {
            "magic": DISCOVERY_MAGIC,
            "api_port": self.api_port,
            "ips": get_local_lan_ips(),
            "camp_name": self.engine.profile.camp_name,
            "mode": "FREE" if self.engine.safe_exit_releasing else self.engine.mode,
            "safe_exit_released": self.engine.safe_exit_releasing,
            "alarm_active": False if self.engine.safe_exit_releasing else self.engine.alarm_active,
            "selected_subject": self.engine.db.get_selected_subject(),
            "block_end_epoch_ms": 0 if self.engine.safe_exit_releasing else self.engine.block_end_epoch_ms,
            "camp_end_epoch_ms": int(self.engine.profile.camp_end_dt.timestamp() * 1000),
        }
        return json.dumps(payload, ensure_ascii=False).encode("utf-8")

    def _udp_broadcast_loop(self) -> None:
        sock = socket.socket(socket.AF_INET, socket.SOCK_DGRAM, socket.IPPROTO_UDP)
        sock.setsockopt(socket.SOL_SOCKET, socket.SO_BROADCAST, 1)
        try:
            while self._running:
                data = self._build_beacon_bytes()
                for bcast in _get_subnet_broadcast_addresses():
                    try:
                        sock.sendto(data, (bcast, self.udp_port))
                    except Exception:
                        pass
                time.sleep(0.35 if self.engine.safe_exit_releasing else 2.5)
        finally:
            sock.close()

    def _udp_responder_loop(self) -> None:
        sock = socket.socket(socket.AF_INET, socket.SOCK_DGRAM, socket.IPPROTO_UDP)
        sock.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
        try:
            sock.bind(("0.0.0.0", self.udp_port))
            sock.settimeout(1.5)
            while self._running:
                try:
                    msg, addr = sock.recvfrom(1024)
                except socket.timeout:
                    continue
                except OSError:
                    break
                text = msg.decode("utf-8", errors="ignore").strip()
                if "SINAV_HAFTASI_DISCOVER" in text:
                    self.engine.record_phone_heartbeat(client_ip=addr[0])
                    try:
                        sock.sendto(self._build_beacon_bytes(), addr)
                    except Exception:
                        pass
        except Exception as exc:
            logger.warning("UDP responder bağlama uyarısı: %s", exc)
        finally:
            sock.close()
