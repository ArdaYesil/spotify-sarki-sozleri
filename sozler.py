# -*- coding: utf-8 -*-
"""
Spotify Şarkı Sözleri
Spotify'da çalan şarkının sözlerini ekranın istediğin yerinde, Spotify'ın
"Sözler" bölümündeki gibi hareketli ve senkron gösterir. Tam ekranda da üstte kalır.

Kullanım:
  - Sol tıkla sürükle      : pencereyi taşı
  - Sağ alt köşeden sürükle: boyutlandır
  - Ctrl + tekerlek        : yazı boyutu
  - Shift + tekerlek       : arka plan saydamlığı
  - Sağ tık / tepsi simgesi: tüm ayarlar
"""
import sys
import os
import re
import json
import time
import math
import bisect
import asyncio
import hashlib
import datetime
import threading
import ctypes

import requests
from PySide6.QtCore import Qt, QTimer, QThread, Signal, QObject, QRectF, QSettings, QPoint, QLockFile, QDir
from PySide6.QtGui import (QPainter, QColor, QFont, QFontMetricsF, QPainterPath, QIcon, QPixmap,
                           QAction, QActionGroup, QGuiApplication, QLinearGradient)
from PySide6.QtWidgets import QApplication, QWidget, QMenu, QSystemTrayIcon, QColorDialog

APP_NAME = "SpotifySozler"
UA = {"User-Agent": "SpotifySozlerOverlay/1.0"}
CACHE_DIR = os.path.join(os.environ.get("LOCALAPPDATA", os.path.expanduser("~")), APP_NAME, "cache")
os.makedirs(CACHE_DIR, exist_ok=True)

THEMES = {
    "Koyu":          {"bg": "#121212", "active": (255, 255, 255, 1.0), "past": (255, 255, 255, .55), "future": (255, 255, 255, .30)},
    "Spotify Yeşili": {"bg": "#0e7a3c", "active": (255, 255, 255, 1.0), "past": (255, 255, 255, .70), "future": (0, 0, 0, .70)},
    "Gece Mavisi":   {"bg": "#1a2a4d", "active": (255, 255, 255, 1.0), "past": (200, 215, 255, .60), "future": (120, 150, 215, .55)},
    "Mor":           {"bg": "#4b1f6e", "active": (255, 255, 255, 1.0), "past": (255, 255, 255, .65), "future": (0, 0, 0, .65)},
    "Kırmızı":       {"bg": "#8c1d2c", "active": (255, 255, 255, 1.0), "past": (255, 255, 255, .65), "future": (0, 0, 0, .65)},
    "Şeffaf":        {"bg": None,      "active": (255, 255, 255, 1.0), "past": (255, 255, 255, .70), "future": (255, 255, 255, .45)},
}
# Yazı rengi seçenekleri: "smart" arka plana göre kendiliğinden, "theme" temanın kendi renkleri, diğerleri sabit
TEXT_COLORS = {
    "Beyaz": "#ffffff", "Siyah": "#000000", "Sarı": "#ffe14d", "Turuncu": "#ff9f43", "Kırmızı": "#ff5c5c",
    "Pembe": "#ff7ac6", "Mor": "#b98cff", "Mavi": "#5cb3ff", "Turkuaz": "#4de8e0", "Yeşil": "#4be07b",
}
NO_LYRICS_MODES = {"compact": "İnce satıra küçül", "hide": "Tamamen gizlen", "box": "Büyük kutu kalsın"}
GAP = "\u0000gap"  # müzik arası (♪) satırı


# --------------------------------------------------------------------------- Spotify durumu
class MediaWatcher(QThread):
    """Windows medya denetimlerinden (SMTC) Spotify'ın çalan parçasını ve konumunu okur."""
    state = Signal(dict)

    def run(self):
        asyncio.run(self._main())

    async def _main(self):
        from winrt.windows.media.control import GlobalSystemMediaTransportControlsSessionManager as M
        mgr = None
        while not self.isInterruptionRequested():
            try:
                if mgr is None:
                    mgr = await M.request_async()
                st = await self._read(mgr)
            except Exception:
                mgr, st = None, {"ok": False}
            self.state.emit(st)
            await asyncio.sleep(0.25)

    async def _read(self, mgr):
        sess = None
        for s in mgr.get_sessions():
            if "spotify" in (s.source_app_user_model_id or "").lower():
                sess = s
                break
        if sess is None:
            # Spotify medya oturumu yok. Spotify yine de çalıyorsa (pencere başlığı "Sanatçı - Şarkı" olur)
            # Spotify'ın Windows'la bilgi paylaşma ayarı kapalıdır. Bunu 3 sn'de bir kontrol et.
            now = time.monotonic()
            if now - getattr(self, "_hidden_checked", 0) > 3:
                self._hidden_checked = now
                self._hidden = spotify_playing_without_session()
            return {"ok": False, "hidden": getattr(self, "_hidden", False)}
        props = await sess.try_get_media_properties_async()
        tl = sess.get_timeline_properties()
        info = sess.get_playback_info()
        playing = int(info.playback_status) == 4
        pos = tl.position.total_seconds()
        end = tl.end_time.total_seconds()
        try:
            age = (datetime.datetime.now(datetime.timezone.utc) - tl.last_updated_time).total_seconds()
        except Exception:
            age = -1
        valid = 0 <= age < 6 * 3600
        est = pos + age if (playing and valid) else pos
        return {"ok": True, "title": props.title or "", "artist": props.artist or "",
                "album": props.album_title or "", "playing": playing, "pos": pos,
                "est": est, "valid": valid, "end": end,
                "upd": str(tl.last_updated_time), "mono": time.monotonic()}


# --------------------------------------------------------------------------- Söz bulma
def parse_lrc(text):
    ts = re.compile(r"\[(\d+):(\d+(?:\.\d+)?)\]")
    out = []
    for raw in text.splitlines():
        stamps = ts.findall(raw)
        txt = ts.sub("", raw).strip()
        for m, s in stamps:
            out.append((int(m) * 60 + float(s), txt))
    out.sort(key=lambda x: x[0])
    return out


def clean_title(t):
    t = re.sub(r"\s*[\(\[][^\)\]]*(remaster|feat|ft\.|live|version|edit|mix|from)[^\)\]]*[\)\]]", "", t, flags=re.I)
    t = re.split(r"\s+-\s+", t)[0]
    return t.strip()


def first_artist(a):
    return re.split(r",|&| feat\.? | ft\.? | x ", a, flags=re.I)[0].strip()


MATCH_TOL = 2.0   # sn: söz kaydının süresi Spotify'dakinden bundan fazla farklıysa "farklı sürüm"
WRONG_SONG = 20.0  # sn: bundan fazla fark varsa büyük ihtimalle başka şarkı, aday olarak alınmaz


def _candidate(d):
    """LRCLIB kaydını aday sözlere çevirir."""
    c = {"id": d.get("id"), "dur": d.get("duration"), "name": d.get("trackName") or "",
         "album": d.get("albumName") or ""}
    if d.get("syncedLyrics"):
        c["synced"] = parse_lrc(d["syncedLyrics"])
    elif d.get("plainLyrics"):
        c["plain"] = [l.strip() for l in d["plainLyrics"].splitlines()]
    elif d.get("instrumental"):
        c["instrumental"] = True
    else:
        return None
    return c


def dur_diff(c, duration):
    if not duration or not c.get("dur"):
        return None
    return abs(c["dur"] - duration)


def _norm(s):
    return re.sub(r"\W+", " ", (s or "").casefold()).strip()


def rank_candidates(cands, duration, title=""):
    """Önce süresi tutanlar, sonra zamanlamalı olanlar, sonra adı birebir aynı olanlar,
    sonra süre farkı en az olanlar."""
    def key(c):
        d = dur_diff(c, duration)
        ok = d is None or d <= MATCH_TOL
        kind = 0 if c.get("synced") else (1 if c.get("instrumental") else 2)
        same_name = 0 if _norm(c.get("name")) == _norm(title) else 1
        return (0 if ok else 1, kind, same_name, d if d is not None else MATCH_TOL)
    kept = [c for c in cands if (dur_diff(c, duration) or 0) <= WRONG_SONG] or cands
    return sorted(kept, key=key)


def lookup_lyrics(title, artist, album, duration):
    """Bütün aday söz kayıtlarını toplar ve süreye göre sıralar."""
    base = "https://lrclib.net/api"
    dur = int(round(duration)) if duration else None
    found, seen = [], set()

    def add(d):
        c = _candidate(d)
        if c and c["id"] not in seen:
            seen.add(c["id"])
            found.append(c)

    def good():
        return any(c.get("synced") and (dur_diff(c, duration) or 0) <= MATCH_TOL for c in found)

    if dur:
        for params in ({"track_name": title, "artist_name": artist, "album_name": album, "duration": dur},
                       {"track_name": title, "artist_name": artist, "duration": dur}):
            r = requests.get(base + "/get", params=params, headers=UA, timeout=10)
            if r.status_code == 200:
                add(r.json())
                break
    for params in ({"track_name": clean_title(title), "artist_name": first_artist(artist)},
                   {"q": f"{first_artist(artist)} {clean_title(title)}"}):
        if good() and len(found) >= 3:
            break
        r = requests.get(base + "/search", params=params, headers=UA, timeout=10)
        if r.status_code == 200:
            for d in r.json() or []:
                add(d)
    if not found:
        return {"none": True, "at": time.time()}
    return {"candidates": rank_candidates(found, duration, title)[:12], "choice": 0, "for_dur": duration or None}


RETRY_DAYS = 3  # söz bulunamayan şarkı, son aramadan bu kadar gün sonra çalarsa yeniden aranır


def is_expired(res):
    """"Bulunamadı" sonucu kalıcı değildir: söz sitesine sonradan eklenmiş olabilir.
    Arama zamanı yazılmamış (eski sürümden kalma) kayıtlar da yeniden aranır."""
    if res.get("candidates"):
        return False
    age = time.time() - float(res.get("at") or 0)
    return not 0 <= age < RETRY_DAYS * 86400


def key_hash(key):
    return hashlib.md5(key.encode("utf-8")).hexdigest()


def cache_path(key):
    return os.path.join(CACHE_DIR, key_hash(key) + "_v2.json")


def save_cache(key, res):
    try:
        with open(cache_path(key), "w", encoding="utf-8") as f:
            json.dump(res, f, ensure_ascii=False)
    except Exception:
        pass


class LyricsFetcher(QObject):
    done = Signal(str, object)

    def fetch(self, key, title, artist, album, duration):
        threading.Thread(target=self._run, args=(key, title, artist, album, duration), daemon=True).start()

    def _run(self, key, title, artist, album, duration):
        path = cache_path(key)
        try:
            if os.path.exists(path):
                with open(path, encoding="utf-8") as f:
                    cached = json.load(f)
                if not is_expired(cached):
                    self.done.emit(key, cached)
                    return
        except Exception:
            pass
        try:
            res = lookup_lyrics(title, artist, album, duration)
            save_cache(key, res)
        except Exception:
            res = {"error": True}
        self.done.emit(key, res)


# --------------------------------------------------------------------------- Otomatik senkron
# Bilgisayarın sesi (loopback) dinlenir. Vokaller çoğu şarkıda ortaya (iki kanala eşit) yerleştirilir,
# enstrümanlar sağa-sola yayılır. Orta (L+R) ile yan (L-R) kanalın farkından 250–3500 Hz bandında
# "vokal var mı" sinyali çıkarılır ve sözlerin "satır söyleniyor" zamanlarıyla karşılaştırılır.
# En iyi örtüşen kaydırma, şarkının senkron ayarı olarak kaydedilir.
SR = 16000
HOP = 320            # 0.02 sn (testlerde 0.05 sn'den belirgin şekilde daha isabetli)
WIN = 1024
FEAT_HOP = HOP / SR


