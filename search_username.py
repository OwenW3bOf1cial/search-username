#!/usr/bin/env python3
"""search-username: busca un nombre de usuario en múltiples plataformas públicas y APIs."""
import argparse
import json
import os
import re
import sys
from concurrent.futures import ThreadPoolExecutor, as_completed
from datetime import datetime, timezone
from pathlib import Path

import requests

VERSION = "2.0"
HEADERS = {"User-Agent": "Mozilla/5.0 (compatible; search-username/2.0)"}
TIMEOUT = 10
USERNAME_RE = re.compile(r"^[A-Za-z0-9_.\-]{1,40}$")

BANNER_SEARCH = r"""
███████╗███████╗ █████╗ ██████╗  ██████╗██╗  ██╗
██╔════╝██╔════╝██╔══██╗██╔══██╗██╔════╝██║  ██║
███████╗█████╗  ███████║██████╔╝██║     ███████║
╚════██║██╔══╝  ██╔══██║██╔══██╗██║     ██╔══██║
███████║███████╗██║  ██║██║  ██║╚██████╗██║  ██║
╚══════╝╚══════╝╚═╝  ╚═╝╚═╝  ╚═╝ ╚═════╝╚═╝  ╚═╝"""

BANNER_USERNAME = r"""
██╗   ██╗███████╗███████╗██████╗ ███╗   ██╗ █████╗ ███╗   ███╗███████╗
██║   ██║██╔════╝██╔════╝██╔══██╗████╗  ██║██╔══██╗████╗ ████║██╔════╝
██║   ██║███████╗█████╗  ██████╔╝██╔██╗ ██║███████║██╔████╔██║█████╗
██║   ██║╚════██║██╔══╝  ██╔══██╗██║╚██╗██║██╔══██║██║╚██╔╝██║██╔══╝
╚██████╔╝███████║███████╗██║  ██║██║ ╚████║██║  ██║██║ ╚═╝ ██║███████╗
 ╚═════╝ ╚══════╝╚══════╝╚═╝  ╚═╝╚═╝  ╚═══╝╚═╝  ╚═╝╚═╝     ╚═╝╚══════╝"""

if os.name == "nt":
    os.system("")  # habilita colores ANSI en la consola de Windows
try:
    sys.stdout.reconfigure(encoding="utf-8")
except Exception:
    pass

USE_COLOR = sys.stdout.isatty() and os.getenv("NO_COLOR") is None


def c(text, code):
    return f"\033[{code}m{text}\033[0m" if USE_COLOR else text


def print_banner():
    print(c(BANNER_SEARCH, "96"))
    print(c(BANNER_USERNAME, "92"))
    print(c(f"\n  v{VERSION} · OSINT username lookup · solo información pública\n", "90"))


# ---------------------------------------------------------------- utilidades
def fmt_date(value):
    """Convierte timestamps (s o ms) o textos ISO a AAAA-MM-DD."""
    try:
        if isinstance(value, (int, float)):
            if value > 1e11:
                value /= 1000
            return datetime.fromtimestamp(value, timezone.utc).strftime("%Y-%m-%d")
        return str(value)[:10] if value else None
    except Exception:
        return None


def clean(data):
    """Elimina campos vacíos."""
    return {k: v for k, v in data.items() if v not in (None, "", [], {})}


def get(url, **kwargs):
    headers = dict(HEADERS, **kwargs.pop("headers", {}))
    return requests.get(url, headers=headers, timeout=TIMEOUT, **kwargs)


# ------------------------------------------------------- fase 1: sitios web
def load_sites(path):
    with open(path, encoding="utf-8") as f:
        return json.load(f)


def check_site(name, site, username):
    url = site["url"].format(username=username)
    try:
        r = get(url, allow_redirects=True)
        found = r.status_code == 200
        not_found_text = site.get("not_found_text")
        if found and not_found_text and not_found_text.lower() in r.text.lower():
            found = False
        return name, url, found
    except requests.RequestException:
        return name, url, None


