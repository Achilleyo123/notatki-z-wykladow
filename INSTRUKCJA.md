# Instrukcja obsługi

Instalacja i klucze: [README.md](README.md). Ta instrukcja zakłada, że aplikacja działa i klucz OpenAI jest zapisany.

## Spis treści

1. [Szybki start (5 kroków)](#1-szybki-start-5-kroków)
2. [Ekran aplikacji](#2-ekran-aplikacji)
3. [Transkrypcja](#3-transkrypcja)
4. [Asystent zajęć](#4-asystent-zajęć)
5. [Skróty klawiszowe](#5-skróty-klawiszowe)
6. [Przyciski „Pokaż:” (układ ekranu)](#6-przyciski-pokaż-układ-ekranu)
7. [Ustawienia](#7-ustawienia)
8. [Pliki na dysku](#8-pliki-na-dysku)
9. [Ograniczenia i dobre praktyki](#9-ograniczenia-i-dobre-praktyki)

## 1. Szybki start (5 kroków)

1. Uruchom `start.bat` i wybierz Chrome albo Edge.
2. Kliknij **+ Nowy** (albo **Nowy wykład**), wpisz nazwę, np. „OiAK lab 3”, i kliknij **Utwórz**.
3. W panelu asystenta rozwiń **Materiały**, wklej ścieżkę do folderu przedmiotu i kliknij **Zapisz i wczytaj materiały**. Ten krok jest opcjonalny, ale bez materiałów asystent odpowiada tylko z wiedzy ogólnej.
4. Wybierz **Źródło dźwięku**, kliknij **Rozpocznij transkrypcję**, wskaż kartę z wykładem i zaznacz **Udostępnij dźwięk karty**.
5. Gdy padnie pytanie, naciśnij **Alt+Shift**. Jeśli włączysz przełącznik *Podpowiedzi na bieżąco*, asystent będzie odpowiadał sam. Na koniec kliknij **Zakończ transkrypcję**.

## 2. Ekran aplikacji

### Nagłówek (górny pasek)

- **Etykieta klucza** (*Klucz zapisany* / *Brak klucza API*) pokazuje, czy klucz OpenAI jest zapisany. Bez niego transkrypcja nie ruszy.
- **⚙ Ustawienia** otwiera ustawienia. Ich opis jest w [rozdziale 7](#7-ustawienia).

### Lista wykładów (lewa kolumna)

- **+ Nowy** tworzy nowy wykład. Każdy wykład to osobna sesja z własną transkrypcją, podpowiedziami i folderami materiałów.
- Kliknięcie wykładu na liście otwiera go. Możesz przeglądać stare transkrypcje i podpowiedzi albo wznowić nagrywanie.
- Na dole kolumny jest przypomnienie, gdzie leżą pliki TXT (folder `data`).

### Widok wykładu

Po lewej jest **panel transkrypcji** (sterowanie i tekst na żywo), po prawej **panel asystenta zajęć**. Nad nimi znajduje się rząd przycisków **Pokaż:** ([rozdział 6](#6-przyciski-pokaż-układ-ekranu)).

W nagłówku wykładu widać datę, tytuł i stan (np. *Gotowy do transkrypcji*, *Transkrypcja zatrzymana — możesz ją wznowić*), a po prawej:

- **Pobierz TXT** pobiera czytelną transkrypcję ze znacznikami czasu;
- **Usuń sesję** usuwa wykład z komputera: transkrypcję, plik TXT i plik podpowiedzi. Aplikacja najpierw pyta o potwierdzenie. W trakcie nagrywania usuwanie jest zablokowane, więc najpierw zakończ transkrypcję.

## 3. Transkrypcja

### Źródło dźwięku

- **Karta / ekran komputera:** dźwięk z karty przeglądarki (Teams w przeglądarce, YouTube, platforma uczelni) albo z całego ekranu. To źródło jest potrzebne także do **zrzutów ekranu** dla asystenta.
- **Mikrofon:** dźwięk z mikrofonu, np. na zajęciach stacjonarnych. Połóż laptop blisko prowadzącego.

### Przyciski

- **Rozpocznij transkrypcję** (po przerwie **Wznów transkrypcję**). Dla źródła *Karta / ekran* przeglądarka pokaże okno wyboru:
  1. wybierz zakładkę **Karta** i kartę z wykładem;
  2. **zaznacz „Udostępnij dźwięk karty”**, bo bez tego nie będzie tekstu;
  3. kliknij **Udostępnij**.

  Przy wykładzie w osobnej aplikacji (np. Teams na pulpicie) wybierz **Cały ekran** i zaznacz udostępnianie dźwięku systemowego, jeśli przeglądarka je oferuje.
- **Zakończ transkrypcję** zatrzymuje nagrywanie i dopisuje ostatni fragment. Zawsze kończ tym przyciskiem. Zamknięcie karty może uciąć ostatnie zdanie.
- **Licznik czasu** (`00:00:00`) pokazuje, jak długo trwa nagrywanie.

### Co widać w trakcie

- **Transkrypcja na żywo:** szary tekst to fragment, który model jeszcze rozpoznaje. Gdy fragment się zakończy, trafia do listy poniżej ze znacznikiem czasu i od razu zapisuje się na dysku.
- **Automatyczna pauza po ciszy:** po ustawionym czasie ciszy (domyślnie 90 s) aplikacja rozłącza się z OpenAI i pokazuje pauzę. Gdy dźwięk wróci, wznawia się sama, w tym samym wykładzie.
- **Ostrzeżenie po 5 minutach bez dźwięku:** w stanie sesji i w tytule karty. W przerwie można je zignorować. Jeśli wykład trwa, zakończ transkrypcję i wznów ją, ponownie wybierając kartę.
- **Chwilowa utrata internetu:** aplikacja łączy się ponownie i dosyła do 90 s zaległego dźwięku.

### Wznawianie

Otwórz wykład z listy i kliknij **Wznów transkrypcję**. Nowy tekst dopisuje się do tego samego wykładu, a znaczniki czasu liczą się dalej. Tak samo zmieniasz kartę, której słuchasz: zakończ transkrypcję, potem wznów ją i wybierz nową kartę.

## 4. Asystent zajęć

Asystent czyta **końcówkę transkrypcji** (ostatnie 3–15 minut), **materiały przedmiotu** i ewentualnie **Twoje pytanie** lub **zrzut ekranu**. Odpowiada po polsku, w punktach. Zaznacza, co pochodzi spoza materiałów („wiedza ogólna”).

### 4.1. Materiały

Kliknij **Materiały: …**, żeby rozwinąć sekcję.

- **Folder przedmiotu:** cały przedmiot, np. `C:\Users\Ty\Studia\Semestr 3\Organizacja i architektura komputerów`. Ścieżkę skopiujesz z Eksploratora: kliknij pasek adresu i Ctrl+C.
- **Folder bieżących zajęć** (opcjonalnie): np. `…\Laboratorium 3`. Te pliki (instrukcja, Twój kod) trafiają do asystenta **w pierwszej kolejności**, a przyciski „Wyjaśnij moje rozwiązania” i „O co może dopytać prowadzący?” opierają się właśnie na nich.
- **Zapisz i wczytaj materiały:** zapamiętuje foldery przy tym wykładzie i podpowiada je przy następnym.
- Lista pod przyciskiem pokazuje każdy plik jako **wczytany** albo **pominięty**.

Czytane są pliki `.md`, `.txt`, `.asm`, `.c`, `.py`, `.java`, `.sql`, `.docx` i `.pptx` (tekst slajdów), także z podfolderów. PDF-y nie są czytane, więc zapisz ważne PDF-y jako `.txt` albo `.docx`. Foldery `Debug`, `bin`, `obj`, `.vs`, `Narzedzia` i podobne są pomijane. Limit to ok. 320 tys. znaków. Pliki Office z hasłem są pomijane.

### 4.2. Tryby (prawy górny róg panelu)

- **Szybko (krócej)** (domyślny): krótka odpowiedź do powiedzenia od razu. Sekcje: **Odpowiedź**, **Kluczowe**, **Uwaga**.
- **Pełniej:** dokładne wyjaśnienie krok po kroku, dla siebie albo dla grupy. Sekcje: **Krótko**, **Pełniej**, a gdy pasują także **W moim kodzie** (odwołania do Twoich plików), **Uzupełnienie do odpowiedzi prowadzącego**, **Jak sprawdzić**, **Możliwe dopytania prowadzącego**, **Uwaga** i **Źródła**.

Tryb możesz przełączać w każdej chwili. Działa od następnej podpowiedzi.

### 4.3. Pytanie i przycisk „Podpowiedz”

- **Pole pytania** (opcjonalne): wpisz własne pytanie albo doprecyzuj, czego szukasz, np. „czemu dioda nie świeci?”. **Ctrl+Enter** w polu wysyła pytanie.
- **Podpowiedz** (**Alt+Shift**) wysyła od razu zawartość **bufora** razem z wpisanym pytaniem. Gdy bufor i pole są puste, asystent sam znajduje ostatnie pytanie lub problem w transkrypcji.
- **Wyjaśnij moje rozwiązania** przechodzi po kolei przez Twój kod z folderu bieżących zajęć i wyjaśnia każdy fragment, tak żebyś umiał go obronić.
- **O co może dopytać prowadzący?** zwraca listę możliwych pytań prowadzącego z krótkimi odpowiedziami opartymi na Twoim kodzie.
- **Przerwij** (**Esc**) jest widoczny w trakcie odpowiedzi i zatrzymuje ją. Przerwana podpowiedź nie jest zapisywana.

Oba szybkie przyciski przełączają tryb na **Pełniej**.

### 4.4. Podpowiedzi na bieżąco, Pauza, Zrzut ekranu

- **Podpowiedzi na bieżąco** (przełącznik, domyślnie wyłączony): każdy rozpoznany fragment trafia do **bufora**. Gdy mówiący zrobi ok. 1,5 s przerwy, cały bufor idzie do asystenta jako „nowa wypowiedź”. Asystent sam ocenia, co to jest:
  - pytanie, problem albo błąd: podpowiedź w formacie wybranego trybu;
  - sprawy organizacyjne albo luźna rozmowa: jedna krótka linia;
  - urwany fragment: *(fragment — czekam na resztę)*.

  Kolejna automatyczna podpowiedź przychodzi **najwcześniej 8 s po poprzedniej**, żebyś zdążył ją przeczytać. Gdy przełącznik jest wyłączony, bufor nadal się zapełnia, a wysyłasz go skrótem **Alt+Shift**. Wybór przełącznika zapamiętuje przeglądarka. Ta funkcja kosztuje najwięcej ([README → Koszty](README.md#6-koszty)), więc wyłącz ją, gdy jej nie potrzebujesz.
- **Pauza** (**Ctrl+Alt** z lewym Altem albo **F4**) zostawia bieżącą podpowiedź na ekranie, a transkrypcja trwa dalej. Nowe fragmenty nie trafiają do bufora (notatka liczy pominięte), ale zostają w transkrypcji, więc kolejna podpowiedź je uwzględni. W pauzie nadal działają **Alt+Shift** i **Zrzut ekranu**. Ten sam skrót albo przycisk **Wznów podpowiedzi** kończy pauzę.
- **Zrzut ekranu** (**Ctrl+Shift**: naciśnij oba i puść, bez innych klawiszy) wysyła od razu do asystenta bieżącą klatkę udostępnionej karty lub ekranu: slajd, kod, schemat, komunikat błędu. Dołącza też transkrypcję i wpisane pytanie. Działa tylko przy źródle **Karta / ekran komputera**. Miniatura pokazuje, co zostało wysłane. Zrzut nie jest zapisywany na dysku.

### 4.5. Bufor, status i odpowiedź

- **Bufor:** to, co padło od ostatniej podpowiedzi i czeka na wysłanie. **Wyczyść** (**Esc**) usuwa jego zawartość, np. gdy ktoś mówił nie na temat.
- **Status** (szary tekst pod buforem) pokazuje, co się dzieje: *Krótka odpowiedź…*, *Pełniejsza odpowiedź…*, ile plików materiałów zostało użytych, komunikaty błędów.
- **Na: …** pokazuje fragment transkrypcji, na który odpowiada bieżąca podpowiedź.
- **Odpowiedź** pojawia się w dużym polu. Przez OpenAI API i Claude pojawia się słowo po słowie. Przez subskrypcję ChatGPT (Codex) pojawia się w całości po kilku sekundach.
- **Wcześniejsze podpowiedzi (N)** rozwija historię podpowiedzi z tego wykładu. Asystent pamięta ostatnie 8 odpowiedzi, więc możesz dopytać „a dlaczego?”.

## 5. Skróty klawiszowe

| Skrót | Działanie |
|---|---|
| **Alt+Shift** | podpowiedź teraz: bufor i wpisane pytanie (działa też w pauzie) |
| **Ctrl+Enter** (w polu pytania) | wyślij pytanie |
| **Ctrl+Shift** (naciśnij i puść) | zrzut udostępnionego ekranu do asystenta |
| **Ctrl+Alt** (lewy Alt) albo **F4** | pauza / wznowienie podpowiedzi na bieżąco |
| **Esc** | wyczyść bufor. Gdy bufor jest pusty, przerwij trwającą odpowiedź |

Prawy Alt (AltGr) nie wywołuje skrótów, więc spokojnie wpiszesz polskie litery.

## 6. Przyciski „Pokaż:” (układ ekranu)

Rząd przycisków nad wykładem chowa i przywraca części ekranu. Przycisk jest podświetlony, gdy dana część jest widoczna. Wybór zapamiętuje przeglądarka.

| Przycisk | Co chowa |
|---|---|
| **Baner** | górny pasek z tytułem aplikacji |
| **Wykłady** | lewą kolumnę z listą wykładów |
| **Nagłówek** | tytuł, stan, *Pobierz TXT* i *Usuń sesję* |
| **Sterowanie** | wybór źródła, przyciski start/stop, licznik i wskazówkę |
| **Transkrypcja** | tekst transkrypcji na żywo |
| **Materiały** | sekcję folderów materiałów |
| **Wpisz pytanie** | pole pytania, *Podpowiedz* i szybkie przyciski |
| **Bufor** | okno bufora |
| **Przebieg** | listę wcześniejszych podpowiedzi |

Gdy schowasz **Sterowanie** i **Transkrypcję**, podpowiedź zajmuje całą szerokość okna. To wygodny układ na zajęciach. Ukrycie Transkrypcji nie zatrzymuje nagrywania.

## 7. Ustawienia

**⚙ Ustawienia** w prawym górnym rogu. Zmiany zapisuje przycisk **Zapisz ustawienia**, a **Wróć** zamyka ustawienia bez zapisu. Ustawienia transkrypcji działają od następnego rozpoczęcia lub wznowienia transkrypcji. Ustawienia asystenta działają od następnej podpowiedzi.

### Transkrypcja

- **Klucz OpenAI API:** wklej klucz, żeby go zapisać albo zmienić. Po zapisaniu klucz nie jest widoczny, a puste pole zostawia zapisany klucz bez zmian.
- **Transkrypcja na żywo:**
  - **GPT Live Transcribe** (polecany): tekst pojawia się w trakcie mówienia;
  - **GPT Transcribe**: tekst pojawia się po zakończeniu fragmentu. Ok. 4 razy tańszy.
- **Automatyczna pauza po ciszy (sekundy):** po ilu sekundach ciszy aplikacja przestaje wysyłać dźwięk. Domyślnie 90. Dozwolone wartości to 15–3600, a `0` wyłącza pauzę.

### Asystent zajęć (podpowiedzi)

- **Dostawca podpowiedzi** (szczegóły i instalacja w [README → punkt 5](README.md#5-opcjonalnie-inny-dostawca-podpowiedzi)):
  - **OpenAI API** (polecany): ten sam klucz co transkrypcja;
  - **Claude — klucz Anthropic API**: pokazuje pola *Klucz Anthropic API* i *ID workspace'u*;
  - **Subskrypcja ChatGPT**: przez program Codex;
  - **Subskrypcja Claude**: przez program Claude Code.

  Pod listą widać stan wybranej opcji: czy klucz jest zapisany, a przy subskrypcjach czy program jest zainstalowany i zalogowany.
- **Zaloguj Codex / Zaloguj Claude Code** (tylko przy subskrypcjach): otwiera okno z oficjalnym logowaniem dostawcy. **Sprawdź ponownie** odświeża stan logowania.
- **Model GPT** (OpenAI API i subskrypcja ChatGPT):
  - **GPT-6.2 Sol** (polecany): dobra jakość, szybki;
  - **GPT-6.3 Astra**: najlepsza jakość, droższy i wolniejszy;
  - **GPT-6 Luna**: najtańszy i najszybszy, prostsze odpowiedzi.
- **Model Claude** (obie opcje Claude): **Opus 5.5** (polecany) albo **Sonnet 5.5** (szybszy, tańszy).
- **Klucz Anthropic API / ID workspace'u Anthropic:** widoczne tylko przy opcji *Claude — klucz Anthropic API*. ID workspace'u zostaw puste, chyba że Anthropic zgłasza błąd o workspace.
- **Effort podpowiedzi:** jak długo model „myśli” przed odpowiedzią. Wartość jest wspólna dla obu trybów:
  - **low**: najszybciej;
  - **medium** (polecany): dokładniej;
  - **high**: najdokładniej, ale najwolniej i drożej.

### Przeglądarka

Przeglądarkę wybierasz w okienku przy każdym uruchomieniu `start.bat`. **Zapamiętaj wybór** ustawia ją jako domyślną w tym okienku. Wybór zapisuje się w `data/config/launcher.json`.

## 8. Pliki na dysku

Wszystko leży w folderze `data` obok aplikacji:

| Plik | Zawartość |
|---|---|
| `Tytuł wykładu [id].txt` | czysta transkrypcja ze znacznikami czasu (to samo co *Pobierz TXT*) |
| `Tytuł wykładu [id] - asystent.txt` | podpowiedzi asystenta z pytaniami, na które odpowiadały |
| `<id>.json` | dane sesji dla aplikacji (transkrypcja, podpowiedzi, foldery). Nie edytuj ich ręcznie |
| `config/settings.json` | ustawienia (bez kluczy) |
| `transcription-events.jsonl` | dziennik połączeń do diagnozy, bez treści wykładu |

Dźwięk nie jest nigdzie zapisywany. Kopia zapasowa transkrypcji to po prostu kopia folderu `data`.

## 9. Ograniczenia i dobre praktyki

- **Jedna karta na jedną sesję.** Dwie sesje nie powinny słuchać tej samej karty, bo po zakończeniu jednej Chrome może przestać podawać dźwięk drugiej. Aplikacja ostrzega, gdy trwa inna transkrypcja. Tej samej sesji nie da się nagrywać w dwóch kartach naraz.
- **Długie wykłady:** pojedyncze połączenie z OpenAI trwa najwyżej 60 minut, więc aplikacja sama otwiera nowe po ok. 55 minutach. Tekst trafia do tego samego wykładu.
- **Znaczniki czasu** dotyczą całych fragmentów, nie pojedynczych słów.
- **Cichy dźwięk** może zostać uznany za ciszę, a stały szum mikrofonu może blokować automatyczną pauzę.
- **Transkrypcja i podpowiedzi mogą zawierać błędy.** Rozpoznawanie mowy myli nazwy i liczby, a asystent może się pomylić. Ważne rzeczy sprawdzaj w materiałach.
- **Udostępniona karta nie przełącza się** w trakcie nagrywania. Żeby słuchać innej karty, zakończ transkrypcję i wznów ją z nową kartą.
- Nie zamykaj okna konsoli serwera w trakcie zajęć, bo to wyłącza aplikację.