class FeatureExtractor:
    """Her 0.05 sn'lik stereo ses parçası için "ortada vokal var mı" değeri üretir.
    Orta (L+R) kanalın, yan (L-R) kanala göre ne kadar baskın olduğu yumuşak bir maskeyle ölçülür;
    böylece iki kanala eşit dağılan vokaller öne çıkar, sağa-sola yayılan enstrümanlar bastırılır."""

    def __init__(self):
        import numpy as np
        self.np = np
        self.win = np.hanning(WIN)
        f = np.fft.rfftfreq(WIN, 1 / SR)
        self.band = (f >= 200) & (f <= 4000)
        self.tail = np.zeros((WIN - HOP, 2), dtype=np.float32)

    def push(self, chunk):
        np = self.np
        x = np.vstack([self.tail, chunk])[-WIN:]
        self.tail = x[-(WIN - HOP):]
        L = np.fft.rfft(x[:, 0] * self.win)[self.band]
        R = np.fft.rfft(x[:, 1] * self.win)[self.band]
        mid, side = np.abs(L + R), np.abs(L - R)
        centre = mid * (mid / (mid + side + 1e-9)) ** 4
        return float(np.log(np.sum(centre ** 2) + 1e-9))

    def push_many(self, chunk):
        """Birden çok HOP uzunluğundaki sesi tek seferde işler (daha az işlemci); her HOP için bir değer döner.
        push() ile aynı sonucu verir."""
        np = self.np
        n = len(chunk) // HOP
        x = np.vstack([self.tail, chunk[:n * HOP]])
        self.tail = x[-(WIN - HOP):]
        idx = np.arange(WIN)[None, :] + HOP * np.arange(n)[:, None]
        frames = x[idx]  # (n, WIN, 2)
        L = np.fft.rfft(frames[:, :, 0] * self.win, axis=1)[:, self.band]
        R = np.fft.rfft(frames[:, :, 1] * self.win, axis=1)[:, self.band]
        mid, side = np.abs(L + R), np.abs(L - R)
        centre = mid * (mid / (mid + side + 1e-9)) ** 4
        return np.log(np.sum(centre ** 2, axis=1) + 1e-9).tolist()


def _smooth(np, x, sec):
    k = max(1, int(sec / FEAT_HOP))
    return np.convolve(x, np.ones(k) / k, mode="same")


def _z(np, x):
    return (x - x.mean()) / (x.std() + 1e-9)


def estimate_offset(pos, feat, times, lines, max_lag=8.0):
    """Ses sinyalini sözlerle iki yoldan karşılaştırır ve en iyi kaydırmayı bulur:
      1) satır söylenirken vokal sinyali yüksek mi (etkinlik)
      2) satır başlarında vokal sinyali yükseliyor mu (başlangıç)
    Dönüş: (kaydırma sn, skor, ayrım). Skor, en iyi kaydırmanın diğerlerinden kaç standart sapma
    yukarıda olduğu; ayrım, en iyi tepe ile ondan uzak ikinci tepe arasındaki fark."""
    lags, comb = match_curve(pos, feat, times, lines, max_lag)
    b = int(comb.argmax())
    far = abs(lags - lags[b]) > 0.8
    second = comb[far].max() if far.any() else 0.0
    return float(lags[b]), float(comb[b]), float(comb[b] - second)


def halves_support(pos, feat, times, lines, lag):
    """Dinlenen sesin ilk ve ikinci yarısı bu kaydırmayı birbirinden bağımsız destekliyor mu?
    İki yarının bu kaydırmadaki skorlarının küçüğü döner."""
    h, out = len(pos) // 2, []
    for part in (slice(0, h), slice(h, None)):
        lags, comb = match_curve(pos[part], feat[part], times, lines)
        out.append(float(comb[abs(lags - lag) <= 0.25].max()))
    return min(out)


def match_curve(pos, feat, times, lines, max_lag=8.0):
    """Her kaydırma için sesin sözlerle ne kadar örtüştüğü: (kaydırmalar, skorlar)."""
    import numpy as np
    f = np.asarray(feat, dtype=float)
    p = np.asarray(pos, dtype=float)
    t = np.asarray(times, dtype=float)
    sung = np.array([bool(l.strip()) and l != GAP for l in lines])
    nxt = np.append(t[1:], t[-1] + 6)
    lens = np.array([len(l) if s else 0 for l, s in zip(lines, sung)])
    end = t + np.minimum(nxt - t - 0.1, 1.0 + 0.09 * lens)
    starts = t[sung]

    sm = _smooth(np, f, 0.1)
    g_act = _z(np, sm - _smooth(np, sm, 6))
    nov = np.maximum(np.diff(sm, prepend=sm[0]), 0)
    g_on = _z(np, nov - _smooth(np, nov, 3))

    lags = np.arange(-max_lag, max_lag + 1e-6, 0.05)
    c_act = np.zeros(len(lags))
    c_on = np.zeros(len(lags))
    for i, lag in enumerate(lags):
        q = p + lag
        k = np.searchsorted(t, q, side="right") - 1
        ok = k >= 0
        kk = np.where(ok, k, 0)
        act = (ok & sung[kk] & (q < end[kk])).astype(float)
        if act.std() > 1e-6:
            c_act[i] = np.mean(g_act * _z(np, act))
        j = np.clip(np.searchsorted(starts, q), 1, max(1, len(starts) - 1))
        if len(starts) >= 2:
            dist = np.minimum(np.abs(q - starts[j - 1]), np.abs(q - starts[j]))
            on = np.exp(-0.5 * (dist / 0.12) ** 2)
            if on.std() > 1e-6:
                c_on[i] = np.mean(g_on * _z(np, on))
    return lags, (_z(np, c_act) + _z(np, c_on)) / 2


class AutoSync(QObject):
    """Arka planda sesi dinleyip şarkının senkron kaydırmasını bulur."""
    found = Signal(int, float)  # (dinleme oturumu, kaydırma)

    BATCH = 5         # sesten bir seferde kaç adım (5 x 20 ms = 0.1 sn) okunup birlikte işlenir
    MIN_SEC = 35      # tahmin için gereken en az dinleme süresi
    KEEP_SEC = 120    # en fazla ne kadar geriye bakılır
    EVERY = 5         # oturana kadar kaç saniyede bir tahmin yapılır
    RECHECK = 15      # oturduktan sonra kaç saniyede bir yeniden kontrol edilir
    # Karar kuralları. Alakasız sözlerle yapılan testte eski kural denemelerin yarısında yanlış "buldum" diyordu.
    #   window: kabul edilen en büyük kaydırma (sn)   margin: ikinci adaya en az fark
    #   half: sesin iki yarısının ayrı ayrı desteği   apart: tutan iki tahmin arasında en az yeni ses (sn)
    # Bu kurallar yalnızca süresi şarkıyla TUTMAYAN söz kayıtları içindir. Süresi tutan kayıtların zamanlaması
    # konuşma tanımayla ölçüldü ve zaten doğru çıktı; onları "düzeltmek" sözleri bozuyordu, bu yüzden dokunulmaz.
    OTHER_VERSION = {"window": 8.0, "margin": 1.0, "half": 1.5, "apart": 30}
    AGREE = 0.3       # iki tahmin bu kadar yakınsa "tutuyor" sayılır (sn)

    def __init__(self, overlay):
        super().__init__()
        self.ov = overlay
        self.lock = threading.Lock()
        self.available = True
        self.state = "bekliyor"
        self._alive = True
        self.gen = 0      # her şarkı / söz sürümü yeni bir dinleme oturumudur
        self.reset()
        threading.Thread(target=self._run, daemon=True).start()

    def reset(self):
        with getattr(self, "lock", threading.Lock()):
            self.gen += 1  # eski şarkıdan kalan ses ve tahminler artık kabul edilmez
            self.pos, self.feat = [], []
            self.estimates = []
            self.heard = 0.0
            self.settled = None  # bu oturumda bulunan kaydırma
            self.next_est = 0.0

    def stop(self):
        self._alive = False

    def _wanted(self):
        ov = self.ov
        return (ov.autosync_on and ov.version_warn and ov.clk_playing and not ov.tl_stale and ov.lines and not ov.estimated
                and ov.offset_src != "manual" and ov.track_key is not None)

    def _run(self):
        try:
            import numpy as np
            import soundcard as sc
            import warnings
            warnings.filterwarnings("ignore", module="soundcard")
        except Exception:
            self.available = False
            self.state = "kapalı (numpy/soundcard kurulu değil)"
            return
        while self._alive:
            if not self._wanted():
                self.state = "bekliyor" if self.ov.version_warn or not self.ov.lines else "gerek yok, sözler bu sürüme ait"
                time.sleep(0.5)
                continue
            try:
                mic = sc.get_microphone(id=str(sc.default_speaker().name), include_loopback=True)
                # 0.3 sn'lik tampon: 50 ms'de bir boşaltırken taşıp ses kaybolmasın
                with mic.recorder(samplerate=SR, channels=2, blocksize=int(SR * 0.3)) as rec:
                    fx = FeatureExtractor()
                    buf = None
                    gen = self.gen
                    self.state = "dinleniyor"
                    while self._alive and self._wanted() and self.gen == gen:
                        chunk = self._read_audio(rec, np)
                        if chunk is None or not len(chunk):
                            continue
                        p_end = self.ov.now_pos()  # tamponun sonu = şu an
                        if chunk.ndim == 1 or chunk.shape[1] < 2:
                            chunk = np.repeat(chunk.reshape(-1, 1), 2, axis=1)
                        buf = np.vstack([buf, chunk[:, :2].astype(np.float32)]) if buf is not None \
                            else chunk[:, :2].astype(np.float32)
                        n = len(buf) // HOP
                        if n == 0:
                            continue
                        values = fx.push_many(buf[:n * HOP])
                        rest = len(buf) - n * HOP
                        for j, v in enumerate(values):
                            hop_end = p_end - (rest + (n - 1 - j) * HOP) / SR
                            self._add(gen, hop_end - WIN / SR / 2, v)
                        buf = buf[n * HOP:]
            except Exception:
                self.state = "ses aygıtı okunamadı"
                time.sleep(3)

    def _read_audio(self, rec, np):
        """50 ms uyuyup o ana kadar biriken sesi bir seferde alır.
        soundcard'ın kendi bekleme döngüsü veri yokken ~1 ms'de bir uyanıp işlemci harcadığı için
        (tek çekirdeğin ~%6'sı) biriken veri doğrudan boşaltılır; bu yol yoksa eski yönteme dönülür."""
        if getattr(self, "_drain_ok", True):
            try:
                time.sleep(0.05)
                parts = []
                while rec._capture_available_frames() > 0:
                    parts.append(rec.record(numframes=None))
                return np.vstack(parts) if parts else None
            except Exception:
                self._drain_ok = False
        return rec.record(numframes=HOP * self.BATCH)

    def _add(self, gen, p, value):
        with self.lock:
            if gen != self.gen:
                return
            if self.pos and abs(p - (self.pos[-1] + FEAT_HOP)) > 0.6:
                self.pos, self.feat = [], []  # ileri/geri sarıldı
            self.pos.append(p)
            self.feat.append(value)
            self.heard = getattr(self, "heard", 0.0) + FEAT_HOP
            keep = int(self.KEEP_SEC / FEAT_HOP)
            if len(self.pos) > keep:
                del self.pos[:-keep], self.feat[:-keep]
            n = len(self.pos)
            ready = n * FEAT_HOP >= self.MIN_SEC and time.monotonic() >= self.next_est
            if ready:
                self.next_est = time.monotonic() + (self.EVERY if self.settled is None else self.RECHECK)
                pos, feat, heard = list(self.pos), list(self.feat), self.heard
        if ready:
            self._estimate(gen, pos, feat, heard)

    def _estimate(self, gen, pos, feat, heard):
        times, lines = list(self.ov.times), list(self.ov.lines)
        if not times or len(times) != len(lines):
            return
        rule = self.OTHER_VERSION
        lag, score, margin = estimate_offset(pos, feat, times, lines)
        sure = (margin >= rule["margin"] and abs(lag) <= rule["window"]
                and halves_support(pos, feat, times, lines, lag) >= rule["half"])
        with self.lock:
            if gen != self.gen:
                return  # hesap sürerken şarkı değişti
            self.last = (lag, score, margin)
            if not sure:
                if self.settled is None:
                    self.state = "dinleniyor (henüz emin değil)"
                return
            self.estimates = (self.estimates + [(heard, lag)])[-8:]
        # en az rule["apart"] sn arayla yapılmış ve birbirini tutan iki tahmin gerekir;
        # nakarat tekrarlarından kaynaklanan tek seferlik yanlış eşleşmeler böyle elenir
        agreeing = [l for h, l in self.estimates if abs(l - lag) <= self.AGREE]
        spread = [h for h, l in self.estimates if abs(l - lag) <= self.AGREE]
        if len(agreeing) >= 2 and max(spread) - min(spread) >= rule["apart"]:
            import statistics
            value = round(statistics.median(agreeing), 2)
            self.state = f"oturdu ({value:+.2f} sn), {self.RECHECK} sn'de bir kontrol ediliyor"
            self.settled = value
            self.found.emit(gen, value)