# ------------------------------------------------------ fase 2: APIs públicas
# Cada función devuelve un dict con datos del perfil, o None si no existe.
def api_github(u):
    extra = {"Accept": "application/vnd.github+json"}
    token = os.getenv("GITHUB_TOKEN")  # opcional: sube el límite de peticiones
    if token:
        extra["Authorization"] = f"Bearer {token}"
    r = get(f"https://api.github.com/users/{u}", headers=extra)
    if r.status_code == 404:
        return None
    r.raise_for_status()
    d = r.json()
    return clean({
        "url": d.get("html_url"), "nombre": d.get("name"), "bio": d.get("bio"),
        "ubicación": d.get("location"), "empresa": d.get("company"),
        "web": d.get("blog"), "twitter": d.get("twitter_username"),
        "repos": d.get("public_repos"), "seguidores": d.get("followers"),
        "creada": fmt_date(d.get("created_at")),
    })


def api_gitlab(u):
    r = get("https://gitlab.com/api/v4/users", params={"username": u})
    r.raise_for_status()
    users = r.json()
    if not users:
        return None
    d = users[0]
    return clean({"url": d.get("web_url"), "nombre": d.get("name"), "estado": d.get("state")})


def api_reddit(u):
    r = get(f"https://www.reddit.com/user/{u}/about.json")
    if r.status_code == 404:
        return None
    r.raise_for_status()
    d = r.json().get("data", {})
    return clean({
        "url": f"https://www.reddit.com/user/{u}", "karma": d.get("total_karma"),
        "creada": fmt_date(d.get("created_utc")),
        "suspendida": True if d.get("is_suspended") else None,
    })


def api_keybase(u):
    r = get("https://keybase.io/_/api/1.0/user/lookup.json",
            params={"usernames": u, "fields": "basics,profile,proofs_summary"})
    r.raise_for_status()
    them = r.json().get("them") or []
    if not them or them[0] is None:
        return None
    d = them[0]
    prof = d.get("profile") or {}
    proofs = [f"{p.get('proof_type')}:{p.get('nametag')}"
              for p in (d.get("proofs_summary") or {}).get("all", [])]
    return clean({
        "url": f"https://keybase.io/{u}", "nombre": prof.get("full_name"),
        "bio": prof.get("bio"), "ubicación": prof.get("location"),
        "cuentas_vinculadas": ", ".join(proofs),
    })


def api_hackernews(u):
    r = get(f"https://hacker-news.firebaseio.com/v0/user/{u}.json")
    r.raise_for_status()
    d = r.json()
    if not d:
        return None
    return clean({
        "url": f"https://news.ycombinator.com/user?id={u}", "karma": d.get("karma"),
        "creada": fmt_date(d.get("created")), "bio": d.get("about"),
    })


def api_devto(u):
    r = get("https://dev.to/api/users/by_username", params={"url": u})
    if r.status_code == 404:
        return None
    r.raise_for_status()
    d = r.json()
    return clean({
        "url": f"https://dev.to/{u}", "nombre": d.get("name"), "bio": d.get("summary"),
        "ubicación": d.get("location"), "creada": fmt_date(d.get("joined_at")),
        "github": d.get("github_username"), "twitter": d.get("twitter_username"),
    })


def api_lichess(u):
    r = get(f"https://lichess.org/api/user/{u}")
    if r.status_code == 404:
        return None
    r.raise_for_status()
    d = r.json()
    prof = d.get("profile") or {}
    return clean({
        "url": d.get("url"), "nombre": " ".join(filter(None, [prof.get("firstName"), prof.get("lastName")])),
        "país": prof.get("country"), "bio": prof.get("bio"),
        "creada": fmt_date(d.get("createdAt")),
    })


def api_chesscom(u):
    r = get(f"https://api.chess.com/pub/player/{u.lower()}")
    if r.status_code == 404:
        return None
    r.raise_for_status()
    d = r.json()
    return clean({
        "url": d.get("url"), "nombre": d.get("name"),
        "país": (d.get("country") or "").rsplit("/", 1)[-1],
        "seguidores": d.get("followers"), "creada": fmt_date(d.get("joined")),
    })


def api_codeforces(u):
    r = get("https://codeforces.com/api/user.info", params={"handles": u})
    if r.status_code == 400:
        return None
    r.raise_for_status()
    data = r.json()
    if data.get("status") != "OK":
        return None
    d = data["result"][0]
    return clean({
        "url": f"https://codeforces.com/profile/{u}", "país": d.get("country"),
        "ciudad": d.get("city"), "organización": d.get("organization"),
        "rating": d.get("rating"), "rango": d.get("rank"),
    })


