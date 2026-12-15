#!/usr/bin/env python3
"""search-username: comprueba si un nombre de usuario existe en varias plataformas públicas."""
import argparse
import json
import sys
from concurrent.futures import ThreadPoolExecutor, as_completed
from pathlib import Path

import requests

HEADERS = {"User-Agent": "Mozilla/5.0 (compatible; search-username/1.0)"}
TIMEOUT = 10


def load_sites(path):
    with open(path, encoding="utf-8") as f:
        return json.load(f)


def check_site(name, site, username):
    url = site["url"].format(username=username)
    try:
        r = requests.get(url, headers=HEADERS, timeout=TIMEOUT, allow_redirects=True)
        found = r.status_code == 200
        not_found_text = site.get("not_found_text")
        if found and not_found_text and not_found_text.lower() in r.text.lower():
            found = False
        return name, url, found
    except requests.RequestException:
        return name, url, None


def main():
    parser = argparse.ArgumentParser(description="Busca un nombre de usuario en varias plataformas.")
    parser.add_argument("username", help="Nombre de usuario a buscar")
    parser.add_argument("-s", "--sites", default=str(Path(__file__).with_name("sites.json")),
                        help="Archivo JSON con las plataformas")
    parser.add_argument("-t", "--threads", type=int, default=10, help="Hilos en paralelo")
    parser.add_argument("-o", "--output", help="Guardar resultados encontrados en un archivo .txt")
    args = parser.parse_args()

    sites = load_sites(args.sites)
    found_urls = []

    print(f"[*] Buscando '{args.username}' en {len(sites)} plataformas...\n")
    with ThreadPoolExecutor(max_workers=args.threads) as ex:
        futures = [ex.submit(check_site, n, s, args.username) for n, s in sites.items()]
        for fut in as_completed(futures):
            name, url, found = fut.result()
            if found:
                print(f"[+] {name}: {url}")
                found_urls.append(f"{name}: {url}")
            elif found is None:
                print(f"[!] {name}: error de conexión", file=sys.stderr)

    print(f"\n[*] Encontrado en {len(found_urls)} plataformas.")
    if args.output and found_urls:
        Path(args.output).write_text("\n".join(found_urls), encoding="utf-8")
        print(f"[*] Resultados guardados en {args.output}")


if __name__ == "__main__":
    main()