# --------------------------------------------------------------------------- Yardımcılar
def rgba(t):
    c = QColor(t[0], t[1], t[2])
    c.setAlphaF(t[3])
    return c


def luminance(c):
    """WCAG göreli parlaklık (0 siyah, 1 beyaz)."""
    def f(v):
        return v / 12.92 if v <= 0.03928 else ((v + 0.055) / 1.055) ** 2.4
    return 0.2126 * f(c.redF()) + 0.7152 * f(c.greenF()) + 0.0722 * f(c.blueF())


def contrast(a, b):
    """İki renk arasındaki WCAG kontrast oranı (1–21)."""
    la, lb = luminance(a), luminance(b)
    return (max(la, lb) + 0.05) / (min(la, lb) + 0.05)


def opposite_color(bg, prev=None, want=7.0):
    """Arka planın zıttı olan, okunaklı yazı rengi.
    Ton renk çemberinde tam karşıdan (180°) alınır; açıklık ise kontrast en az `want` olana kadar beyaza ya da
    siyaha doğru kaydırılır. (Rengi yalnızca ters çevirmek yetmez: grinin tersi yine gridir ve okunmaz.)
    `prev` verilirse açık/koyu yönü ancak diğer yön belirgin şekilde iyiyse değişir; renk gidip gelmez."""
    cw, cb = contrast(QColor("white"), bg), contrast(QColor("black"), bg)
    light = cw >= cb
    if prev is not None:
        prev_light = luminance(prev) > luminance(bg)
        if prev_light != light and max(cw, cb) < 1.35 * min(cw, cb):
            light = prev_light
    hue = bg.hslHueF()
    sat = bg.hslSaturationF() * min(1.0, 4 * min(bg.lightnessF(), 1 - bg.lightnessF()))
    if hue < 0 or sat < 0.12:
        return QColor("white") if light else QColor("black")  # gri tonların zıt tonu yoktur
    hue, sat = (hue + 0.5) % 1.0, min(0.95, 0.45 + sat * 0.5)
    for i in range(26):
        li = 0.60 + 0.40 * i / 25 if light else 0.40 - 0.40 * i / 25
        c = QColor.fromHslF(hue, sat, li)
        if contrast(c, bg) >= want:
            return c
    return QColor("white") if light else QColor("black")


def mix(a, b, k):
    return QColor.fromRgbF(a.redF() + (b.redF() - a.redF()) * k, a.greenF() + (b.greenF() - a.greenF()) * k,
                           a.blueF() + (b.blueF() - a.blueF()) * k, a.alphaF() + (b.alphaF() - a.alphaF()) * k)


def smoothstep(e0, e1, x):
    x = max(0.0, min(1.0, (x - e0) / (e1 - e0)))
    return x * x * (3 - 2 * x)


def force_topmost(hwnd):
    # HWND_TOPMOST, SWP_NOSIZE | SWP_NOMOVE | SWP_NOACTIVATE
    # Not: SetWindowPos'un tipleri tanımlı olmalı; yoksa 64 bit'te -1 bozuk gider ve çağrı sessizce başarısız olur.
    ctypes.windll.user32.SetWindowPos(hwnd, HWND_TOPMOST, 0, 0, 0, 0, 0x0001 | 0x0002 | 0x0010)


# --------------------------------------------------------------------------- Kenarlıksız tam ekran
# Oyunların "özel tam ekran" modu (Minecraft F11 gibi) hiçbir pencerenin üstte görünmesine izin vermez.
# Oyunu pencere modundayken kenarlıksız + ekran boyutunda yaparak aynı tam ekran görüntüsü elde edilir
# ve söz penceresi üstte kalabilir.
from ctypes import wintypes

user32 = ctypes.windll.user32
user32.GetWindowLongPtrW.restype = ctypes.c_ssize_t
user32.GetWindowLongPtrW.argtypes = [wintypes.HWND, ctypes.c_int]
user32.SetWindowLongPtrW.restype = ctypes.c_ssize_t
user32.SetWindowLongPtrW.argtypes = [wintypes.HWND, ctypes.c_int, ctypes.c_ssize_t]
user32.GetForegroundWindow.restype = wintypes.HWND
user32.MonitorFromWindow.restype = wintypes.HANDLE
user32.MonitorFromWindow.argtypes = [wintypes.HWND, wintypes.DWORD]
user32.GetMonitorInfoW.argtypes = [wintypes.HANDLE, ctypes.c_void_p]
user32.GetWindowRect.argtypes = [wintypes.HWND, ctypes.POINTER(wintypes.RECT)]
user32.GetClassNameW.argtypes = [wintypes.HWND, wintypes.LPWSTR, ctypes.c_int]
user32.GetWindowTextW.argtypes = [wintypes.HWND, wintypes.LPWSTR, ctypes.c_int]
user32.IsWindowVisible.argtypes = [wintypes.HWND]
user32.IsZoomed.argtypes = [wintypes.HWND]
user32.ShowWindow.argtypes = [wintypes.HWND, ctypes.c_int]
user32.IsIconic.argtypes = [wintypes.HWND]
user32.SetForegroundWindow.argtypes = [wintypes.HWND]
user32.SetWindowPos.argtypes = [wintypes.HWND, wintypes.HWND, ctypes.c_int, ctypes.c_int, ctypes.c_int, ctypes.c_int,
                                ctypes.c_uint]
user32.SetWindowPos.restype = wintypes.BOOL
HWND_TOPMOST = wintypes.HWND(-1 & 0xFFFFFFFFFFFFFFFF)
HWND_NOTOPMOST = wintypes.HWND(-2 & 0xFFFFFFFFFFFFFFFF)

GWL_STYLE, GWL_EXSTYLE = -16, -20
WS_CAPTION, WS_THICKFRAME, WS_SYSMENU = 0x00C00000, 0x00040000, 0x00080000
WS_MINIMIZEBOX, WS_MAXIMIZEBOX, WS_EX_TOPMOST = 0x00020000, 0x00010000, 0x00000008
SWP_FRAMECHANGED, SWP_NOZORDER, SWP_NOOWNERZORDER = 0x0020, 0x0004, 0x0200


class MONITORINFO(ctypes.Structure):
    _fields_ = [("cbSize", wintypes.DWORD), ("rcMonitor", wintypes.RECT),
                ("rcWork", wintypes.RECT), ("dwFlags", wintypes.DWORD)]


_borderless_saved = {}


def _win_text(hwnd, fn):
    buf = ctypes.create_unicode_buffer(256)
    fn(hwnd, buf, 256)
    return buf.value


user32.GetWindowThreadProcessId.argtypes = [wintypes.HWND, ctypes.POINTER(wintypes.DWORD)]
user32.IsWindow.argtypes = [wintypes.HWND]
kernel32 = ctypes.windll.kernel32
kernel32.OpenProcess.restype = wintypes.HANDLE
kernel32.OpenProcess.argtypes = [wintypes.DWORD, wintypes.BOOL, wintypes.DWORD]
kernel32.QueryFullProcessImageNameW.argtypes = [wintypes.HANDLE, wintypes.DWORD, wintypes.LPWSTR,
                                                ctypes.POINTER(wintypes.DWORD)]
kernel32.CloseHandle.argtypes = [wintypes.HANDLE]

SHELL_CLASSES = {"Progman", "WorkerW", "Shell_TrayWnd", "Shell_SecondaryTrayWnd", "NotifyIconOverflowWindow"}

# Hile korumalı oyunlara otomatik olarak hiç dokunulmaz (pencereyle oynamak ve tuş göndermek
# hile korumasının hoşuna gitmeyebilir). Bilinen oyunlar + oyun klasöründeki hile koruması izleri.
ANTICHEAT_EXES = {
    "valorant-win64-shipping.exe", "valorant.exe", "league of legends.exe", "cs2.exe", "csgo.exe",
    "fortniteclient-win64-shipping.exe", "r5apex.exe", "r5apex_dx12.exe", "rainbowsix.exe", "rainbowsix_be.exe",
    "escapefromtarkov.exe", "tslgame.exe", "overwatch.exe", "destiny2.exe", "rustclient.exe", "dayz_x64.exe",
    "gta5.exe", "gta5_enhanced.exe", "fivem.exe", "eldenring.exe", "bf2042.exe", "cod.exe", "cod23-cod.exe",
    "modernwarfare.exe", "blackops6.exe", "deadbydaylight-win64-shipping.exe", "thefinals.exe",
    "marvel-win64-shipping.exe", "warthunder.exe", "aces.exe", "pubg.exe", "halo infinite.exe",
}
ANTICHEAT_MARKERS = ("easyanticheat", "battleye", "beservice", "start_protected_game", "eac_launcher",
                     "vanguard", "faceit", "xigncode", "nprotect", "gameguard")
SHARED_FOLDERS = {"appdata", "roaming", "local", "locallow", "program files", "program files (x86)",
                  "programdata", "common", "steamapps", "steamlibrary", "games", "epic games", "xboxgames",
                  "windowsapps", "desktop", "downloads", "documents", "users"}
_anticheat_cache = {}


def window_exe(hwnd):
    """Pencerenin ait olduğu programın tam yolu."""
    pid = wintypes.DWORD()
    user32.GetWindowThreadProcessId(hwnd, ctypes.byref(pid))
    h = kernel32.OpenProcess(0x1000, False, pid.value)  # PROCESS_QUERY_LIMITED_INFORMATION
    if not h:
        return ""
    try:
        buf = ctypes.create_unicode_buffer(1024)
        size = wintypes.DWORD(1024)
        return buf.value if kernel32.QueryFullProcessImageNameW(h, 0, buf, ctypes.byref(size)) else ""
    finally:
        kernel32.CloseHandle(h)


def has_anticheat(exe):
    """Oyun hile korumalı mı? Bilinen oyun listesi + programın klasöründe ve üst klasörlerinde
    EasyAntiCheat / BattlEye / Vanguard gibi izler aranır."""
    if not exe:
        return False
    if exe in _anticheat_cache:
        return _anticheat_cache[exe]
    name = os.path.basename(exe).lower()
    found = name in ANTICHEAT_EXES or "riot games" in exe.lower()
    folder = os.path.dirname(exe)
    home = os.path.expanduser("~").lower()
    for _ in range(4):
        if found or not folder:
            break
        # ortak klasörlere (AppData, Program Files, steamapps…) çıkılmaz: oralarda başka oyunların
        # hile koruması klasörleri olabilir
        if os.path.basename(folder).lower() in SHARED_FOLDERS or folder.lower() == home \
                or os.path.dirname(folder) == folder:
            break
        try:
            found = any(e.lower().startswith(ANTICHEAT_MARKERS) for e in os.listdir(folder))
        except OSError:
            pass
        parent = os.path.dirname(folder)
        if parent == folder:
            break
        folder = parent
    _anticheat_cache[exe] = found
    return found


def spotify_playing_without_session():
    """Spotify'ın penceresi "Sanatçı - Şarkı" başlığını gösteriyorsa Spotify çalıyordur."""
    found = []
    proto = ctypes.WINFUNCTYPE(wintypes.BOOL, wintypes.HWND, wintypes.LPARAM)

    def cb(hwnd, _):
        if user32.IsWindowVisible(hwnd):
            title = _win_text(hwnd, user32.GetWindowTextW)
            if " - " in title and os.path.basename(window_exe(hwnd)).lower() == "spotify.exe":
                found.append(hwnd)
                return False
        return True

    try:
        user32.EnumWindows(proto(cb), 0)
    except Exception:
        return False
    return bool(found)


