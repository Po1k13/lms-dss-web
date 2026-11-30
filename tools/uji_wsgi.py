#!/usr/bin/env python3
"""Memuat berkas WSGI hasil pemasangan lalu meminta halaman masuk: `uji_wsgi.py <berkas> <host>`."""

import io
import runpy
import sys


def minta(aplikasi, host: str, jalur: str) -> tuple[str, bytes]:
    status = []
    environ = {
        "REQUEST_METHOD": "GET",
        "PATH_INFO": jalur,
        "QUERY_STRING": "",
        "SERVER_NAME": host,
        "SERVER_PORT": "443",
        "HTTP_HOST": host,
        "wsgi.url_scheme": "https",
        "wsgi.input": io.BytesIO(),
        "wsgi.errors": sys.stderr,
    }
    isi = b"".join(aplikasi(environ, lambda s, h, e=None: status.append(s)))
    return status[0], isi


def main(berkas: str, host: str) -> int:
    aplikasi = runpy.run_path(berkas)["application"]
    status, isi = minta(aplikasi, host, "/akun/masuk/")
    print("halaman masuk:", status, len(isi), "byte")
    return 0 if status.startswith("200") and b"Kata sandi diberikan oleh tim" in isi else 1


if __name__ == "__main__":
    sys.exit(main(sys.argv[1], sys.argv[2]))
