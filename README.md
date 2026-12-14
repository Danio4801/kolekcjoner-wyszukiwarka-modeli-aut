# kolekcjoner-wyszukiwarka-modeli-aut

**kolekcjoner-wyszukiwarka-modeli-aut** to projekt zaliczeniowy z przedmiotu Aplikacje
internetowe. Wykorzystuje technologie:

- **Python**: język, w którym napisana jest aplikacja.
- **Django**: framework webowy. Obsługuje adresy stron, widoki, szablony HTML,
  formularze, konta użytkowników i sesje.
- **SQLite**: baza danych zapisana w jednym pliku. Przechowuje konta, preferencje
  i produkty.
- **Requests**: biblioteka do zapytań HTTP. Pobiera strony katalogów ze sklepów.
- **BeautifulSoup**: biblioteka do analizy HTML. Wyciąga z pobranych stron nazwy,
  ceny, linki i zdjęcia produktów.
- **HTML, CSS i JavaScript**: wygląd i działanie strony w przeglądarce.

Celem strony jest pomoc kolekcjonerom miniaturowych modeli samochodów. Nowe modele
Hot Wheels i Bburago pojawiają się w sklepach internetowych bez zapowiedzi, a
limitowane serie szybko się wyprzedają. Użytkownik zakłada konto, wybiera producentów,
marki lub modele aut i sklepy, a strona zbiera pasujące oferty w jednym miejscu
i pokazuje, co nowego się pojawiło.

## Jak to działa

Strona łączy się bezpośrednio ze sklepami **Smyk** (Hot Wheels, Bburago) i **Krajen**
(Hot Wheels). Pobiera publiczne strony katalogów zapytaniami HTTP GET (biblioteka
Requests), a otrzymany HTML analizuje biblioteką BeautifulSoup. Z każdej karty produktu
odczytuje nazwę, cenę, link i miniaturkę. Skaner przechodzi kolejno przez strony
katalogu, robi krótkie przerwy między nimi, żeby nie obciążać sklepu i zapisuje katalog
dopiero po pobraniu go w całości. Przy błędzie zostają poprzednie dane.

Skan uruchamia się przyciskiem „Odśwież wyniki” (w tle, z poziomu strony internetowej,
gdy jest się zalogowanym użytkownikiem) albo poleceniem w terminalu (dotyczy
administratorów strony z dostępem do konsoli serwera). Na macOS można go też włączyć
automatycznie co 15 minut.

Strona pozwala na:

- przeglądanie ofert w czterech zakładkach: szukane modele, pozostałe modele oraz
  nowości w każdej z tych grup,
- zmianę preferencji w dowolnym momencie,
- przypomnienie loginu i reset hasła,
- powiadomienia e-mail w wersji demo (wiadomości zapisują się do plików).

## Baza danych i bezpieczeństwo

Aplikacja korzysta z wbudowanych zabezpieczeń Django i uzupełnia je o limit prób
logowania oraz automatyczne wylogowanie po bezczynności.

- **Baza danych:** SQLite, obsługiwana przez ORM Django. Login i e-mail są unikalne
  dzięki walidacji formularza i indeksom w bazie.
- **Hasła:** nie są przechowywane jawnie. Django zapisuje je jako skrót PBKDF2-SHA256.
  Hasło musi mieć min. 8 znaków, dużą literę, cyfrę i znak specjalny.
- **Logowanie:** po 5 nieudanych próbach logowanie na dany login z tego samego adresu
  IP jest blokowane na 5 minut.
- **Reset hasła:** jednorazowy link podpisany kluczem aplikacji, ważny godzinę. Po zmianie
  hasła link przestaje działać.
- **Formularze:** chronione tokenem CSRF.
- **Bezpieczeństwo sesji:** wylogowanie usuwa sesję po stronie serwera, więc stare
  ciasteczko przestaje działać. Prywatne strony nie są zapisywane w pamięci podręcznej
  przeglądarki. Po wylogowaniu i cofnięciu strzałką przeglądarka pobiera stronę od nowa
  i przekierowuje do logowania. Po godzinie bezczynności użytkownik jest automatycznie
  wylogowany. Ciasteczko sesji jest niedostępne dla JavaScriptu (HttpOnly) i wygasa
  po zamknięciu przeglądarki.

Projekt jest przygotowany do uruchomienia lokalnie. Przed wystawieniem strony
w internecie trzeba ustawić własny klucz `DJANGO_SECRET_KEY`, wyłączyć tryb DEBUG,
włączyć HTTPS i usunąć konto testowe.

## Zrzuty ekranu

### Strona główna

![Strona główna](docs/strona-glowna.png)

Strona startowa z przyciskami założenia konta i logowania.

### Jak to działa

![Jak to działa](docs/jak-to-dziala.png)

Krótka instrukcja w trzech krokach.

### Rejestracja

![Rejestracja](docs/rejestracja.png)

Login sprawdzany na bieżąco. E-mail tylko z domen icloud.com, outlook.com lub gmail.com.
Błędy wyświetlają się na czerwono pod polem.

### Logowanie

![Logowanie](docs/logowanie.png)

Pod polami linki „Nie pamiętam loginu” i „Nie pamiętam hasła”.

### Przypomnienie loginu

![Przypomnienie loginu](docs/przypomnij-login.png)

Po podaniu e-maila przypisanego do konta aplikacja wysyła przypomnienie loginu
(w wersji demo zapisuje wiadomość do pliku).

### Reset hasła

![Reset hasła](docs/reset-hasla.png)

Po podaniu e-maila aplikacja wysyła jednorazowy link do ustawienia nowego hasła
(w wersji demo zapisuje wiadomość do pliku).

### Preferencje

![Preferencje](docs/preferencje.png)

Wybór producentów, sklepów oraz marek i modeli aut. Obok data ostatniego sprawdzenia
każdego źródła.

### Produkty

![Produkty](docs/produkty.png)

Wybrane frazy, przycisk „Odśwież wyniki” i cztery zakładki z wynikami.

## Uruchomienie u siebie

```sh
python3 -m venv .venv
source .venv/bin/activate
pip install -r requirements.txt
python manage.py migrate
python manage.py runserver
```

Strona: http://127.0.0.1:8000/

![Konsola serwera](docs/konsola.png)

Gotowe konto testowe tworzy się automatycznie przy `migrate`. Ma już ustawione
preferencje (Smyk i Krajen, Hot Wheels i Bburago, frazy porsche i ferrari):

- login: `admin`
- hasło: `Admin123!`

Po zalogowaniu kliknij „Odśwież wyniki”, żeby pobrać produkty ze sklepów.
Pierwszy skan trwa około 2 minut.