gdi32 = ctypes.windll.gdi32
user32.GetDC.argtypes, user32.GetDC.restype = [wintypes.HWND], wintypes.HDC
user32.ReleaseDC.argtypes = [wintypes.HWND, wintypes.HDC]
gdi32.CreateCompatibleDC.argtypes, gdi32.CreateCompatibleDC.restype = [wintypes.HDC], wintypes.HDC
gdi32.CreateCompatibleBitmap.argtypes = [wintypes.HDC, ctypes.c_int, ctypes.c_int]
gdi32.CreateCompatibleBitmap.restype = wintypes.HBITMAP
gdi32.SelectObject.argtypes, gdi32.SelectObject.restype = [wintypes.HDC, wintypes.HGDIOBJ], wintypes.HGDIOBJ
gdi32.StretchBlt.argtypes = [wintypes.HDC] + [ctypes.c_int] * 4 + [wintypes.HDC] + [ctypes.c_int] * 4 + [wintypes.DWORD]
gdi32.GetDIBits.argtypes = [wintypes.HDC, wintypes.HBITMAP, wintypes.UINT, wintypes.UINT, ctypes.c_void_p,
                            ctypes.c_void_p, wintypes.UINT]
gdi32.DeleteObject.argtypes = [wintypes.HGDIOBJ]
gdi32.DeleteDC.argtypes = [wintypes.HDC]


def screen_color_under(hwnd, w=40, h=24, part=None):
    """Pencerenin kapladığı alanda ekranda görünen baskın rengi bulur (okunamazsa None).
    Alan 40x24 noktaya indirgenir ve her kanalın ortancası alınır: yazılar alanın küçük bir kısmını
    kapladığından ortanca, yazıyı değil arkasındaki rengi verir. Görüntü saklanmaz.
    `part`: pencerenin yalnızca bir bölümüne bakmak için (sol, üst, sağ, alt) oranları."""
    r = wintypes.RECT()
    if not user32.GetWindowRect(hwnd, ctypes.byref(r)) or r.right <= r.left or r.bottom <= r.top:
        return None
    if part:
        rw, rh = r.right - r.left, r.bottom - r.top
        r = wintypes.RECT(r.left + int(part[0] * rw), r.top + int(part[1] * rh),
                          r.left + max(1, int(part[2] * rw)), r.top + max(1, int(part[3] * rh)))
    buf = (ctypes.c_ubyte * (w * h * 4))()
    screen = user32.GetDC(None)
    if not screen:
        return None
    dc = bmp = old = None
    try:
        dc = gdi32.CreateCompatibleDC(screen)
        bmp = gdi32.CreateCompatibleBitmap(screen, w, h)
        old = gdi32.SelectObject(dc, bmp)
        if not gdi32.StretchBlt(dc, 0, 0, w, h, screen, r.left, r.top, r.right - r.left, r.bottom - r.top,
                                0x00CC0020):  # SRCCOPY
            return None
        gdi32.SelectObject(dc, old)
        old = None
        # BITMAPINFOHEADER: 32 bit, yukarıdan aşağıya
        head = (ctypes.c_int32 * 11)(40, w, -h, 1 | (32 << 16), 0, 0, 0, 0, 0, 0, 0)
        if gdi32.GetDIBits(dc, bmp, 0, h, buf, head, 0) != h:
            return None
    finally:
        if old:
            gdi32.SelectObject(dc, old)
        if bmp:
            gdi32.DeleteObject(bmp)
        if dc:
            gdi32.DeleteDC(dc)
        user32.ReleaseDC(None, screen)
    raw = bytes(buf)
    mid = w * h // 2
    b, g, red = (sorted(raw[i::4])[mid] for i in range(3))
    return QColor(red, g, b)


def is_java_game(hwnd):
    """Minecraft (Java) ve istemcileri (SonOyuncu, Lunar, Badlion…) GLFW/LWJGL penceresi kullanır
    ve F11 ile tam ekrandan çıkar."""
    cls = _win_text(hwnd, user32.GetClassNameW)
    return (cls.startswith("GLFW") or cls == "LWJGL") and "helper" not in cls.lower()


def monitor_rect(hwnd):
    mi = MONITORINFO()
    mi.cbSize = ctypes.sizeof(MONITORINFO)
    user32.GetMonitorInfoW(user32.MonitorFromWindow(hwnd, 2), ctypes.byref(mi))
    return mi.rcMonitor


def covers_monitor(hwnd):
    r = wintypes.RECT()
    user32.GetWindowRect(hwnd, ctypes.byref(r))
    m = monitor_rect(hwnd)
    return r.left <= m.left and r.top <= m.top and r.right >= m.right and r.bottom >= m.bottom


def d3d_fullscreen_running():
    """Windows'a göre şu an özel tam ekranda çalışan bir Direct3D oyunu var mı?"""
    state = ctypes.c_int(0)
    try:
        if ctypes.windll.shell32.SHQueryUserNotificationState(ctypes.byref(state)) == 0:
            return state.value == 3  # QUNS_RUNNING_D3D_FULL_SCREEN
    except Exception:
        pass
    return False


def is_exclusive_fullscreen(hwnd):
    style = user32.GetWindowLongPtrW(hwnd, GWL_STYLE)
    ex = user32.GetWindowLongPtrW(hwnd, GWL_EXSTYLE)
    return not (style & WS_CAPTION) and bool(ex & WS_EX_TOPMOST) and hwnd not in _borderless_saved


def _press_key(vk):
    user32.keybd_event(vk, 0, 0, 0)
    time.sleep(0.05)
    user32.keybd_event(vk, 0, 2, 0)  # KEYEVENTF_KEYUP


def _leave_exclusive_fullscreen(hwnd):
    """Oyunu öne getirip özel tam ekrandan pencere moduna geçirir: Minecraft (Java) için F11,
    diğer oyunlarda çoğu oyunun desteklediği Alt+Enter."""
    if user32.IsIconic(hwnd):
        user32.ShowWindow(hwnd, 9)  # SW_RESTORE
    if user32.GetForegroundWindow() != hwnd:
        _press_key(0x12)  # Alt: Windows'un öne getirme kısıtlamasını kaldırır
        user32.SetForegroundWindow(hwnd)
    time.sleep(0.7)
    if user32.GetForegroundWindow() != hwnd:
        return False
    # Ctrl+Alt bırakılmadan F11 gönderilirse oyun Ctrl+Alt+F11 görür
    t0 = time.time()
    while time.time() - t0 < 2 and any(user32.GetAsyncKeyState(vk) & 0x8000 for vk in (0x10, 0x11, 0x12, 0x5B)):
        time.sleep(0.03)
    if is_java_game(hwnd):
        _press_key(0x7A)  # F11
    else:
        user32.keybd_event(0x12, 0, 0, 0)  # Alt+Enter
        _press_key(0x0D)
        user32.keybd_event(0x12, 0, 2, 0)
    for _ in range(30):
        time.sleep(0.1)
        if not is_exclusive_fullscreen(hwnd):
            time.sleep(0.4)
            return True
    return False


def toggle_borderless(hwnd):
    """Pencereyi kenarlıksız tam ekran yapar; tekrar çağrılınca eski haline döndürür."""
    if not hwnd:
        return "Pencere bulunamadı."
    if hwnd in _borderless_saved:
        style, r = _borderless_saved.pop(hwnd)
        user32.SetWindowLongPtrW(hwnd, GWL_STYLE, style)
        user32.SetWindowPos(hwnd, 0, r.left, r.top, r.right - r.left, r.bottom - r.top,
                            SWP_FRAMECHANGED | SWP_NOZORDER | SWP_NOOWNERZORDER)
        return "Pencere eski haline döndü."
    if is_exclusive_fullscreen(hwnd) and not _leave_exclusive_fullscreen(hwnd):
        return ("Oyun özel tam ekrandan çıkarılamadı. Oyunun görüntü ayarından pencere moduna "
                "ya da 'Kenarlıksız / Pencereli tam ekran' moduna geç.")
    style = user32.GetWindowLongPtrW(hwnd, GWL_STYLE)
    if user32.IsIconic(hwnd):
        user32.ShowWindow(hwnd, 9)
    if user32.IsZoomed(hwnd):
        user32.ShowWindow(hwnd, 9)  # SW_RESTORE
    r = wintypes.RECT()
    user32.GetWindowRect(hwnd, ctypes.byref(r))
    _borderless_saved[hwnd] = (style, r)
    user32.SetWindowLongPtrW(hwnd, GWL_STYLE,
                             style & ~(WS_CAPTION | WS_THICKFRAME | WS_SYSMENU | WS_MINIMIZEBOX | WS_MAXIMIZEBOX))
    m = monitor_rect(hwnd)
    user32.SetWindowPos(hwnd, 0, m.left, m.top, m.right - m.left, m.bottom - m.top,
                        SWP_FRAMECHANGED | SWP_NOOWNERZORDER)
    return "Kenarlıksız tam ekran açıldı. Geri almak için tekrar Ctrl+Alt+F."


class HotkeyThread(QThread):
    """Genel kısayolları dinler (oyun öndeyken de çalışır):
    Ctrl+Alt+F → kenarlıksız tam ekran, Ctrl+Alt+L → sözleri göster/gizle."""
    pressed = Signal(str)
    failed = Signal(str)
    KEYS = {1: "F", 2: "L"}

    def run(self):
        self.tid = ctypes.windll.kernel32.GetCurrentThreadId()
        ok = []
        for hid, key in self.KEYS.items():
            # MOD_ALT | MOD_CONTROL | MOD_NOREPEAT
            if user32.RegisterHotKey(None, hid, 0x0001 | 0x0002 | 0x4000, ord(key)):
                ok.append(hid)
            else:
                self.failed.emit(key)
        if not ok:
            return
        msg = wintypes.MSG()
        while user32.GetMessageW(ctypes.byref(msg), None, 0, 0) > 0:
            if msg.message == 0x0312 and msg.wParam in self.KEYS:  # WM_HOTKEY
                self.pressed.emit(self.KEYS[msg.wParam])
        for hid in ok:
            user32.UnregisterHotKey(None, hid)

    def stop(self):
        if getattr(self, "tid", None):
            user32.PostThreadMessageW(self.tid, 0x0012, 0, 0)  # WM_QUIT
        self.wait(1000)


def draw_icon(size):
    """Uygulamanın ikonu: bayrakları şarkı sözü satırları olan bir nota; ortadaki satır, uygulamadaki
    gibi "söylenen satır" olarak vurgulu. Her boyut ayrı çizilir, küçükte çizgiler kalınlaşır."""
    pm = QPixmap(size, size)
    pm.fill(Qt.transparent)
    p = QPainter(pm)
    p.setRenderHint(QPainter.Antialiasing)
    p.scale(size / 64, size / 64)
    p.setPen(Qt.NoPen)
    bg = QLinearGradient(6, 2, 58, 62)
    bg.setColorAt(0, QColor("#6d5bff"))
    bg.setColorAt(1, QColor("#241a66"))
    p.setBrush(bg)
    p.drawRoundedRect(QRectF(1, 1, 62, 62), 16, 16)
    small = size <= 24
    white, hot = QColor("#ffffff"), QColor("#ffb347")
    stem, bar = (7, 8) if small else (5, 6.5)
    # nota: sap ve baş
    p.setBrush(white)
    p.drawRoundedRect(QRectF(25, 11, stem, 38), stem / 2, stem / 2)
    p.save()
    p.translate(21.5, 47)
    p.rotate(-18)
    p.drawEllipse(QRectF(-10.5, -7.5, 21, 15))
    p.restore()
    # bayraklar: söz satırları (geçmiş, söylenen, gelecek)
    rows = ((11, 18, white), (23, 23, hot)) if small else ((11, 18, white), (21.5, 25, hot), (32, 15, white))
    for i, (y, w, c) in enumerate(rows):
        c = QColor(c)
        if i == 2:
            c.setAlphaF(0.6)
        p.setBrush(c)
        p.drawRoundedRect(QRectF(25, y, w + stem, bar), bar / 2, bar / 2)
    p.setBrush(white)  # sap, satırların üstünde kesintisiz görünsün
    p.drawRoundedRect(QRectF(25, 11, stem, 38), stem / 2, stem / 2)
    p.end()
    return pm


def make_icon():
    icon = QIcon()
    for size in (16, 20, 24, 32, 40, 48, 64, 128, 256):
        icon.addPixmap(draw_icon(size))
    return icon


RUN_KEY = r"Software\Microsoft\Windows\CurrentVersion\Run"


