import plistlib
from pathlib import Path

KATALOG_PROJEKTU = Path(__file__).resolve().parents[1]
KATALOG_DANYCH = KATALOG_PROJEKTU / "var"


def main():
    KATALOG_DANYCH.mkdir(exist_ok=True)
    sciezka = KATALOG_DANYCH / "pl.kolekcjoner.scan.plist"
    harmonogram = {
        "Label": "pl.kolekcjoner.scan",
        "ProgramArguments": [
            str(KATALOG_PROJEKTU / ".venv/bin/python"),
            str(KATALOG_PROJEKTU / "manage.py"),
            "scan_products",
        ],
        "WorkingDirectory": str(KATALOG_PROJEKTU),
        "EnvironmentVariables": {"COLLECTOR_DEMO": "0", "PYTHONUNBUFFERED": "1"},
        "StartCalendarInterval": [{"Minute": minuta} for minuta in (0, 15, 30, 45)],
        "StandardOutPath": str(KATALOG_DANYCH / "scan.log"),
        "StandardErrorPath": str(KATALOG_DANYCH / "scan-errors.log"),
    }
    with sciezka.open("wb") as plik:
        plistlib.dump(harmonogram, plik)
    print(f"Zapisano: {sciezka}")
    print("Harmonogram nie został zainstalowany. Instrukcja znajduje się w README.md.")


if __name__ == "__main__":
    main()
