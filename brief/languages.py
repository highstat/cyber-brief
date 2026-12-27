"""Exact-source translations expire automatically whenever a feed changes."""

import json
import re
import subprocess
import sys
from pathlib import Path

LANGS = {
    "en": "English",
    "ru": "Русский",
    "es": "Español",
    "fr": "Français",
    "de": "Deutsch",
    "pt": "Português",
}
ROOT = Path(__file__).resolve().parent
REVIEWED = json.loads((ROOT / "translations.json").read_text(encoding="utf-8"))

# Rows follow LANGS. Dates use a numeric form in the item lists.
COPY = {
    "review": [
        "The security review",
        "Обзор безопасности",
        "Revista de seguridad",
        "Revue de sécurité",
        "Sicherheitsbericht",
        "Revista de segurança",
    ],
    "new": [
        "New CVEs",
        "Новые CVE",
        "Nuevos CVE",
        "Nouveaux CVE",
        "Neue CVEs",
        "Novos CVEs",
    ],
    "kev": [
        "Exploited in the wild",
        "Известные случаи атак",
        "Vulnerabilidades explotadas",
        "Failles exploitées",
        "Aktiv ausgenutzte Lücken",
        "Falhas exploradas",
    ],
    "short": ["Exploits", "Атаки", "Ataques", "Attaques", "Angriffe", "Ataques"],
    "news": [
        "Security news",
        "Новости безопасности",
        "Noticias de seguridad",
        "Actualités de la sécurité",
        "Sicherheitsmeldungen",
        "Notícias de segurança",
    ],
    "press": ["News", "Новости", "Noticias", "Actualités", "Nachrichten", "Notícias"],
    "sources": ["Source notes", "Источники", "Fuentes", "Sources", "Quellen", "Fontes"],
    "added": ["Added", "Внесено", "Fecha", "Ajout", "Eintrag", "Inclusão"],
    "count": [
        "New records in 24 hours",
        "Новые записи за сутки",
        "Registros nuevos en 24 horas",
        "Nouvelles fiches en 24 h",
        "Neue Einträge in 24 Stunden",
        "Novos registros em 24 horas",
    ],
    "none": [
        "No new entries.",
        "Новых записей нет.",
        "Sin novedades.",
        "Aucune nouveauté.",
        "Keine neuen Einträge.",
        "Sem novidades.",
    ],
    "fallback": [
        "See the full record at NVD.",
        "Подробности есть в карточке NVD.",
        "Consulte la ficha en NVD.",
        "Consultez la fiche NVD.",
        "Details im NVD-Eintrag.",
        "Consulte o registro da NVD.",
    ],
    "advice": [
        "Compare your installed version with the affected releases in the vendor’s advisory.",
        "Сверьте установленную версию со списком уязвимых версий в бюллетене разработчика.",
        "Compare su versión con las versiones afectadas del aviso del proveedor.",
        "Comparez votre version à la liste publiée par l’éditeur.",
        "Vergleichen Sie Ihre Version mit den betroffenen Versionen im Herstellerhinweis.",
        "Compare sua versão com a lista de versões afetadas publicada pelo fornecedor.",
    ],
    "nvd": [
        "Up to four reports from the past 24 hours. We skip rejected records and CVEs already listed by CISA.",
        "До четырёх записей за сутки. Исключаем отклонённые записи и CVE из каталога CISA.",
        "Hasta cuatro informes de las últimas 24 horas. Excluimos registros rechazados y CVE que ya figuran en CISA.",
        "Jusqu’à quatre fiches des dernières 24 h. Les fiches rejetées ou déjà répertoriées par la CISA sont exclues.",
        "Bis zu vier Meldungen der letzten 24 Stunden. Abgelehnte und bereits von CISA gelistete Einträge entfallen.",
        "Até quatro registros das últimas 24 horas. Excluímos registros rejeitados e CVEs já listados pela CISA.",
    ],
    "cisa": [
        "CISA has evidence of attacks. Dates refer to catalog entries. The first attack may have happened earlier.",
        "CISA подтвердила атаки. Рядом с каждой уязвимостью указана дата её добавления в каталог. Сами атаки могли начаться раньше.",
        "CISA confirmó ataques. La fecha indica el alta en el catálogo. El primer ataque pudo ocurrir antes.",
        "La CISA a confirmé des attaques. La date est celle de l’ajout au catalogue. La première attaque peut être antérieure.",
        "CISA hat Angriffe bestätigt. Das Datum bezieht sich auf den Katalogeintrag. Der erste Angriff kann länger zurückliegen.",
        "A CISA confirmou ataques. A data indica a inclusão no catálogo. O primeiro ataque pode ter ocorrido antes.",
    ],
    "records": [
        "CVSS measures severity. Tap a CVE to open its record. The page number returns to the list.",
        "Оценка CVSS отражает тяжесть уязвимости. Нажмите на CVE, чтобы открыть описание, или на номер страницы, чтобы вернуться к списку.",
        "CVSS indica la gravedad. Pulse el CVE para ver su ficha o el número de página para volver a la lista.",
        "Le CVSS indique la gravité. Touchez le CVE pour ouvrir sa fiche ou le numéro de page pour revenir à la liste.",
        "CVSS zeigt den Schweregrad. Die CVE-Nummer öffnet den Eintrag, die Seitenzahl zurück zur Liste.",
        "O CVSS indica a gravidade. Toque no CVE para abrir o registro ou no número da página para voltar à lista.",
    ],
    "rss": [
        "Headlines from the past week, newest first. Tap a title to read the original. All times are UTC.",
        "Новости за неделю, свежие сверху. Нажмите на заголовок, чтобы прочитать оригинал. Время указано по UTC.",
        "Titulares de la semana, los más recientes primero. Pulse un título para leer el original. Horas en UTC.",
        "Actualités de la semaine, les plus récentes en tête. Touchez un titre pour lire l’original. Heures en UTC.",
        "Nachrichten der Woche, neueste zuerst. Der Titel öffnet den Originalartikel. Alle Zeiten in UTC.",
        "Notícias da semana, as mais recentes primeiro. Toque no título para ler o original. Horários em UTC.",
    ],
}
MONTHS = [
    "January February March April May June July August September October November December",
    "января февраля марта апреля мая июня июля августа сентября октября ноября декабря",
    "enero febrero marzo abril mayo junio julio agosto septiembre octubre noviembre diciembre",
    "janvier février mars avril mai juin juillet août septembre octobre novembre décembre",
    "Januar Februar März April Mai Juni Juli August September Oktober November Dezember",
    "janeiro fevereiro março abril maio junho julho agosto setembro outubro novembro dezembro",
]
DAYS = [
    "Monday Tuesday Wednesday Thursday Friday Saturday Sunday",
    "Понедельник Вторник Среда Четверг Пятница Суббота Воскресенье",
    "Lunes Martes Miércoles Jueves Viernes Sábado Domingo",
    "Lundi Mardi Mercredi Jeudi Vendredi Samedi Dimanche",
    "Montag Dienstag Mittwoch Donnerstag Freitag Samstag Sonntag",
    "Segunda-feira Terça-feira Quarta-feira Quinta-feira Sexta-feira Sábado Domingo",
]