def autostart_enabled():
    import winreg
    try:
        with winreg.OpenKey(winreg.HKEY_CURRENT_USER, RUN_KEY) as k:
            winreg.QueryValueEx(k, APP_NAME)
            return True
    except OSError:
        return False


def set_autostart(on):
    import winreg
    with winreg.OpenKey(winreg.HKEY_CURRENT_USER, RUN_KEY, 0, winreg.KEY_SET_VALUE) as k:
        if on:
            pyw = os.path.join(os.path.dirname(sys.executable), "pythonw.exe")
            if not os.path.exists(pyw):
                pyw = sys.executable
            winreg.SetValueEx(k, APP_NAME, 0, winreg.REG_SZ, f'"{pyw}" "{os.path.abspath(__file__)}"')
        else:
            try:
                winreg.DeleteValue(k, APP_NAME)
            except OSError:
                pass


# --------------------------------------------------------------------------- Pencere
class LyricsOverlay(QWidget):
    PAD = 26
    GRIP = 18
    fs_msg = Signal(str)  # arka plandaki tam ekran işleminden gelen bildirim

    def __init__(self):
        super().__init__(None, Qt.FramelessWindowHint | Qt.WindowStaysOnTopHint | Qt.Tool |
                         Qt.WindowDoesNotAcceptFocus | Qt.NoDropShadowWindowHint)
        self.setAttribute(Qt.WA_TranslucentBackground)
        self.setAttribute(Qt.WA_ShowWithoutActivating)
        self.setMouseTracking(True)
        self.setMinimumSize(260, 120)
        self.setWindowTitle("Spotify Şarkı Sözleri")

        self.cfg = QSettings("ClaudeTools", APP_NAME)
        self.font_px = int(self.cfg.value("font_px", 30))
        self.theme = self.cfg.value("theme", "Koyu")
        if self.theme not in THEMES:
            self.theme = "Koyu"
        self.bg_opacity = float(self.cfg.value("bg_opacity", 0.78))
        # yazı rengi: "smart" (arka planın zıttı), "theme" ya da "#rrggbb"
        self.text_color = str(self.cfg.value("text_color", "smart"))
        if self.text_color not in ("smart", "theme") and not QColor(self.text_color).isValid():
            self.text_color = "smart"
        self.color_target = QColor("white")  # akıllı renk: ulaşılacak renk
        self.color_shown = QColor("white")   # ekrandaki renk, hedefe yumuşakça yaklaşır
        self.sampled_bg = None               # rengin en son hesaplandığı arka plan
        self.align_center = self.cfg.value("align_center", "false") == "true"
        self.show_header = self.cfg.value("show_header", "true") == "true"
        self.cfg.remove("offset")  # eski sürümün tüm şarkılar için ortak ayarı
        self.autosync_on = self.cfg.value("autosync", "true") == "true"
        # senkron ayarı şarkıya (ve seçilen söz sürümüne) özeldir
        self.offset = 0.0          # hedef değer (sn)
        self.offset_shown = 0.0    # ekranda kullanılan, hedefe yumuşakça yaklaşan değer
        self.offset_src = ""       # "", "manual" ya da "auto"
        self.res = None            # bulunan aday sözler
        self.cand = None           # seçili aday
        self.version_warn = False
        self.locked = self.cfg.value("locked", "false") == "true"
        geo = self.cfg.value("geometry")
        if geo:
            self.setGeometry(*[int(v) for v in geo])
        if not geo or not self.on_some_screen():
            # ilk açılış ya da kayıtlı konum artık bağlı olmayan bir monitörde: ana ekranın altına al
            scr = QGuiApplication.primaryScreen().availableGeometry()
            w, h = min(self.width() if geo else 720, scr.width()), min(self.height() if geo else 320, scr.height())
            self.setGeometry(scr.x() + (scr.width() - w) // 2, scr.bottom() - h - 60, w, h)

        # müzik çalmazken gizlenme
        self.HIDE_AFTER = 8.0      # müzik durduktan kaç sn sonra kaybolsun
        self.auto_hide = self.cfg.value("auto_hide", "true") == "true"
        # söz yokken: "compact" ince satır, "hide" tamamen gizle, "box" büyük kutu
        self.no_lyrics_mode = str(self.cfg.value("no_lyrics_mode", "compact"))
        if self.no_lyrics_mode not in NO_LYRICS_MODES:
            self.no_lyrics_mode = "compact"
        self.no_lyrics = ""        # söz yoksa nedeni ("söz bulunamadı"…)
        self.no_lyrics_peek = False  # "tamamen gizle" açıkken kullanıcı bu şarkıda Göster dedi
        self.compact = False
        self.compact_k = 0.0       # 0 büyük kutu … 1 ince satır (yumuşak geçiş)
        self.user_hidden = False   # kullanıcı Gizle dedi (menü / Ctrl+Alt+L)
        self.peek = False          # müzik yokken kullanıcı Göster dedi: müzik başlayana kadar açık kalsın
        self.last_playing = time.monotonic()
        self.fade = 1.0
        self._last_sig = None

        # hızlı şarkı geçişinde her şarkı için ayrı arama yapılmasın
        self.fetch_timer = QTimer(self, singleShot=True, interval=700, timeout=self.fetch_current)
        self.pending_fetch = None

        # oynatma durumu
        self.track_key = None
        self.title = self.artist = ""
        self.duration = 0.0
        self.clk_base, self.clk_mono, self.clk_playing = 0.0, time.monotonic(), False
        self.last_upd = self.last_end = None  # Spotify'ın son konum bildirimi
        self.tl_stale = False                 # konum/süre hâlâ önceki şarkıya mı ait
        self.track_since = time.monotonic()

        # söz durumu
        self.lines, self.times = [], []
        self.estimated = False
        self.message = "Spotify bekleniyor…"
        self.layout_dirty = True
        self.heights, self.centers, self.act = [], [], []
        self.scroll = 0.0
        self.idx = -1
        self.msg_alpha = 1.0

        self.drag_off = None
        self.resizing = None
        self.hover = False
        self.last_tick = time.monotonic()

        self.fetcher = LyricsFetcher()
        self.fetcher.done.connect(self.on_lyrics)
        self.syncer = AutoSync(self)
        self.syncer.found.connect(self.on_autosync)
        self.watcher = MediaWatcher()
        self.watcher.state.connect(self.on_state)
        self.watcher.start()

        self.anim = QTimer(self, timeout=self.tick)
        self.anim.start(16)
        self.top_timer = QTimer(self, timeout=self.keep_on_top)
        self.top_timer.start(800)
        self.color_timer = QTimer(self, timeout=self.update_smart_color)
        self.color_timer.start(1000)

        self.tray = QSystemTrayIcon(make_icon(), self)
        self.tray.setToolTip("Spotify Şarkı Sözleri")
        self.tray_menu = QMenu()
        self.tray_menu.aboutToShow.connect(lambda: self.build_menu(self.tray_menu))
        self.tray.setContextMenu(self.tray_menu)
        self.tray.activated.connect(self.on_tray)
        self.tray.show()

        self.hotkey = HotkeyThread()
        self.hotkey.pressed.connect(self.on_hotkey)
        self.hotkey.failed.connect(lambda k: self.notify(
            f"Ctrl+Alt+{k} kısayolu başka bir program tarafından kullanılıyor; aynı işi sağ tık menüsünden yapabilirsin."))
        self.hotkey.start()

        # tam ekran oyunları otomatik algılama
        self.auto_fs = self.cfg.value("auto_fullscreen", "true") == "true"
        self.last_target = None      # en son öndeki (bu pencere ve masaüstü dışındaki) pencere
        self.fs_notified = set()     # aynı oyun için bildirimi tekrar tekrar gösterme
        self.fs_fail = {}            # dönüştürülemeyen pencereler için deneme sayısı
        self.fs_busy = False
        self.fs_msg.connect(self.on_fs_msg)
        self.fs_timer = QTimer(self, timeout=self.check_fullscreen)
        self.fs_timer.start(1500)

        self.apply_lock(self.locked, save=False)

    # ---------------------------------------------------------------- zaman
    def now_pos(self):
        return self.clk_base + ((time.monotonic() - self.clk_mono) if self.clk_playing else 0.0)

    def set_clock(self, pos, playing, at=None):
        """`at`: konumun ölçüldüğü an (time.monotonic); verilmezse şimdi."""
        self.clk_base, self.clk_mono, self.clk_playing = pos, at or time.monotonic(), playing

    def fetch_current(self):
        if not self.pending_fetch or self.pending_fetch[0] != self.track_key:
            self.pending_fetch = None
            return
        if self.tl_stale and time.monotonic() - self.track_since < 3:
            self.fetch_timer.start()  # yeni şarkının süresi henüz gelmedi; yanlış süreyle söz arama
            return
        self.fetcher.fetch(*self.pending_fetch, self.duration)
        self.pending_fetch = None

    def timeline_is_old(self, st):
        """Şarkı değiştiğinde Spotify önce adı, konumu ise bazen daha sonra bildirir. Gelen konum hâlâ
        önceki şarkıya mı ait? (zaman damgası da süre de değişmemişse evet)"""
        return (self.last_upd is not None and st.get("upd") == self.last_upd and st["end"] == self.last_end
                and st["est"] > 2)

    def on_state(self, st):
        if not st.get("ok"):
            if self.track_key is not None or not self.lines:
                self.track_key = None
                self.title = self.artist = ""
                self.set_lines([], [])
            if st.get("hidden"):
                # Spotify çalıyor ama Windows'a şarkı bilgisini göndermiyor
                self.message = ("Spotify çalıyor ama şarkı bilgisini paylaşmıyor.\nSpotify → Ayarlar → Görüntüle → "
                                "\"Medya tuşlarını kullanırken masaüstü yerleşimini göster\" seçeneğini aç.")
                self.peek = True  # bu uyarı görünsün diye gizlenme
            else:
                self.message = "Spotify'da bir şarkı çal"
            self.clk_playing = False
            return
        key = st["title"] + "\x1f" + st["artist"]
        upd, at = st.get("upd"), st.get("mono")
        new_timeline = upd is None or upd != self.last_upd
        if key != self.track_key:
            self.tl_stale = self.timeline_is_old(st)
            self.track_since = time.monotonic()
            self.duration = 0.0 if self.tl_stale else st["end"]
            self.track_key = key
            self.title, self.artist = st["title"], st["artist"]
            # konum eski şarkıdan kalmaysa yeni şarkı şimdi başladı say; gerçek konum gelince düzelir
            self.set_clock(0.0 if self.tl_stale else st["est"], st["playing"], at)
            self.set_lines([], [])
            self.res = self.cand = None
            self.offset = self.offset_shown = 0.0
            self.offset_src = ""
            self.version_warn = False
            self.no_lyrics_peek = False
            self.syncer.reset()
            if not st["artist"] or not st["title"]:
                self.message = "Reklam / bilinmeyen parça"
                self.no_lyrics = "reklam / bilinmeyen parça"
            else:
                self.message = "Sözler yükleniyor…"
                self.pending_fetch = (key, st["title"], st["artist"], st["album"])
                self.fetch_timer.start()  # şarkı 0.7 sn değişmeden kalırsa aranır
        else:
            if st["playing"] != self.clk_playing:
                # duraklat/devam: konum bildirimi gecikebilir, kendi saatimizi dondur/sürdür
                self.set_clock(self.now_pos(), st["playing"])
            if new_timeline:
                self.tl_stale = False
                self.duration = st["end"]
                if self.cand:
                    d = dur_diff(self.cand, self.duration)
                    self.version_warn = d is not None and d > MATCH_TOL
                # Her yeni bildirimde (~4,5 sn'de bir) saat Spotify'a eşitlenir. Küçük fark yumuşakça,
                # büyük fark (ileri/geri sarma, şarkı başı) hemen kapatılır.
                target = st["est"] if st["valid"] or not st["playing"] else st["pos"]
                now = time.monotonic()
                err = target + ((now - (at or now)) if st["playing"] else 0.0) - self.now_pos()
                self.set_clock(self.now_pos() + (err if abs(err) > 0.15 else err * 0.5), st["playing"])
        self.last_upd, self.last_end = upd, st["end"]

    def on_lyrics(self, key, res):
        if key != self.track_key:
            return
        if res.get("error"):
            self.message = "Sözlere ulaşılamadı (internet?) – tekrar denenecek"
            self.no_lyrics = "sözlere ulaşılamadı, tekrar denenecek"
            QTimer.singleShot(15000, lambda k=key: self.retry(k))
            return
        if not res.get("candidates"):
            self.message = "Bu şarkı için söz bulunamadı"
            self.no_lyrics = "söz bulunamadı"
            return
        if not res.get("user") and not res.get("choice") and self.duration:
            made_for = res.get("for_dur")
            if made_for and abs(made_for - self.duration) > MATCH_TOL:
                return self.refetch()  # başka bir süre için aranmış
            res["candidates"] = rank_candidates(res["candidates"], self.duration, self.title)
        self.res = res
        self.apply_candidate()

    def apply_candidate(self):
        """Seçili söz sürümünü ekrana koyar ve o sürüm için kayıtlı senkron ayarını yükler."""
        cands = self.res["candidates"]
        c = cands[self.res.get("choice", 0) % len(cands)]
        self.cand = c
        d = dur_diff(c, self.duration)
        self.version_warn = d is not None and d > MATCH_TOL
        self.load_offset()
        if c.get("synced"):
            data = [(t, x) for t, x in c["synced"]]
            lines, times = [], []
            if data and data[0][0] > 4:
                lines.append(GAP)
                times.append(0.0)
            for t, x in data:
                lines.append(x if x else GAP)
                times.append(t)
            self.estimated = False
            self.set_lines(lines, times)
        elif c.get("plain"):
            src = list(c["plain"])
            while src and not src[-1]:
                src.pop()
            dur = self.duration or 200
            a, b = dur * 0.08, dur * 0.92
            n = max(1, len(src))
            self.estimated = True
            self.set_lines([l if l else GAP for l in src], [a + (b - a) * i / n for i in range(len(src))])
        else:
            self.set_lines([], [])
            self.message = "♪  Enstrümantal  ♪"
            self.no_lyrics = "♪ enstrümantal"
        self.syncer.reset()

    def on_autosync(self, gen, value):
        if gen != self.syncer.gen or self.offset_src == "manual":
            return
        if self.offset_src != "auto" or abs(value - self.offset) > 0.1:  # önemsiz farkta sözleri oynatma
            self.set_offset(value, "auto")

    def set_autosync(self, on):
        self.autosync_on = on
        self.save("autosync", "true" if on else "false")

    def cycle_version(self):
        if not self.res or len(self.res["candidates"]) < 2:
            return
        self.res["choice"] = (self.res.get("choice", 0) + 1) % len(self.res["candidates"])
        self.res["user"] = True
        save_cache(self.track_key, self.res)
        self.apply_candidate()

    # ---------------------------------------------------------------- şarkıya özel senkron
    def offset_key(self):
        cid = self.cand.get("id") if self.cand else None
        return "offsets/" + key_hash(f"{self.track_key}|{cid}")

    def load_offset(self):
        raw = str(self.cfg.value(self.offset_key(), "") or "")
        src, _, val = raw.partition(":")
        # Önceki sürümlerin otomatik kayıtları ("auto", "auto2", "auto3") yanlış olabilir; yok sayılır ve yeniden bulunur.
        src = {"auto4": "auto", "auto3": "-", "auto2": "-", "auto": "-"}.get(src, src)
        if src == "-":
            val = ""
        try:
            self.offset, self.offset_src = float(val), src
        except ValueError:
            self.offset, self.offset_src = 0.0, ""
        self.offset_shown = self.offset

    def set_offset(self, v, src="manual"):
        """Bu şarkının senkron ayarını değiştirir. Elle yapılan ayar otomatik senkronu bu şarkı için kapatır;
        sıfırlamak otomatik senkrona yeniden izin verir."""
        if not self.track_key:
            return
        v = round(max(-15.0, min(15.0, v)), 2)
        self.offset = v
        if src == "manual" and v == 0:
            self.offset_src = ""
            self.cfg.remove(self.offset_key())
            self.syncer.reset()
        else:
            self.offset_src = src
            self.cfg.setValue(self.offset_key(), f"{'auto4' if src == 'auto' else src}:{v}")

    def retry(self, key):
        if key == self.track_key and not self.lines:
            if os.path.exists(cache_path(key)):
                os.remove(cache_path(key))
            t, a = key.split("\x1f")
            self.fetcher.fetch(key, t, a, "", self.duration)

    def set_lines(self, lines, times):
        self.lines, self.times = lines, times
        self.no_lyrics = ""
        self.act = [0.0] * len(lines)
        self.idx = -1
        self.scroll = 0.0
        self.layout_dirty = True

    # ---------------------------------------------------------------- yerleşim
    def lyric_font(self):
        f = QFont("Segoe UI")
        f.setPixelSize(self.font_px)
        f.setWeight(QFont.Bold)
        return f

    def text_flags(self):
        return Qt.TextWordWrap | (Qt.AlignHCenter if self.align_center else Qt.AlignLeft) | Qt.AlignVCenter

    def relayout(self):
        fm = QFontMetricsF(self.lyric_font())
        tw = self.width() - 2 * self.PAD
        spacing = self.font_px * 0.55
        self.heights, self.centers = [], []
        y = 0.0
        for ln in self.lines:
            if ln == GAP:
                h = fm.height()
            else:
                h = fm.boundingRect(QRectF(0, 0, tw, 1e6), self.text_flags(), ln).height()
            self.heights.append(h)
            self.centers.append(y + h / 2)
            y += h + spacing
        self.layout_dirty = False

    # ---------------------------------------------------------------- animasyon
    def tick(self):
        now = time.monotonic()
        dt = min(0.1, now - self.last_tick)
        self.last_tick = now
        if self.layout_dirty:
            self.relayout()
        self.offset_shown += (self.offset - self.offset_shown) * (1 - math.exp(-dt * 4))
        if self.lines:
            t = self.now_pos() + self.offset_shown
            self.idx = bisect.bisect_right(self.times, t) - 1
            target = self.centers[max(self.idx, 0)]
            k = 1 - math.exp(-dt * 8.5)
            self.scroll += (target - self.scroll) * k
            ka = 1 - math.exp(-dt * 10)
            for i in range(len(self.act)):
                self.act[i] += ((1.0 if i == self.idx else 0.0) - self.act[i]) * ka
        if self.color_shown != self.color_target:
            self.color_shown = mix(self.color_shown, self.color_target, 1 - math.exp(-dt * 6))
            if all(abs(a - b) <= 2 for a, b in zip(self.color_shown.getRgb(), self.color_target.getRgb())):
                self.color_shown = QColor(self.color_target)
        self.update_visibility(now, dt)
        # Yalnızca ekranda bir şey değiştiyse yeniden çiz. Sabit dururken çizim yapılmaz;
        # bu, işlemci kullanımını ve oyunlardaki etkisini büyük ölçüde azaltır.
        sig = self.frame_signature(now)
        changed = sig != self._last_sig
        if changed and self.isVisible():
            self._last_sig = sig
            self.update()
            self._last_change = now
        # Zamanlayıcı hızı duruma göre: animasyon varken 60 fps, sabitken 20, gizliyken 5 kez/sn.
        # Sabitken bile bir sonraki satır geçişi en geç 50 ms gecikmeyle yakalanır.
        if not self.isVisible():
            interval = 200
        elif now - getattr(self, "_last_change", 0) < 0.6:
            interval = 16
        else:
            interval = 50
        if self.anim.interval() != interval:
            self.anim.setInterval(interval)

    def frame_signature(self, now):
        """Ekranda görünen her şeyin kabaca özeti; değişmediyse çizime gerek yok."""
        gap_anim = 0
        if self.lines and 0 <= self.idx < len(self.lines) and self.lines[self.idx] == GAP and self.clk_playing:
            gap_anim = int(now * 30)  # müzik arası noktaları: ~30 fps yeter
        act_sum = round(sum(self.act), 3) if self.act else 0
        return (round(self.scroll, 1), self.idx, act_sum, round(self.offset_shown, 3), gap_anim,
                self.title, self.artist, self.clk_playing, self.message, self.estimated, self.version_warn,
                self.offset_src, self.theme, round(self.bg_opacity, 3), self.font_px, self.align_center,
                self.show_header, self.hover, self.locked, self.width(), self.height(), len(self.lines),
                round(self.fade, 2), self.layout_dirty, self.text_color, self.color_shown.rgb(),
                round(self.compact_k, 2), self.no_lyrics)

    # ---------------------------------------------------------------- yazı rengi
    def background_color(self):
        """Yazının arkasında görünen renk; şu an bilinemiyorsa None."""
        theme_bg = THEMES[self.theme]["bg"]
        if theme_bg and self.bg_opacity >= 0.9:
            return QColor(theme_bg)  # arka plan zaten neredeyse opak, ekrana bakmaya gerek yok
        if not self.isVisible() or self.hover or self.fade < 1.0:
            return None  # fare üzerindeyken beliren koyu çerçeve ölçümü yanıltır
        fg = user32.GetForegroundWindow()
        if fg and has_anticheat(window_exe(fg)):
            return QColor(theme_bg or "#121212")  # hile korumalı oyun öndeyken ekran hiç okunmaz
        part = None
        if self.compact_k > 0:
            c = self.compact_layout()[2]
            part = (c.left() / self.width(), 0, c.right() / self.width(), min(1.0, c.height() / self.height()))
        return screen_color_under(int(self.winId()), part=part)

    def update_smart_color(self, force=False):
        if self.text_color != "smart":
            return
        try:
            bg = self.background_color()
        except Exception:
            return
        if bg is None:
            return
        if not force and self.sampled_bg is not None and \
                max(abs(a - b) for a, b in zip(bg.getRgb(), self.sampled_bg.getRgb())) < 14:
            return  # arka plan neredeyse aynı: rengi kıpırdatma
        self.sampled_bg = bg
        self.color_target = opposite_color(bg, self.color_target)

    def text_colors(self):
        """(söylenen, geçmiş, gelecek, gölge) renkleri."""
        th = THEMES[self.theme]
        if self.text_color == "theme":
            act, past, fut = rgba(th["active"]), rgba(th["past"]), rgba(th["future"])
        else:
            act = QColor(self.color_shown) if self.text_color == "smart" else QColor(self.text_color)
            past, fut = QColor(act), QColor(act)
            past.setAlphaF(0.68)
            fut.setAlphaF(0.45)
        # koyu yazıya açık, açık yazıya koyu gölge
        return act, past, fut, QColor("white") if luminance(act) < 0.18 else QColor("black")

    def set_text_color(self, value):
        self.text_color = value
        self.save("text_color", value)
        self.sampled_bg = None
        self.update_smart_color(force=True)

    def pick_text_color(self):
        start = self.text_colors()[0]
        c = QColorDialog.getColor(start, None, "Yazı rengi seç")
        if c.isValid():
            self.set_text_color(c.name())

    # ---------------------------------------------------------------- otomatik gizlenme
    def update_visibility(self, now, dt):
        """Müzik çalmıyorsa (ve ayar açıksa) birkaç saniye sonra yavaşça kaybolur, müzik başlayınca geri gelir."""
        if self.clk_playing:
            self.last_playing = now
            self.peek = False
        idle = now - self.last_playing > self.HIDE_AFTER
        want = not self.user_hidden and (not self.auto_hide or not idle or self.peek
                                         or self.drag_off is not None or self.resizing)
        loading = self.track_key is not None and not self.lines and not self.no_lyrics
        if self.no_lyrics_mode == "hide" and not self.no_lyrics_peek:
            # sözler aranırken önceki durum korunur; pencere bir görünüp bir kaybolmasın
            if self.no_lyrics or (loading and not self.isVisible()):
                want = False
        if not loading:
            self.compact = bool(self.no_lyrics) and self.no_lyrics_mode != "box"
        target_k = 1.0 if self.compact else 0.0
        self.compact_k += (target_k - self.compact_k) * (1 - math.exp(-dt * 9))
        if abs(target_k - self.compact_k) < 0.01:
            self.compact_k = target_k
        target = 1.0 if want else 0.0
        if want and not self.isVisible():
            self.fade = 0.0
            self.show()
            self.keep_on_top()
        self.fade += (target - self.fade) * (1 - math.exp(-dt * 6))
        if abs(target - self.fade) < 0.01:
            self.fade = target
        if not want and self.fade == 0.0 and self.isVisible():
            self.hide()

    def keep_on_top(self):
        if self.isVisible():
            try:
                force_topmost(int(self.winId()))
            except Exception:
                pass

    # ---------------------------------------------------------------- çizim
    def compact_layout(self):
        """Söz yokken gösterilen ince satırın yazısı, yazı tipi ve dikdörtgeni. Pencerenin gerçek boyutu
        değişmez; yalnızca üst kısmındaki bu satır çizilir, kalanı saydam ve tıklanabilir değildir."""
        f = QFont("Segoe UI")
        f.setPixelSize(max(12, int(self.font_px * 0.5)))
        f.setWeight(QFont.DemiBold)
        fm = QFontMetricsF(f)
        icon = "▶" if self.clk_playing else "❚❚"
        name = "  •  ".join(x for x in (self.title, self.artist) if x)
        txt = f"{icon}  {name}  —  {self.no_lyrics or 'sözler aranıyor…'}"
        txt = fm.elidedText(txt, Qt.ElideRight, self.width() - 36)
        w, h = min(self.width(), fm.horizontalAdvance(txt) + 36), fm.height() + 14
        x = (self.width() - w) / 2 if self.align_center else 0.0
        return txt, f, QRectF(x, 0, w, h)

    def paintEvent(self, _):
        p = QPainter(self)
        p.setRenderHint(QPainter.Antialiasing)
        p.setRenderHint(QPainter.TextAntialiasing)
        p.setOpacity(self.fade)
        W, H = self.width(), self.height()
        th = THEMES[self.theme]
        c_act, c_past, c_fut, c_shadow = self.text_colors()
        path = QPainterPath()
        frame = QRectF(0, 0, W, H)
        if self.compact_k > 0:
            c_txt, c_font, c_rect = self.compact_layout()
            k = self.compact_k
            frame = QRectF(c_rect.x() * k, 0, W + (c_rect.width() - W) * k, H + (c_rect.height() - H) * k)
        radius = min(18.0, frame.height() / 2)
        path.addRoundedRect(frame.adjusted(0.5, 0.5, -0.5, -0.5), radius, radius)
        transparent = th["bg"] is None or self.bg_opacity < 0.02
        if th["bg"] is not None:
            bg = QColor(th["bg"])
            bg.setAlphaF(self.bg_opacity)
            p.fillPath(path, bg)
        if not self.locked:
            if transparent:
                # Windows tamamen saydam pikselleri tıklanamaz sayar. Göze görünmeyen (1/255) bir dolgu,
                # saydamlık %0'dayken de pencerenin taşınabilmesini ve boyutlandırılabilmesini sağlar.
                p.fillPath(path, QColor(0, 0, 0, 1))
                if self.hover:
                    # fare üzerindeyken pencerenin sınırları görünsün
                    p.fillPath(path, QColor(0, 0, 0, 90))
            if self.hover:
                # kenarlık + sağ alt köşedeki boyutlandırma tutamağı yalnızca fare üzerindeyken
                p.setPen(QColor(255, 255, 255, 90))
                p.drawPath(path)
            if self.hover and self.compact_k == 0:
                g = self.GRIP + 6
                grip = QPainterPath()
                grip.moveTo(W, H - g)
                grip.lineTo(W, H - 18)
                grip.quadTo(W, H, W - 18, H)
                grip.lineTo(W - g, H)
                grip.closeSubpath()
                p.fillPath(grip, QColor(255, 255, 255, 60))
                p.setPen(QColor(255, 255, 255, 200))
                for d in (7, 12, 17):
                    p.drawLine(W - d, H - 5, W - 5, H - d)
        p.setClipPath(path)

        if self.compact_k > 0.5:
            p.setFont(c_font)
            for dy, c, alpha in ((1, c_shadow, 0.6 if transparent else 0.2), (0, c_act, 0.8)):
                c = QColor(c)
                c.setAlphaF(alpha)
                p.setPen(c)
                p.drawText(c_rect.adjusted(18, dy, -14, dy), Qt.AlignLeft | Qt.AlignVCenter, c_txt)
            return

        top = 8.0
        if self.show_header and self.title:
            hf = QFont("Segoe UI")
            hf.setPixelSize(max(11, int(self.font_px * 0.42)))
            hf.setWeight(QFont.DemiBold)
            p.setFont(hf)
            fm = QFontMetricsF(hf)
            icon = "▶" if self.clk_playing else "❚❚"
            txt = f"{icon}  {self.title}  •  {self.artist}"
            if self.estimated and self.lines:
                txt += "   (zamanlama tahmini)"
            elif self.version_warn and self.lines and self.offset_src != "auto":
                txt += "   ⚠ farklı sürüm, kayabilir"
            txt = fm.elidedText(txt, Qt.ElideRight, W - 2 * self.PAD)
            c = QColor(c_act)
            c.setAlphaF(0.6)
            p.setPen(c)
            hr = QRectF(self.PAD, 10, W - 2 * self.PAD, fm.height())
            p.drawText(hr, (Qt.AlignHCenter if self.align_center else Qt.AlignLeft) | Qt.AlignVCenter, txt)
            top = 10 + fm.height() + 4

        if not self.lines:
            f = self.lyric_font()
            f.setPixelSize(max(14, int(self.font_px * 0.75)))
            p.setFont(f)
            p.setPen(c_past)
            p.drawText(QRectF(self.PAD, top, W - 2 * self.PAD, H - top - 8),
                       Qt.AlignCenter | Qt.TextWordWrap, self.message)
            return

        if self.layout_dirty or len(self.heights) != len(self.lines):
            self.relayout()  # sözler tam bu arada geldiyse yerleşimi hemen hesapla
        font = self.lyric_font()
        p.setFont(font)
        area_h = H - top
        cy = top + area_h * 0.42
        tw = W - 2 * self.PAD
        shadow_strength = 0.75 if transparent else 0.25
        flags = self.text_flags()
        now_t = self.now_pos() + self.offset_shown

        for i, ln in enumerate(self.lines):
            h = self.heights[i]
            y = cy + (self.centers[i] - self.scroll)
            if y + h < top - 10 or y - h > H + 10:
                continue
            a = self.act[i]
            base = c_past if (self.idx >= 0 and i < self.idx) else c_fut
            col = mix(base, c_act, a)
            dist = abs(y - cy) / max(1.0, area_h * 0.62)
            fade = 1 - smoothstep(0.5, 1.0, dist)
            if y < top + h * 0.3:
                fade *= smoothstep(top - h * 0.4, top + h * 0.3, y)
            if fade <= 0.01:
                continue
            col.setAlphaF(col.alphaF() * fade)
            s = 0.9 + 0.1 * a
            ax = W / 2 if self.align_center else self.PAD
            p.save()
            p.translate(ax, y)
            p.scale(s, s)
            rect = QRectF(-tw / 2 if self.align_center else 0, -h / 2, tw, h)
            if ln == GAP:
                self.draw_gap(p, rect, col, i, now_t, a)
            else:
                sh = QColor(c_shadow)
                sh.setAlphaF(min(1.0, col.alphaF() * shadow_strength))
                p.setPen(sh)
                p.drawText(rect.translated(0, 2), flags, ln)
                p.setPen(col)
                p.drawText(rect, flags, ln)
            p.restore()

    def draw_gap(self, p, rect, col, i, now_t, a):
        r = self.font_px * 0.17
        n = 3
        gapw = r * 3.2
        total = gapw * (n - 1)
        x0 = rect.center().x() - total / 2 if self.align_center else rect.left() + r
        cy = rect.center().y()
        if i == self.idx and i + 1 < len(self.times):
            dur = max(0.5, self.times[i + 1] - self.times[i])
            prog = max(0.0, min(1.0, (now_t - self.times[i]) / dur))
        else:
            prog = 0.0
        breathe = 1 + 0.12 * a * math.sin(time.monotonic() * 4.0)
        p.setPen(Qt.NoPen)
        for k in range(n):
            lit = max(0.0, min(1.0, prog * n - k))
            c = QColor(col)
            c.setAlphaF(col.alphaF() * (0.35 + 0.65 * lit) if a > 0.05 else col.alphaF() * 0.6)
            p.setBrush(c)
            rr = r * breathe
            p.drawEllipse(QRectF(x0 + k * gapw - rr, cy - rr, rr * 2, rr * 2))

    # ---------------------------------------------------------------- fare
    def in_grip(self, pos):
        if self.compact_k > 0:
            return False
        g = self.GRIP + 6  # çizilen tutamakla aynı boyut
        return pos.x() > self.width() - g and pos.y() > self.height() - g

    def mousePressEvent(self, e):
        if e.button() == Qt.LeftButton:
            if self.in_grip(e.position().toPoint()):
                self.resizing = (e.globalPosition().toPoint(), self.size())
            else:
                self.drag_off = e.globalPosition().toPoint() - self.frameGeometry().topLeft()

    def mouseMoveEvent(self, e):
        gp = e.globalPosition().toPoint()
        if self.resizing:
            start, size = self.resizing
            d = gp - start
            self.resize(max(self.minimumWidth(), size.width() + d.x()), max(self.minimumHeight(), size.height() + d.y()))
            self.layout_dirty = True
        elif self.drag_off is not None:
            self.move(gp - self.drag_off)
        else:
            self.setCursor(Qt.SizeFDiagCursor if self.in_grip(e.position().toPoint()) else Qt.SizeAllCursor)

    def mouseReleaseEvent(self, e):
        if self.drag_off is not None or self.resizing:
            self.drag_off = None
            self.resizing = None
            self.save_geometry()

    def enterEvent(self, e):
        self.hover = True

    def leaveEvent(self, e):
        self.hover = False

    def resizeEvent(self, e):
        self.layout_dirty = True

    def wheelEvent(self, e):
        d = 1 if e.angleDelta().y() > 0 else -1
        if e.modifiers() & Qt.ControlModifier:
            self.set_font(self.font_px + d * 2)
        elif e.modifiers() & Qt.ShiftModifier:
            self.set_opacity(self.bg_opacity + d * 0.05)

    def contextMenuEvent(self, e):
        m = QMenu(self)
        self.build_menu(m)
        m.exec(e.globalPos())

    def on_tray(self, reason):
        if reason == QSystemTrayIcon.Trigger:
            self.toggle_visible()

    # ---------------------------------------------------------------- ayarlar
    def save(self, k, v):
        self.cfg.setValue(k, v)

    def save_geometry(self):
        g = self.geometry()
        self.save("geometry", [g.x(), g.y(), g.width(), g.height()])

    def set_font(self, px):
        self.font_px = max(12, min(96, px))
        self.save("font_px", self.font_px)
        self.layout_dirty = True

    def set_opacity(self, v):
        self.bg_opacity = max(0.0, min(1.0, v))
        self.save("bg_opacity", self.bg_opacity)

    def apply_lock(self, on, save=True):
        self.locked = on
        if save:
            self.save("locked", "true" if on else "false")
        vis = self.isVisible() or not save
        self.setWindowFlag(Qt.WindowTransparentForInput, on)
        if vis:
            self.show()
            self.keep_on_top()

    def notify(self, text):
        self.tray.showMessage("Spotify Şarkı Sözleri", text, QSystemTrayIcon.Information, 5000)

    # ---------------------------------------------------------------- tam ekran oyunlar
    def borderless_foreground(self):
        """Ctrl+Alt+F: öndeki pencereyi kenarlıksız tam ekran yapar / geri alır."""
        hwnd = user32.GetForegroundWindow()
        if not hwnd or hwnd == int(self.winId()):
            return
        self.run_borderless(hwnd)

    def borderless_last(self):
        """Menüden: en son kullanılan pencereyi kenarlıksız tam ekran yapar / geri alır."""
        if self.last_target and user32.IsWindow(self.last_target):
            self.run_borderless(self.last_target)

    def run_borderless(self, hwnd, note=""):
        """Dönüştürme birkaç saniye sürebildiği için arka planda yapılır; animasyon donmaz."""
        if self.fs_busy:
            return
        self.fs_busy = True
        title = _win_text(hwnd, user32.GetWindowTextW) or "Pencere"

        def work():
            try:
                msg = toggle_borderless(hwnd)
            except Exception as e:
                msg = f"İşlem yapılamadı: {e}"
            finally:
                self.fs_busy = False
            if note and msg.startswith("Kenarlıksız"):
                msg = note
            self.fs_msg.emit(f"{title}: {msg}")

        threading.Thread(target=work, daemon=True).start()

    def on_fs_msg(self, text):
        self.notify(text)
        self.keep_on_top()

    def set_auto_fs(self, on):
        self.auto_fs = on
        self.save("auto_fullscreen", "true" if on else "false")

    def check_fullscreen(self):
        """Öndeki pencere sözleri gizleyen "özel tam ekran" modundaysa:
          - hile korumalı oyunlara dokunmaz, ne yapılacağını bir kez söyler,
          - Minecraft (Java) gibi güvenle çevrilebilen oyunları kenarlıksız tam ekrana alır,
          - diğer oyunlar için Ctrl+Alt+F'yi ya da oyunun kendi ayarını önerir."""
        hwnd = user32.GetForegroundWindow()
        if not hwnd or self.fs_busy or hwnd == int(self.winId()):
            return
        if _win_text(hwnd, user32.GetClassNameW) in SHELL_CLASSES:
            return
        if _win_text(hwnd, user32.GetWindowTextW):
            self.last_target = hwnd
        if hwnd in _borderless_saved:
            ex = user32.GetWindowLongPtrW(hwnd, GWL_EXSTYLE)
            if ex & WS_EX_TOPMOST:
                _borderless_saved.pop(hwnd)  # oyun kendi tam ekranına geri döndü (ör. F11)
            else:
                return
        if not self.auto_fs or not self.isVisible() or not covers_monitor(hwnd):
            return
        if not (is_exclusive_fullscreen(hwnd) or d3d_fullscreen_running()):
            return
        exe = window_exe(hwnd)
        name = os.path.basename(exe) or _win_text(hwnd, user32.GetWindowTextW)
        title = _win_text(hwnd, user32.GetWindowTextW) or name
        if has_anticheat(exe):
            if name not in self.fs_notified:
                self.fs_notified.add(name)
                self.notify(f"{title}: hile korumalı oyun, otomatik olarak dokunulmadı. Sözlerin görünmesi için "
                            "oyunun görüntü ayarından 'Pencereli tam ekran' ya da 'Kenarlıksız' modunu seç.")
            return
        if is_java_game(hwnd) and self.fs_fail.get(hwnd, 0) < 2:
            self.fs_fail[hwnd] = self.fs_fail.get(hwnd, 0) + 1
            self.run_borderless(hwnd, note="sözler görünsün diye kenarlıksız tam ekrana alındı. "
                                           "Geri almak için Ctrl+Alt+F.")
            return
        if name not in self.fs_notified:
            self.fs_notified.add(name)
            self.notify(f"{title} özel tam ekranda, sözler üstünde görünmeyebilir. Oyun öndeyken Ctrl+Alt+F'ye bas "
                        "ya da oyunun görüntü ayarından 'Kenarlıksız / Pencereli tam ekran' modunu seç.")

    def on_hotkey(self, key):
        if key == "F":
            self.borderless_foreground()
        elif key == "L":
            self.toggle_visible()

    def toggle_visible(self):
        """Gizle / Göster (menü, tepsi simgesi, Ctrl+Alt+L). Müzik yokken Göster denirse,
        otomatik gizlenme müzik başlayana kadar beklemeye alınır."""
        if self.isVisible() and self.fade > 0.5:
            self.user_hidden = True
            self.peek = False
        else:
            self.user_hidden = False
            self.peek = True
            self.no_lyrics_peek = True
        self.update_visibility(time.monotonic(), 0.0)

    def set_no_lyrics_mode(self, mode):
        self.no_lyrics_mode = mode
        self.no_lyrics_peek = False
        self.save("no_lyrics_mode", mode)

    def set_auto_hide(self, on):
        self.auto_hide = on
        self.save("auto_hide", "true" if on else "false")

    def on_some_screen(self):
        """Pencerenin en az %30'u bağlı ekranlardan birinin içinde mi?"""
        g = self.frameGeometry()
        area = max(1, g.width() * g.height())
        for s in QGuiApplication.screens():
            r = s.availableGeometry().intersected(g)
            if r.width() > 0 and r.height() > 0 and r.width() * r.height() >= area * 0.3:
                return True
        return False

    def center_window(self):
        scr = self.screen().availableGeometry()
        self.move(scr.x() + (scr.width() - self.width()) // 2, scr.y() + (scr.height() - self.height()) // 2)
        self.save_geometry()

    def build_menu(self, m):
        m.clear()
        head = QAction(f"♪ {self.title} – {self.artist}" if self.title else "Spotify Şarkı Sözleri", m)
        head.setEnabled(False)
        m.addAction(head)
        m.addSeparator()

        shown = self.isVisible() and self.fade > 0.5
        m.addAction(("Gizle" if shown else "Göster") + "  (Ctrl+Alt+L)", self.toggle_visible)
        ah = m.addAction("Müzik çalmazken gizle")
        ah.setCheckable(True)
        ah.setChecked(self.auto_hide)
        ah.toggled.connect(self.set_auto_hide)
        nm = m.addMenu("Söz yokken")
        ng = QActionGroup(nm)
        for mode, label in NO_LYRICS_MODES.items():
            a = nm.addAction(label, lambda v=mode: self.set_no_lyrics_mode(v))
            a.setCheckable(True)
            a.setChecked(mode == self.no_lyrics_mode)
            ng.addAction(a)
        lock = m.addAction("Kilitle (tıklamalar arkaya geçsin)")
        lock.setCheckable(True)
        lock.setChecked(self.locked)
        lock.toggled.connect(self.apply_lock)
        m.addSeparator()

        fs = m.addMenu(f"Yazı boyutu ({self.font_px}px)")
        fs.addAction("Büyüt  (Ctrl + tekerlek)", lambda: self.set_font(self.font_px + 4))
        fs.addAction("Küçült", lambda: self.set_font(self.font_px - 4))
        for v in (20, 26, 32, 40, 52, 64):
            fs.addAction(f"{v}px", lambda v=v: self.set_font(v))

        tm = m.addMenu("Tema")
        g = QActionGroup(tm)
        for name in THEMES:
            a = tm.addAction(name, lambda n=name: (setattr(self, "theme", n), self.save("theme", n)))
            a.setCheckable(True)
            a.setChecked(name == self.theme)
            g.addAction(a)

        cm = m.addMenu("Yazı rengi")
        cg = QActionGroup(cm)

        def color_item(label, value, icon_color=None):
            a = cm.addAction(label, lambda v=value: self.set_text_color(v))
            a.setCheckable(True)
            a.setChecked(self.text_color == value)
            if icon_color:
                pm = QPixmap(16, 16)
                pm.fill(QColor(icon_color))
                a.setIcon(QIcon(pm))
            cg.addAction(a)

        color_item("Akıllı (arka planın zıttı)", "smart")
        color_item("Temanın kendi rengi", "theme")
        cm.addSeparator()
        for name, hexv in TEXT_COLORS.items():
            color_item(name, hexv, hexv)
        cm.addSeparator()
        if self.text_color not in ("smart", "theme") and self.text_color not in TEXT_COLORS.values():
            color_item(f"Özel ({self.text_color})", self.text_color, self.text_color)
        cm.addAction("Başka renk seç…", self.pick_text_color)

        om = m.addMenu(f"Arka plan saydamlığı (%{int(round(self.bg_opacity * 100))})")
        for v in (0, 25, 50, 65, 78, 90, 100):
            om.addAction(f"%{v}" + ("  (sadece yazı)" if v == 0 else ""), lambda v=v: self.set_opacity(v / 100))

        al = m.addAction("Ortalı yazı")
        al.setCheckable(True)
        al.setChecked(self.align_center)
        al.toggled.connect(lambda on: (setattr(self, "align_center", on),
                                       self.save("align_center", "true" if on else "false"),
                                       setattr(self, "layout_dirty", True)))
        hd = m.addAction("Şarkı adını göster")
        hd.setCheckable(True)
        hd.setChecked(self.show_header)
        hd.toggled.connect(lambda on: (setattr(self, "show_header", on),
                                       self.save("show_header", "true" if on else "false")))

        m.addSeparator()
        how = {"auto": "otomatik", "manual": "elle"}.get(self.offset_src, "ayar yok")
        sm = m.addMenu(f"Bu şarkının senkronu ({self.offset:+.1f} sn, {how})")
        sm.setEnabled(bool(self.track_key and self.lines))
        sm.addAction("Sözler geride kalıyor → 0.3 sn öne al", lambda: self.set_offset(self.offset + 0.3))
        sm.addAction("Sözler önde gidiyor → 0.3 sn geri al", lambda: self.set_offset(self.offset - 0.3))
        sm.addAction("Sıfırla (otomatik senkron yeniden denesin)", lambda: self.set_offset(0.0))
        asy = m.addAction("Farklı sürüm sözleri otomatik senkronla (sesi dinleyerek)")
        asy.setCheckable(True)
        asy.setChecked(self.autosync_on)
        asy.toggled.connect(self.set_autosync)
        if self.autosync_on:
            st = "elle ayarlandı" if self.offset_src == "manual" else self.syncer.state
            if self.offset_src == "auto" and self.syncer.settled is None:
                st = f"oturdu ({self.offset:+.1f} sn)"
            m.addAction(f"      durum: {st}").setEnabled(False)
        n = len(self.res["candidates"]) if self.res else 0
        i = (self.res.get("choice", 0) % n + 1) if n else 0
        va = m.addAction(f"Başka söz sürümü dene ({i}/{n})" if n else "Başka söz sürümü dene")
        va.setEnabled(n > 1)
        va.triggered.connect(self.cycle_version)

        m.addSeparator()
        fm_ = m.addMenu("Tam ekran oyunlar")
        afs = fm_.addAction("Otomatik algıla ve sözleri görünür yap")
        afs.setCheckable(True)
        afs.setChecked(self.auto_fs)
        afs.toggled.connect(self.set_auto_fs)
        fm_.addSeparator()
        tgt = self.last_target if self.last_target and user32.IsWindow(self.last_target) else None
        if tgt:
            t = _win_text(tgt, user32.GetWindowTextW)
            t = t if len(t) <= 40 else t[:38] + "…"
            verb = "Eski haline döndür" if tgt in _borderless_saved else "Kenarlıksız tam ekran yap"
            fm_.addAction(f"{verb}: {t}", self.borderless_last)
        else:
            fm_.addAction("Kenarlıksız tam ekran yap: (önce oyunu aç)").setEnabled(False)
        fm_.addAction("Kısayol: oyun öndeyken Ctrl+Alt+F").setEnabled(False)
        m.addSeparator()
        m.addAction("Ekranın ortasına getir", self.center_window)
        m.addAction("Bu şarkının sözlerini yeniden ara", self.refetch)
        au = m.addAction("Windows açılışında başlat")
        au.setCheckable(True)
        au.setChecked(autostart_enabled())
        au.toggled.connect(set_autostart)
        m.addSeparator()
        m.addAction("Çıkış", self.quit)

    def refetch(self):
        if self.track_key:
            if os.path.exists(cache_path(self.track_key)):
                os.remove(cache_path(self.track_key))
            self.res = self.cand = None
            self.set_lines([], [])
            self.message = "Sözler yükleniyor…"
            self.fetcher.fetch(self.track_key, self.title, self.artist, "", self.duration)

    def quit(self):
        self.save_geometry()
        self.watcher.requestInterruption()
        self.watcher.wait(1500)
        self.syncer.stop()
        self.hotkey.stop()
        for hwnd in list(_borderless_saved):
            toggle_borderless(hwnd)  # çıkarken oyun pencerelerini eski haline getir
        self.tray.hide()
        QApplication.quit()


def main():
    app = QApplication(sys.argv)
    app.setQuitOnLastWindowClosed(False)
    app.setWindowIcon(make_icon())
    lock = QLockFile(os.path.join(QDir.tempPath(), APP_NAME + ".lock"))
    if not lock.tryLock(100):
        return  # zaten çalışıyor
    w = LyricsOverlay()
    w.show()
    w.keep_on_top()
    sys.exit(app.exec())


if __name__ == "__main__":
    main()
