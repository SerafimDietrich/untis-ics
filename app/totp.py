import base64
import hashlib
import hmac
import struct
import time


def totp(secret_b32, at_time=None, digits=6, period=30, digest=hashlib.sha1):
    normalized = secret_b32.strip().upper().replace(" ", "")
    normalized += "=" * (-len(normalized) % 8)
    key = base64.b32decode(normalized, casefold=True)
    if at_time is None:
        at_time = time.time()
    counter = int(at_time) // period
    mac = hmac.new(key, struct.pack(">Q", counter), digest).digest()
    offset = mac[-1] & 0x0F
    binary = struct.unpack(">I", mac[offset:offset + 4])[0] & 0x7FFFFFFF
    return str(binary % (10 ** digits)).zfill(digits)