APIS = {
    "GitHub": api_github, "GitLab": api_gitlab, "Reddit": api_reddit,
    "Keybase": api_keybase, "Hacker News": api_hackernews, "Dev.to": api_devto,
    "Lichess": api_lichess, "Chess.com": api_chesscom, "Codeforces": api_codeforces,
}


def run_api(name, func, username):
    try:
        return name, "found" if (data := func(username)) else "notfound", data
    except (requests.RequestException, ValueError, KeyError) as e:
        return name, "error", str(e)[:80]


# ------------------------------------------------------------------- main
def parse_args():
    p = argparse.ArgumentParser(description="Busca un nombre de usuario en sitios web y APIs públicas.")
    p.add_argument("username", nargs="?", help="Nombre de usuario (si lo omites, te lo pregunta)")
    p.add_argument("-s", "--sites", default=str(Path(__file__).with_name("sites.json")),
                   help="Archivo JSON con las plataformas")
    p.add_argument("-t", "--threads", type=int, default=10, help="Hilos en paralelo (def. 10)")
    p.add_argument("--no-api", action="store_true", help="Omitir la búsqueda profunda por APIs")
    p.add_argument("-o", "--output", help="Guardar resultados (.json o .txt)")
    return p.parse_args()


def save_results(path, results):
    if path.lower().endswith(".json"):
        Path(path).write_text(json.dumps(results, indent=2, ensure_ascii=False), encoding="utf-8")
    else:
        lines = [f"{s['sitio']}: {s['url']}" for s in results["sitios"]]
        for name, data in results["apis"].items():
            lines.append(f"{name} (API): " + "; ".join(f"{k}={v}" for k, v in data.items()))
        Path(path).write_text("\n".join(lines), encoding="utf-8")
    print(c(f"[*] Resultados guardados en {path}", "90"))


def main():
    args = parse_args()
    print_banner()

    username = (args.username or input(c("  Usuario a buscar > ", "93"))).strip().lstrip("@")
    if not USERNAME_RE.match(username):
        sys.exit(c("[!] Usuario no válido: usa solo letras, números, '.', '_' o '-' (máx. 40).", "91"))

    results = {"username": username, "sitios": [], "apis": {}}

    # Fase 1: sitios web
    sites = load_sites(args.sites)
    print(c(f"\n[*] Fase 1: comprobando '{username}' en {len(sites)} sitios...\n", "96"))
    with ThreadPoolExecutor(max_workers=args.threads) as ex:
        futures = [ex.submit(check_site, n, s, username) for n, s in sites.items()]
        for fut in as_completed(futures):
            name, url, found = fut.result()
            if found:
                print(c("[+]", "92"), f"{name}: {url}")
                results["sitios"].append({"sitio": name, "url": url})
            elif found is None:
                print(c("[!]", "93"), f"{name}: error de conexión", file=sys.stderr)

    # Fase 2: APIs
    if not args.no_api:
        print(c(f"\n[*] Fase 2: búsqueda profunda en {len(APIS)} APIs...\n", "96"))
        with ThreadPoolExecutor(max_workers=args.threads) as ex:
            futures = [ex.submit(run_api, n, f, username) for n, f in APIS.items()]
            for fut in as_completed(futures):
                name, status, data = fut.result()
                if status == "found":
                    print(c("[+]", "92"), c(f"{name} (API)", "1"))
                    for key, value in data.items():
                        print(f"      {key}: {value}")
                    results["apis"][name] = data
                elif status == "error":
                    print(c("[!]", "93"), f"{name} (API): {data}", file=sys.stderr)

    total = len(results["sitios"]) + len(results["apis"])
    print(c(f"\n[*] Listo: {len(results['sitios'])} sitios y {len(results['apis'])} perfiles de API "
            f"({total} resultados).", "96"))
    if args.output and total:
        save_results(args.output, results)


if __name__ == "__main__":
    try:
        main()
    except KeyboardInterrupt:
        sys.exit("\n[!] Cancelado por el usuario.")
