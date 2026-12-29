"""Connection, login and request helpers for the Schneider SpaceLogic C-Bus Application Controller (5500AC / 5500NAC).

The controller's admin site (``/scada-main``) and the live-bus snapshot (``/apps/localbus.lp``) are plain HTTP.
Admin requests need a login (a TweetNaCl Curve25519 box, the same exchange the login page makes).

Rules built in:
  * The password comes from the caller or the ``CBUS_ADMIN_PASSWORD`` environment variable. It is never written anywhere.
  * A request that changes something fails if the controller reports an error. A ``{"success":true}`` reply is NOT proof that
    anything changed (several endpoints answer success and ignore the request), so the helpers that write also read back.
  * ``dry_run=True`` on the client makes every writing helper return what it would send and send nothing.

Admin requests follow one shape: ``/scada-main/<module>/<action>`` with a single form field ``data=<JSON>``.

VERSION: 0.1.0
"""
from __future__ import annotations

import base64
import http.cookiejar
import json
import os
import re
import urllib.error
import urllib.parse
import urllib.request
import uuid
from typing import Any, Dict, List, Optional, Tuple


class ControllerError(RuntimeError):
    """The controller refused a request, or a read-back did not match what was written."""


class LoginError(ControllerError):
    pass


class Controller:
    """One connection to a controller. ``Controller("192.0.2.10").login()`` then use the helper modules or ``post``."""

    def __init__(self, host: str, *, password: Optional[str] = None, username: str = "admin",
                 timeout: float = 60.0, dry_run: bool = False, opener: Any = None):
        self.host = host
        self.username = username
        self._password = password
        self.timeout = timeout
        self.dry_run = dry_run
        self._cj = http.cookiejar.CookieJar()
        self._opener = opener or urllib.request.build_opener(urllib.request.HTTPCookieProcessor(self._cj))
        self.logged_in = False
        self.sent: List[Tuple[str, str]] = []   # (path, summary) of every writing request attempted, for dry runs and audits

    # ---- login --------------------------------------------------------------------------------------------------------

    def login(self) -> "Controller":
        """Log in as the admin user. The password is taken from the constructor or CBUS_ADMIN_PASSWORD."""
        import nacl.public
        import nacl.utils

        pw = self._password if self._password is not None else os.environ.get("CBUS_ADMIN_PASSWORD")
        if not pw:
            raise LoginError("no password: pass password=... or set CBUS_ADMIN_PASSWORD")
        form_url = "http://%s/login?ref=%%2Fscada-main" % self.host
        html = self._open(form_url, headers={"User-Agent": "Mozilla/5.0"}).decode("utf-8", "ignore")
        m = re.search(r'name="srvpubkey" value="([^"]+)"', html)
        if not m:
            raise LoginError("no srvpubkey in the login form: is this a SpaceLogic C-Bus Application Controller?")
        ref = re.search(r'name="ref" value="([^"]+)"', html)
        server_pk = nacl.public.PublicKey(base64.b64decode(m.group(1)))
        sk = nacl.public.PrivateKey.generate()
        nonce = nacl.utils.random(24)
        msg = ("%s:%s" % (self.username, pw)).encode("utf-8")
        if len(msg) < 64:
            msg += b"\x00" * (64 - len(msg))
        enc = nacl.public.Box(sk, server_pk).encrypt(msg, nonce).ciphertext
        body = urllib.parse.urlencode({
            "nonce": base64.b64encode(nonce).decode(), "pubkey": base64.b64encode(sk.public_key.encode()).decode(),
            "encrypted": base64.b64encode(enc).decode(), "ref": ref.group(1) if ref else "/scada-main"}).encode()
        self._open("http://%s/login" % self.host, data=body, headers={
            "Content-Type": "application/x-www-form-urlencoded", "Referer": form_url,
            "Origin": "http://%s" % self.host, "User-Agent": "Mozilla/5.0"})
        cookies = {c.name: c.value for c in self._cj}
        if cookies.get("x-login") != "1" or "x-session" not in cookies:
            raise LoginError("login refused: check the user name and password")
        self.logged_in = True
        return self

    # ---- raw requests -------------------------------------------------------------------------------------------------

    def _open(self, url: str, data: Optional[bytes] = None, headers: Optional[Dict[str, str]] = None) -> bytes:
        req = urllib.request.Request(url, data=data, headers=headers or {})
        try:
            with self._opener.open(req, timeout=self.timeout) as r:
                return r.read()
        except urllib.error.HTTPError as e:
            raise ControllerError("HTTP %d from %s" % (e.code, url)) from None
        except urllib.error.URLError as e:
            raise ControllerError("cannot reach %s: %s" % (url, e.reason)) from None

    def _admin_headers(self, extra: Optional[Dict[str, str]] = None) -> Dict[str, str]:
        h = {"User-Agent": "Mozilla/5.0", "X-Requested-With": "XMLHttpRequest",
             "Origin": "http://%s" % self.host, "Referer": "http://%s/scada-main" % self.host}
        h.update(extra or {})
        return h

    def get(self, path: str) -> bytes:
        """GET an admin path (for example ``/scada-main/vis/export?id=3``)."""
        return self._open("http://%s%s" % (self.host, path), headers=self._admin_headers())

    def post_form(self, path: str, fields: Dict[str, str]) -> bytes:
        """POST url-encoded fields to an admin path."""
        return self._open("http://%s%s" % (self.host, path), data=urllib.parse.urlencode(fields).encode(),
                          headers=self._admin_headers({"Content-Type": "application/x-www-form-urlencoded"}))

    def post_data(self, path: str, data: Any) -> Any:
        """POST the admin convention ``data=<JSON>`` and return the decoded JSON reply."""
        raw = self.post_form(path, {"data": json.dumps(data, ensure_ascii=False)})
        return _json(raw, path)

    def post_multipart(self, path: str, fields: Dict[str, str], file_field: str, filename: str, content: bytes,
                       content_type: str) -> bytes:
        """POST multipart/form-data with one file (vis import, custom.js and custom.css upload)."""
        b = "----cbac" + uuid.uuid4().hex
        parts = [("--%s\r\nContent-Disposition: form-data; name=\"%s\"\r\n\r\n%s\r\n" % (b, k, v)).encode() for k, v in fields.items()]
        parts.append(("--%s\r\nContent-Disposition: form-data; name=\"%s\"; filename=\"%s\"\r\nContent-Type: %s\r\n\r\n"
                      % (b, file_field, filename, content_type)).encode())
        parts += [content + b"\r\n", ("--%s--\r\n" % b).encode()]
        return self._open("http://%s%s" % (self.host, path), data=b"".join(parts),
                          headers=self._admin_headers({"Content-Type": "multipart/form-data; boundary=" + b}))

    def listing(self, module: str, **extra: Any) -> List[Dict[str, Any]]:
        """Rows of ``/scada-main/<module>/main`` (scripting, trends, objects, cbustagmap ...)."""
        fields = {"page": "1", "start": "0", "limit": "2000"}
        fields.update({k: str(v) for k, v in extra.items()})
        r = _json(self.post_form("/scada-main/%s/main" % module, fields), module)
        return r.get("data", r) if isinstance(r, dict) else r

    # ---- live bus (no login needed) -----------------------------------------------------------------------------------

    def snapshot(self) -> Dict[str, Any]:
        """The live-bus snapshot: ``{"objects": [{id, datatype, datahex, updatetime}...], "storage": {...}}``. No login needed."""
        raw = self._open("http://%s/apps/localbus.lp" % self.host, data=b"", headers={"User-Agent": "curl/8.7.1"})
        return _json(raw, "localbus")

    # ---- write bookkeeping --------------------------------------------------------------------------------------------

    def _record(self, path: str, summary: str) -> bool:
        """Note a writing request. Returns True when the request should really be sent (False in dry-run mode)."""
        self.sent.append((path, summary))
        return not self.dry_run


def _json(raw: bytes, what: str) -> Any:
    try:
        return json.loads(raw.decode("utf-8"))
    except (ValueError, UnicodeDecodeError):
        raise ControllerError("%s: reply is not JSON: %r" % (what, raw[:120])) from None
