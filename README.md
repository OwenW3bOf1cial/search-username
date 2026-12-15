<p align="center">
  <img src="assets/banner.svg" alt="search-username" width="100%">
</p>

# 🔎 search-username

Herramienta en Python para comprobar si un nombre de usuario existe en múltiples plataformas públicas. Útil en investigaciones **OSINT**.

## ⚙️ Instalación

```bash
git clone https://github.com/OwenW3bOf1cial/search-username.git
cd search-username
pip install -r requirements.txt
```

## 🚀 Uso

```bash
python search_username.py nombre_de_usuario
python search_username.py nombre_de_usuario -t 20 -o resultados.txt
```

| Opción | Descripción |
|---|---|
| `-s, --sites` | Archivo JSON con plataformas personalizado |
| `-t, --threads` | Número de hilos en paralelo (por defecto 10) |
| `-o, --output` | Guarda los resultados encontrados en un `.txt` |

## ➕ Añadir plataformas

Edita `sites.json` y agrega una entrada:

```json
"Plataforma": {"url": "https://ejemplo.com/{username}", "not_found_text": "Usuario no encontrado"}
```

`not_found_text` es opcional: sirve para sitios que devuelven código 200 aunque el perfil no exista.

## ⚠️ Limitaciones

- Algunas plataformas bloquean peticiones automáticas o exigen sesión, por lo que pueden dar falsos negativos.
- Un resultado positivo no confirma que la cuenta pertenezca a la persona que buscas: verifica manualmente.

## 📜 Aviso ético

Esta herramienta es solo para fines educativos y de investigación ética con información pública. No la uses para acosar, vigilar ni vulnerar la privacidad de nadie. El autor no se responsabiliza del mal uso.

## 📄 Licencia

MIT
