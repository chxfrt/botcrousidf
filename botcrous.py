
import os
import requests
import subprocess
from datetime import datetime, timezone

TOKEN = os.getenv("TOKEN")
CHAT_ID = os.getenv("CHAT_ID")

API_URL = "https://trouverunlogement.lescrous.fr/api/fr/search/42"
SEEN_FILE = "seen.txt"

# True pour tester Telegram, False en fonctionnement normal
TEST_TELEGRAM = True


def log(msg):
    print(f"[{datetime.now(timezone.utc)}] {msg}", flush=True)


def load_seen():
    try:
        with open(SEEN_FILE, "r", encoding="utf-8") as f:
            return set(f.read().splitlines())
    except FileNotFoundError:
        return set()


def save_seen(seen):
    with open(SEEN_FILE, "w", encoding="utf-8") as f:
        for item in sorted(seen):
            f.write(item + "\n")


def send_telegram(message):
    url = f"https://api.telegram.org/bot{TOKEN}/sendMessage"

    try:
        r = requests.post(
            url,
            data={
                "chat_id": CHAT_ID,
                "text": message
            },
            timeout=30
        )

        if r.status_code == 200 and r.json().get("ok"):
            log("Notification Telegram envoyee")
            return True

        log(f"Erreur Telegram : HTTP {r.status_code}")
        return False

    except requests.RequestException:
        log("Erreur de connexion Telegram")
        return False


def get_logements():
    headers = {
        "Content-Type": "application/json",
        "User-Agent": "Mozilla/5.0"
    }

    payload = {
        "idTool": 42,
        "need_aggregation": True,
        "page": 1,
        "pageSize": 24,
        "location": [
            {"lon": 1.4462445, "lat": 49.241431},
            {"lon": 3.5592208, "lat": 48.1201456}
        ],
        "precision": 4,
        "price": {"max": 10000000},
        "area": {"min": 0},
        "adaptedPmr": False,
        "toolMechanism": "flow"
    }

    logements = {}

    for page in range(1, 101):
        payload["page"] = page

        r = requests.post(
            API_URL,
            json=payload,
            headers=headers,
            timeout=30
        )

        r.raise_for_status()

        data = r.json()

        if "items" not in data.get("results", {}):
            raise RuntimeError("Format API CROUS inattendu")

        items = data["results"]["items"]

        log(f"Page {page} : {len(items)} logements")

        if not items:
            break

        previous_count = len(logements)

        for logement in items:
            if logement.get("id") is not None:
                logements[str(logement["id"])] = logement

        if len(items) < 24:
            break

        if len(logements) == previous_count:
            raise RuntimeError("Pagination CROUS repetitive")

    else:
        raise RuntimeError("Limite de pagination atteinte")

    return logements


def push_seen():
    subprocess.run(
        ["git", "config", "user.email", "bot@github.com"],
        check=True
    )

    subprocess.run(
        ["git", "config", "user.name", "github-bot"],
        check=True
    )

    subprocess.run(["git", "add", SEEN_FILE], check=True)

    result = subprocess.run(
        ["git", "diff", "--cached", "--quiet"]
    )

    if result.returncode == 0:
        log("Aucune modification de seen.txt")
        return

    subprocess.run(
        ["git", "commit", "-m", "update seen"],
        check=True
    )

    subprocess.run(["git", "push"], check=True)

    log("Sauvegarde GitHub reussie")


def check_crous():
    log("Debut de la recherche CROUS")

    logements = get_logements()

    log(f"Nombre total de logements : {len(logements)}")

    seen = load_seen()
    nouveaux = 0
    envoyes = 0
    erreurs = 0

    for logement_id, logement in logements.items():

        if logement_id in seen:
            continue

        nouveaux += 1

        message = (
            "🏠 NOUVEAU LOGEMENT CROUS\n"
            "📍 Île-de-France\n\n"
            "🔗 https://trouverunlogement.lescrous.fr/"
        )

        if send_telegram(message):
            seen.add(logement_id)
            envoyes += 1
        else:
            erreurs += 1

    save_seen(seen)
    push_seen()

    log(f"Nouveaux logements : {nouveaux}")
    log(f"Notifications envoyees : {envoyes}")
    log(f"Erreurs Telegram : {erreurs}")
    log("Recherche terminee")

    if erreurs:
        raise RuntimeError("Certaines notifications ont echoue")


if __name__ == "__main__":

    if not TOKEN or not CHAT_ID:
        raise RuntimeError("TOKEN ou CHAT_ID manquant")

    if TEST_TELEGRAM:
        if not send_telegram(
            "✅ TEST BOT CROUS\n"
            "Ton bot Telegram fonctionne correctement."
        ):
            raise RuntimeError("Test Telegram echoue")

    check_crous()
