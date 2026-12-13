# Notatki z wykładów

Aplikacja na Windows do transkrypcji wykładów i zajęć na żywo, z asystentem, który podpowiada odpowiedzi na podstawie materiałów z przedmiotu.

- **Transkrypcja na żywo.** Dźwięk z karty przeglądarki (Teams, YouTube, nagranie wykładu) albo z mikrofonu zamienia się na tekst. Tekst zapisuje się na komputerze jako plik TXT ze znacznikami czasu.
- **Asystent zajęć.** Gdy padnie pytanie, asystent czyta końcówkę transkrypcji i Twoje materiały (slajdy, instrukcje, kod). Potem podpowiada odpowiedź, krótko albo pełniej. Może też dostać zrzut udostępnionego ekranu.
- Aplikacja działa lokalnie, w Twojej przeglądarce, pod adresem `http://127.0.0.1:8765`. Nie ma żadnego wspólnego serwera. Każda osoba używa własnych kluczy i płaci tylko za siebie.

Jak korzystać z aplikacji: przeczytaj **[INSTRUKCJA.md](INSTRUKCJA.md)**. Opisuje wszystkie przyciski, tryby i skróty klawiszowe.

## Spis treści

1. [Czego potrzebujesz](#1-czego-potrzebujesz)
2. [Instalacja](#2-instalacja)
3. [Klucz OpenAI API (transkrypcja i podpowiedzi)](#3-klucz-openai-api-transkrypcja-i-podpowiedzi)
4. [Pierwsza konfiguracja](#4-pierwsza-konfiguracja)
5. [Opcjonalnie: inny dostawca podpowiedzi](#5-opcjonalnie-inny-dostawca-podpowiedzi)
6. [Koszty](#6-koszty)
7. [Aktualizacja](#7-aktualizacja)
8. [Rozwiązywanie problemów](#8-rozwiązywanie-problemów)
9. [Prywatność i bezpieczeństwo](#9-prywatność-i-bezpieczeństwo)
10. [Dla programistów](#10-dla-programistów)

## 1. Czego potrzebujesz

| Co | Po co | Koszt |
|---|---|---|
| Windows 10 lub 11 | aplikacja jest przygotowana pod Windows | – |
| Google Chrome albo Microsoft Edge | tylko te przeglądarki przekazują dźwięk karty. Firefox tego nie robi | za darmo |
| Python 3.12 lub nowszy | w nim działa aplikacja | za darmo |
| Konto OpenAI API z doładowanym saldem | transkrypcja (zawsze) i podpowiedzi (domyślnie) | płatne za użycie, patrz [Koszty](#6-koszty) |

Konto **OpenAI API** to nie to samo co subskrypcja **ChatGPT Plus/Pro**. Subskrypcja ChatGPT nie obejmuje transkrypcji przez API. Klucz API trzeba założyć i doładować osobno (instrukcja w punkcie 3). Subskrypcję ChatGPT lub Claude możesz za to wykorzystać do podpowiedzi (punkt 5).

## 2. Instalacja

### 2.1. Zainstaluj Pythona

1. Wejdź na <https://www.python.org/downloads/windows/> i pobierz najnowszy **Python 3** (przycisk *Download Python 3.x*).
2. Uruchom instalator. Na pierwszym ekranie:
   - zaznacz **Add python.exe to PATH**;
   - zostaw zaznaczone **Use admin privileges when installing py.exe** (albo podobną opcję z `py launcher`);
   - kliknij **Install Now**.
3. Sprawdź instalację. Otwórz menu Start, wpisz `PowerShell` i uruchom. Wpisz:

   ```powershell
   py --version
   ```

   Powinno się wyświetlić np. `Python 3.13.1`. Jeśli pojawi się błąd, uruchom instalator ponownie i wybierz **Modify** albo **Repair**.

Zamiast instalatora możesz użyć polecenia (Windows 11):

```powershell
winget install Python.Python.3.13
```

### 2.2. Pobierz aplikację

**Sposób 1, bez Gita (najprostszy):**

1. Na stronie repozytorium kliknij zielony przycisk **Code**, a potem **Download ZIP**.
2. Kliknij pobrany plik ZIP prawym przyciskiem → **Właściwości**. Jeśli na dole jest pole **Odblokuj**, zaznacz je i kliknij **OK**. Dzięki temu Windows nie będzie ostrzegał przy każdym pliku.
3. Kliknij ZIP prawym przyciskiem → **Wyodrębnij wszystkie…** Wybierz stały folder, np. `Dokumenty\Notatki z wykładów`. Nie uruchamiaj aplikacji z wnętrza ZIP-a ani z folderu *Pobrane*, który często się czyści.

**Sposób 2, z Gitem:**

```powershell
git clone <adres-repozytorium> "Notatki z wykładów"
```

### 2.3. Pierwsze uruchomienie

1. W folderze aplikacji kliknij dwukrotnie **`start.bat`**.
2. Jeśli Windows pokaże ostrzeżenie (*System Windows ochronił ten komputer* albo *Czy chcesz uruchomić ten plik?*), kliknij **Więcej informacji** → **Uruchom mimo to** (albo **Uruchom**). Plik `start.bat` jest zwykłym skryptem i możesz go otworzyć w Notatniku, żeby zobaczyć, co robi.
3. Za pierwszym razem skrypt tworzy w folderze środowisko `.venv` i instaluje biblioteki. Trwa to 1–3 minuty i wymaga internetu. Kolejne uruchomienia zajmują kilka sekund.
4. Pojawi się okienko **„W jakiej przeglądarce otworzyć aplikację?”**. Wybierz Chrome albo Edge. Zaznacz **Zapamiętaj wybór**, żeby następnym razem był już ustawiony, i kliknij **Otwórz**.
5. W przeglądarce otworzy się aplikacja. W tle zostaje czarne okno konsoli: to serwer aplikacji. **Nie zamykaj go, dopóki korzystasz z aplikacji.** Zamknięcie tego okna wyłącza aplikację.

### 2.4. Skrót na pulpicie (opcjonalnie)

Kliknij `start.bat` prawym przyciskiem → **Pokaż więcej opcji** → **Wyślij do** → **Pulpit (utwórz skrót)**. Skrót możesz nazwać np. „Notatki z wykładów”.

Gdy aplikacja już działa, ponowne kliknięcie `start.bat` tylko otwiera nową kartę przeglądarki. Drugi serwer się nie uruchamia.

## 3. Klucz OpenAI API (transkrypcja i podpowiedzi)

Transkrypcja korzysta z modeli OpenAI (`gpt-live-transcribe`). Domyślnie także podpowiedzi idą przez OpenAI (`gpt-6.2-sol`), więc **jeden klucz wystarcza do wszystkiego**.

### 3.1. Załóż konto i doładuj saldo

1. Wejdź na <https://platform.openai.com/> i kliknij **Sign up** (albo **Log in**, jeśli masz już konto OpenAI lub ChatGPT, bo to ten sam login). Potwierdź e-mail i numer telefonu, jeśli strona o to poprosi.
2. Gdy strona zapyta o organizację lub projekt, wpisz dowolną nazwę, np. swoje imię.
3. Otwórz stronę rozliczeń: <https://platform.openai.com/settings/organization/billing/overview>.
4. Kliknij **Add payment details** (albo **Add credit**) i dodaj kartę płatniczą.
5. Doładuj saldo, np. **5–10 USD**. Minimalną kwotę pokazuje sama strona. To przedpłata: OpenAI pobiera opłaty z tego salda, a gdy się skończy, aplikacja przestanie transkrybować, dopóki nie doładujesz konta.
6. **Wyłącz automatyczne doładowanie (auto recharge)**, jeśli nie chcesz, żeby karta była obciążana bez Twojej wiedzy. W ustawieniach organizacji (**Settings → Limits**) możesz też ustawić miesięczny budżet i powiadomienia e-mail.

API rozlicza się osobno od subskrypcji ChatGPT. Opłacony ChatGPT Plus nie doładowuje salda API.

### 3.2. Utwórz klucz

1. Wejdź na <https://platform.openai.com/api-keys>.
2. Kliknij **Create new secret key**.
3. Wpisz nazwę, np. `Notatki z wykładów`. Projekt zostaw domyślny (*Default project*), a uprawnienia (*Permissions*) ustaw na **All**.
4. Kliknij **Create secret key** i **od razu skopiuj klucz** (zaczyna się od `sk-`). Strona pokaże go tylko raz. Jeśli go zgubisz, usuń go i utwórz nowy.

Klucz jest jak hasło do Twojego salda. Nie wysyłaj go nikomu, nie wklejaj na czacie grupy i nie zapisuj w plikach w repozytorium. Aplikacja zapisuje go w Menedżerze poświadczeń Windows, a nie w zwykłym pliku.

## 4. Pierwsza konfiguracja

1. W aplikacji kliknij **⚙ Ustawienia** (prawy górny róg).
2. W polu **Klucz OpenAI API** wklej klucz z punktu 3.2.
3. Kliknij **Zapisz ustawienia** na dole. W nagłówku pojawi się *Klucz zapisany*, a pod polem komunikat, że klucz jest zapisany.
4. Kliknij **Wróć**. To wszystko: pozostałe opcje mają już polecane wartości.

### Polecane ustawienia (domyślne)

Nie musisz ich zmieniać. Tak wygląda aplikacja po instalacji:

| Ustawienie | Wartość domyślna | Co oznacza |
|---|---|---|
| Transkrypcja na żywo | **GPT Live Transcribe** | tekst pojawia się na bieżąco, w trakcie mówienia |
| Automatyczna pauza po ciszy | **90 s** | po 1,5 min ciszy aplikacja przestaje wysyłać dźwięk (i płacić). Wznawia sama, gdy dźwięk wróci |
| Dostawca podpowiedzi | **OpenAI API** | podpowiedzi korzystają z tego samego klucza co transkrypcja |
| Model GPT | **GPT-6.2 Sol** | dobra jakość i szybka odpowiedź (pierwsze słowa po ok. 3 s) |
| Effort podpowiedzi | **medium** | jak długo model „myśli” przed odpowiedzią |
| Tryb asystenta | **Szybko (krócej)** | krótka odpowiedź do powiedzenia od razu |
| Podpowiedzi na bieżąco | **wyłączone** | podpowiedź tylko na żądanie (Alt+Shift). Po włączeniu przełącznika asystent sam odpowiada, gdy w transkrypcji padnie pytanie |
| Przeglądarka | wybierasz przy starcie | Chrome lub Edge |

Opis wszystkich pól w Ustawieniach znajdziesz w [INSTRUKCJA.md → Ustawienia](INSTRUKCJA.md#7-ustawienia).

## 5. Opcjonalnie: inny dostawca podpowiedzi

Transkrypcja zawsze wymaga klucza OpenAI API. Podpowiedzi mogą jednak pochodzić z innego źródła. Wybierasz je w **⚙ Ustawienia → Dostawca podpowiedzi**:

| Dostawca | Co potrzebne | Płatność | Odpowiedź |
|---|---|---|---|
| **OpenAI API** (domyślny) | ten sam klucz co transkrypcja | za każde zapytanie, z salda API | pojawia się słowo po słowie, ok. 3 s do pierwszych słów |
| **Claude — klucz Anthropic API** | klucz z platform.claude.com | za każde zapytanie, z salda Anthropic | słowo po słowie |
| **Subskrypcja ChatGPT** | ChatGPT Plus/Pro/Business i program Codex | w ramach limitów subskrypcji | cała naraz, po ok. 8–15 s |
| **Subskrypcja Claude** | Claude Pro/Max i program Claude Code | w ramach limitów subskrypcji | słowo po słowie. Pierwsze pytanie po uruchomieniu trwa dłużej |

**Ważne przy subskrypcjach:** aplikacja uruchamia oficjalny program dostawcy (Codex albo Claude Code) zainstalowany na **Twoim** komputerze i zalogowany **Twoim** kontem. Nie odczytuje ani nie zapisuje danych logowania. To opcja wyłącznie do Twojego osobistego użytku, zgodnie z warunkami Twojego planu. Nie udostępniaj innym osobom komputera z zalogowaną subskrypcją jako „serwera podpowiedzi”. Zapytania liczą się do limitów planu. Gdy limit się wyczerpie, podpowiedzi wrócą po jego odnowieniu. Do tego czasu możesz przełączyć dostawcę na klucz API.

### 5.1. Claude przez klucz Anthropic API

1. Wejdź na <https://platform.claude.com/>, załóż konto i w **Billing** doładuj saldo (*Buy credits*).
2. W **API keys** kliknij **Create Key**, nazwij go i skopiuj (zaczyna się od `sk-ant-`).
3. W aplikacji: **⚙ Ustawienia → Dostawca podpowiedzi → Claude — klucz Anthropic API**. Wklej klucz w **Klucz Anthropic API**. Wybierz **Model Claude** (polecany Opus 5.5, tańszy Sonnet 5.5) i kliknij **Zapisz ustawienia**.
4. Pole **ID workspace'u** zostaw puste. Potrzebne jest tylko wtedy, gdy klucz należy do organizacji, która tego wymaga (wtedy przy podpowiedzi pojawi się błąd o workspace).

### 5.2. Subskrypcja ChatGPT (przez Codex)

1. Zainstaluj program **Codex** od OpenAI. W PowerShell wpisz:

   ```powershell
   winget install OpenAI.Codex
   ```

   Jeśli masz Node.js, możesz też użyć `npm install -g @openai/codex`.
2. Zamknij aplikację (okno konsoli serwera) i uruchom ją ponownie przez `start.bat`, żeby zobaczyła nowo zainstalowany program.
3. **⚙ Ustawienia → Dostawca podpowiedzi → Subskrypcja ChatGPT**, potem **Zapisz ustawienia**.
4. Kliknij **Zaloguj Codex**. Otworzy się okno konsoli i strona logowania OpenAI w przeglądarce. Zaloguj się kontem ChatGPT z subskrypcją i zatwierdź dostęp. Możesz też wpisać w PowerShell `codex login`.
5. Wróć do Ustawień i kliknij **Sprawdź ponownie**. Powinien się pojawić komunikat *Codex jest zalogowany do Twojej subskrypcji ChatGPT*.
6. W polu **Model GPT** wybierz model. Te same modele są dostępne w Codex, choć dostępność zależy od planu.

Codex zwraca gotową odpowiedź w całości, zwykle po 8–15 sekundach. Dlatego w trybie „Podpowiedzi na bieżąco” podpowiedzi przychodzą rzadziej niż przez API.

### 5.3. Subskrypcja Claude (przez Claude Code)

1. Zainstaluj **Claude Code** według instrukcji na <https://code.claude.com/docs/en/setup>. W PowerShell zwykle wystarczy:

   ```powershell
   irm https://claude.ai/install.ps1 | iex
   ```

2. Zamknij aplikację i uruchom ją ponownie przez `start.bat`.
3. **⚙ Ustawienia → Dostawca podpowiedzi → Subskrypcja Claude**, potem **Zapisz ustawienia**.
4. Kliknij **Zaloguj Claude Code**. W oknie, które się otworzy, wybierz logowanie kontem Claude (Pro/Max) i dokończ je w przeglądarce. Możesz też wpisać w PowerShell `claude auth login`.
5. Kliknij **Sprawdź ponownie**. Powinien się pojawić komunikat *Claude Code jest zalogowany do Twojej subskrypcji Claude*.

Uruchomienie Claude Code trwa kilka sekund, więc aplikacja trzyma jeden proces gotowy na następne pytanie. Po zmianie modelu, trybu albo materiałów pierwsza odpowiedź może przyjść kilka sekund później.

## 6. Koszty

Ceny są orientacyjne, z cennika OpenAI z grudnia 2026. Aktualne ceny: <https://developers.openai.com/api/docs/pricing>.

**Transkrypcja** (płacisz za minuty dźwięku wysłanego do OpenAI):

| Model | Cena | 1,5 h zajęć |
|---|---|---|
| GPT Live Transcribe (domyślny) | ok. 0,017 USD / min | ok. 1,50 USD |
| GPT Transcribe | ok. 0,0045 USD / min | ok. 0,40 USD |

Automatyczna pauza po ciszy (domyślnie 90 s) zatrzymuje wysyłanie dźwięku podczas przerw.

**Podpowiedzi przez OpenAI API** (płacisz za tokeny, czyli przetworzony tekst):

- Każda podpowiedź wysyła materiały przedmiotu, końcówkę transkrypcji i pytanie. Materiały są przez ok. 30 minut trzymane w pamięci podręcznej OpenAI, więc kolejne podpowiedzi kosztują dużo mniej niż pierwsza.
- Przykład dla GPT-6.2 Sol i ok. 100 tys. tokenów materiałów (cały przedmiot): pierwsza podpowiedź ok. 0,25 USD, kolejne ok. 2–4 centy. Bez wczytanych materiałów ok. 1–2 centy.
- **Podpowiedzi na bieżąco** przy ciągłym mówieniu tworzą podpowiedź co ok. 15–25 s. Z pełnymi materiałami to orientacyjnie 3–10 USD za 1,5 h. Dlatego przełącznik jest domyślnie wyłączony. Włączaj go na zajęciach, na których naprawdę go potrzebujesz, a w przerwach używaj **Pauzy**. Podpowiedzi na żądanie (Alt+Shift) kosztują tylko wtedy, gdy o nie poprosisz.
- GPT-6 Luna jest ok. 20 razy tańszy od GPT-6.2 Sol, ale odpowiada prościej. GPT-6.3 Astra jest najlepszy i ok. 4 razy droższy.
- Przez Anthropic API (Claude Opus 5.5) koszt jest wyższy: kilka do kilkunastu USD za 1,5 h z podpowiedziami na bieżąco.

Ile wydajesz, widać na <https://platform.openai.com/usage>.

## 7. Aktualizacja

1. Zamknij aplikację (okno konsoli serwera).
2. Pobierz nowy ZIP i wypakuj go **na stary folder** (zastąp pliki). Możesz też wpisać `git pull` w folderze aplikacji.
3. Folder `data` (Twoje transkrypcje i ustawienia) nie jest częścią repozytorium, więc aktualizacja go nie usuwa. Klucze są w Menedżerze poświadczeń Windows i też zostają.
4. Uruchom `start.bat`. Jeśli doszły nowe biblioteki, skrypt sam je doinstaluje.

## 8. Rozwiązywanie problemów

**„'py' nie jest rozpoznawane…” albo „Nie udało się utworzyć środowiska Python”.** Python nie jest zainstalowany albo nie ma go w PATH. Zainstaluj go ponownie (punkt 2.1) z zaznaczonym *Add python.exe to PATH* i uruchom komputer ponownie.

**„Instalacja zależności nie powiodła się”.** Sprawdź internet i uruchom `start.bat` jeszcze raz. Jeśli to nie pomoże, usuń folder `.venv` w folderze aplikacji i uruchom ponownie.

**Transkrypcja nie startuje: błąd klucza (401, *invalid_api_key*).** Klucz jest źle wklejony albo usunięty. Utwórz nowy (punkt 3.2) i wklej go w Ustawieniach.

**Błąd *insufficient_quota* albo *billing*.** Skończyło się saldo API. Doładuj je (punkt 3.1).

**Brak tekstu przy transkrypcji karty.** Przy wyborze karty zaznacz w oknie przeglądarki **Udostępnij dźwięk karty** (*Share tab audio*). Firefox nie przekazuje dźwięku karty, więc użyj Chrome albo Edge. Przy dźwięku z innej aplikacji (np. Teams w osobnym oknie) wybierz **Cały ekran** i zaznacz udostępnianie dźwięku systemowego.

**„Nadal działa poprzednia wersja serwera”.** Po aktualizacji w tle działa jeszcze stary serwer. Zakończ transkrypcję, zamknij jego okno konsoli i uruchom `start.bat` ponownie.

**Port 8765 jest zajęty.** Inny program używa tego portu albo aplikacja działa już w innym oknie konsoli. Zamknij poprzednie okno konsoli aplikacji.

**Asystent: „Nie znaleziono programu Codex / Claude Code”.** Zainstaluj program (punkt 5.2 lub 5.3) i **uruchom aplikację ponownie**, bo serwer szuka programu przy starcie. Możesz też wrócić do dostawcy *OpenAI API*.

**Asystent: „Codex nie jest zalogowany…” / „Claude Code nie jest zalogowane…”.** Kliknij w Ustawieniach **Zaloguj Codex** lub **Zaloguj Claude Code**, dokończ logowanie i kliknij **Sprawdź ponownie**.

**Asystent: „Ten model nie jest dostępny w Twoim planie ChatGPT”.** Wybierz w Ustawieniach inny **Model GPT**, np. GPT-6.2 Sol.

**Asystent pomija moje pliki.** Lista pod **Materiały** pokazuje, co zostało wczytane, a co pominięte. Pliki Office z hasłem są pomijane, więc zapisz kopię bez hasła. Limit to ok. 320 tys. znaków. Wskaż węższy **Folder bieżących zajęć**, wtedy te pliki trafiają do asystenta w pierwszej kolejności.

**Coś innego.** Zdarzenia połączenia zapisują się w `data/transcription-events.jsonl` (bez treści wykładu i bez klucza). Ten plik pomaga ustalić, czy zerwało się połączenie z OpenAI, udostępnianie karty czy sama karta.

## 9. Prywatność i bezpieczeństwo

- Serwer działa tylko na Twoim komputerze (`127.0.0.1`). Nie jest dostępny z sieci i nie wystawiaj go publicznie.
- **Dźwięk** jest wysyłany do OpenAI tylko na czas transkrypcji i nie jest zapisywany jako nagranie. Na dysku zostaje tylko tekst.
- **Podpowiedzi:** do wybranego dostawcy (OpenAI, Anthropic, Codex lub Claude Code) trafiają materiały z folderu przedmiotu, końcówka transkrypcji, Twoje pytanie i ewentualny zrzut ekranu. Nie wskazuj folderów z danymi, których nie chcesz wysyłać.
- **Zrzuty ekranu** nie są zapisywane na dysku. W trybie Codex zrzut na chwilę trafia do pliku tymczasowego i jest usuwany zaraz po odpowiedzi.
- **Klucze API** są w Menedżerze poświadczeń Windows (*Panel sterowania → Menedżer poświadczeń → Poświadczenia systemu Windows*, wpisy zawierające `Pomysly-Notatki-z-wykladow`). Tam możesz je też usunąć. Zamiast klucza w aplikacji możesz ustawić zmienną środowiskową `OPENAI_API_KEY` (klucz zapisany w aplikacji ma pierwszeństwo).
- Transkrypcje, podpowiedzi i ustawienia leżą w folderze `data` obok aplikacji. Folder jest wykluczony z repozytorium (`.gitignore`), więc przy `git push` nie wyślesz go przypadkiem.
- Nagrywanie zajęć może wymagać zgody prowadzącego albo regulaminu uczelni. Sprawdź to, zanim zaczniesz.

## 10. Dla programistów

- Backend: FastAPI (`lecture_app/main.py`). Transkrypcja: OpenAI Realtime przez WebSocket (`realtime.py`). Asystent: `assistant.py` (OpenAI Responses API albo Anthropic Messages API). Subskrypcje: `codex_cli.py` (`codex exec`) i `claude_cli.py` (`claude -p`).
- Frontend: czysty HTML/JS/CSS w `lecture_app/static`.
- Dane: `data/` (albo folder wskazany zmienną `LECTURE_DATA_DIR`).
- Testy:

  ```powershell
  .\.venv\Scripts\python.exe -m pytest -q
  ```