def local_date(dt, lang):
    i = list(LANGS).index(lang)
    day = DAYS[i].split()[dt.weekday()]
    month = MONTHS[i].split()[dt.month - 1]
    sep = " de " if lang in ("es", "pt") else " "
    return f"{day}{'' if lang == 'fr' else ','} {dt.day}{'.' if lang == 'de' else ''}{sep}{month}{sep}{dt.year}"


def translate(issue, command=None):
    strings = [n["title"] for n in issue["news"]]
    for r in issue["new"] + issue["known"]:
        strings.extend(
            (r.get("subtitle"), r["summary"], r.get("solution") or r.get("check"))
        )
    source = list(dict.fromkeys(s for s in strings if s))
    result = {s: dict(REVIEWED.get(s, {})) for s in source}
    pending = {
        lang: [s for s in source if lang not in result[s]]
        for lang in LANGS
        if lang != "en"
    }
    pending = {k: v for k, v in pending.items() if v}
    if command and pending:
        try:
            run = subprocess.run(
                command,
                input=json.dumps(pending),
                text=True,
                encoding="utf-8",
                capture_output=True,
                timeout=100,
                check=True,
            )
            auto = json.loads(run.stdout)
            for lang, originals in pending.items():
                for s, t in zip(originals, auto[lang], strict=True):
                    # Never substitute a translation that altered a version or CVE number.
                    protected = re.findall(r"CVE-\d+-\d+|\d+(?:\.\d+)*", s)
                    if t.strip() and protected == re.findall(
                        r"CVE-\d+-\d+|\d+(?:\.\d+)*", t
                    ):
                        result[s][lang] = " ".join(t.split())
        except (
            OSError,
            subprocess.SubprocessError,
            ValueError,
            KeyError,
            TypeError,
            AttributeError,
        ) as exc:
            print(
                f"Offline translation unavailable. Using original excerpts. {exc}",
                file=sys.stderr,
            )
    return result
