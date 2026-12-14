"""Unpack an XEX2 file (basic compression) to its flat memory image.

usage: xexunpack.py in.xex out.bin
Needs pycryptodome (pip install pycryptodome).
"""
import struct
import sys

from Crypto.Cipher import AES

KEYS = {'devkit': bytes(16)}  # development builds are encrypted with a key of all zeros


def unpack(path):
    data = open(path, 'rb').read()
    magic, flags, pe_off, _res, sec_off, nopt = struct.unpack('>4sIIIII', data[:24])
    assert magic == b'XEX2'
    opts = {}
    for i in range(nopt):
        key, val = struct.unpack('>II', data[24 + i * 8:32 + i * 8])
        opts[key] = val
    o = opts[0x3FF]
    size, enc, comp = struct.unpack('>IHH', data[o:o + 8])
    assert comp == 1, 'only basic compression is handled'
    blocks = [struct.unpack('>II', data[o + 8 + i * 8:o + 16 + i * 8])
              for i in range((size - 8) // 8)]
    file_key = data[sec_off + 0x150:sec_off + 0x160]
    body = data[pe_off:]
    body = body[:len(body) // 16 * 16]
    if not enc:
        return body_to_image(body, blocks), 'none'
    for name, key in KEYS.items():
        session = AES.new(key, AES.MODE_ECB).decrypt(file_key)
        plain = AES.new(session, AES.MODE_CBC, bytes(16)).decrypt(body[:64])
        if plain[:2] == b'MZ':
            plain = AES.new(session, AES.MODE_CBC, bytes(16)).decrypt(body)
            return body_to_image(plain, blocks), name
    raise SystemExit('no key gives an MZ header')


def body_to_image(body, blocks):
    out = bytearray()
    pos = 0
    for dsize, zsize in blocks:
        out += body[pos:pos + dsize]
        out += bytes(zsize)
        pos += dsize
    return bytes(out)


if __name__ == '__main__':
    img, key = unpack(sys.argv[1])
    open(sys.argv[2], 'wb').write(img)
    print(sys.argv[1], 'key', key, 'image bytes %#x' % len(img), img[:2])
