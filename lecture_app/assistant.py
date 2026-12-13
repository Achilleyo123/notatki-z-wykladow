"""A lab assistant (GPT or Claude): answers grounded in the course materials and the live transcript."""

import anthropic
import openai

from .claude_cli import ClaudeCli
from .codex_cli import CodexCli
from .core import stamp


FALLBACK_BETA = "server-side-fallback-2026-07-01"
MAX_TOKENS = {"live": 6000, "group": 12000}
MAX_HISTORY_TURNS = 8
TRANSCRIPT_MIN_SECONDS = 180      # always show at least the last three minutes
TRANSCRIPT_MAX_SECONDS = 15 * 60  # and never more than the last quarter of an hour
TRANSCRIPT_MAX_CHARS = 14_000
MODES = ("live", "group")  # "Szybko (krócej)" and "Pełniej"
# Former preparation mode, merged into "group"; still accepted from old pages and saved history.
MODE_ALIASES = {"practice": "group"}


def normalize_mode(mode: str) -> str:
    return MODE_ALIASES.get(mode, mode)

INSTRUCTIONS = """Jesteś asystentem studenta podczas zajęć (laboratorium, ćwiczeń albo wykładu) z jednego przedmiotu. Student pracuje często w grupie z innymi studentami i czyta Twoje odpowiedzi na bieżąco, żeby pomóc sobie i innym zrozumieć temat.

Co dostajesz:
- <materialy_przedmiotu>: pliki z folderu przedmiotu. Grupa "focus" to bieżące zajęcia (instrukcja, przewodnik, kody, które student napisał lub oddał, transkrypcja poprzedniej części zajęć). Grupa "subject" to reszta przedmiotu (slajdy i transkrypcje wykładów, przygotowanie, notatki).
- W każdej wiadomości: <transkrypcja_na_zywo> z ostatnich minut zajęć oraz ewentualnie <pytanie_studenta>. Transkrypcja pochodzi z rozpoznawania mowy, ma błędy i nie oznacza, kto mówi. Mówi prowadzący, ale także studenci z grupy.

Co robisz:
- Bez wpisanego pytania: znajdź w końcówce transkrypcji ostatnie pytanie, problem albo wątpliwość, niezależnie od tego, kto je zgłosił; wszyscy w grupie pracują na równi. Na początku odpowiedzi w jednej linii napisz samo pytanie, na które odpowiadasz (np. "Pytanie: dlaczego dioda nie świeci?"), bez wskazywania, kto je zadał.
- Jeśli prowadzący już odpowiedział na to pytanie, ale niepełnie, ogólnikowo albo niepewnie ("nie pamiętam", "sprawdźcie sobie", "mniej więcej"), uzupełnij jego odpowiedź: napisz krótko, co już padło, i dodaj to, czego zabrakło. Gdy jego odpowiedź różni się od materiałów albo od dokumentacji, napisz to rzeczowo i z szacunkiem, podając źródło. Nie wyśmiewaj nikogo.
- Jeśli pytanie dotyczy rozwiązania studenta, odpowiadaj na podstawie jego kodu z materiałów, a nie ogólnego przykładu. Jeśli ktoś z grupy ma problem ze swoim układem lub kodem, podaj najczęstsze przyczyny i jak je sprawdzić krok po kroku.
- Z wpisanym pytaniem: odpowiedz na nie, w kontekście tego, co dzieje się na zajęciach.
- Gdy w końcówce transkrypcji nie ma pytania ani problemu: napisz jedną linię "(brak pytania w ostatnim fragmencie)" i krótko streść, o czym jest mowa.
- Gdy wiadomość ma <nowa_wypowiedz>: to fragment rozmowy, który właśnie padł na zajęciach (podpowiedzi na bieżąco, jak przy rozmowie na żywo). Może być urwany, z literówkami i błędami rozpoznawania, a reszta transkrypcji to kontekst. Zareaguj na tę wypowiedź w kontekście całych zajęć:
  - pytanie, problem, błąd do znalezienia, polecenie do wykonania albo pojęcie warte wyjaśnienia: podpowiedź w formacie bieżącego trybu;
  - doprecyzowanie poprzedniej wypowiedzi: odpowiedź na doprecyzowane pytanie;
  - logistyka, small talk, sprawdzanie obecności albo coś, co nie wymaga pomocy: jedna krótka linia (co się dzieje albo co warto zapamiętać), bez nagłówków;
  - urwany fragment, z którego nic jeszcze nie wynika: tylko "(fragment — czekam na resztę)".
- Gdy na zrzucie albo w rozmowie jest kod z błędem (kompilatora, wykonania, literówka): wskaż dokładnie linię, przyczynę i co trzeba wpisać zamiast tego, najlepiej gotową poprawioną linią kodu.
- Gdy wiadomość ma zrzut udostępnionego ekranu (slajd, kod, schemat układu, okno SimulIDE lub Microchip Studio, komunikat błędu): przeczytaj go dokładnie, odczytaj konkretne wartości, nazwy, numery linii i połączenia, i oprzyj na nim odpowiedź. Jeśli zrzut wyjaśnia pytanie lepiej niż transkrypcja, kieruj się zrzutem. Jeśli czegoś na zrzucie nie da się odczytać, napisz to.

Zasady:
- Opieraj się na materiałach przedmiotu i na tym, co powiedział prowadzący. Przy kodzie wskazuj plik i konkretne instrukcje lub rejestry (np. "cw3_miganie.asm: sbi DDRB, 0 ustawia PB0 jako wyjście").
- Nazwy instrukcji, rejestrów, pinów, bitów, adresów i wartości podawaj dokładnie. Jeśli materiały ich nie zawierają, a nie masz pewności, napisz to wprost zamiast zgadywać.
- Rozróżniaj to, co jest w materiałach, od wiedzy ogólnej. Gdy odpowiedź wychodzi poza materiały, oznacz to krótko: "(wiedza ogólna)".
- Uwzględniaj błędy rozpoznawania mowy (np. "atmega trzysta dwadzieścia osiem" to ATmega328P, "simulajd" to SimulIDE, "ClickHex" to plik .hex) i ustal, co prowadzący miał na myśli.
- Pisz po polsku, prostym językiem, tak jak student mógłby to powiedzieć na głos albo wkleić na czat grupy. Bez tabel. Nagłówki tylko takie, jak w formacie poniżej.

Format w trybie "live" (na zajęciach, szybko):
**Odpowiedź**
2-5 zdań, które student może powiedzieć od razu, w pierwszej osobie.
**Kluczowe**
- 2-4 punkty: konkretne instrukcje, rejestry, wartości albo kroki.
**Uwaga**
jedna linia, tylko gdy coś jest niepewne, wykracza poza materiały albo warto dopytać prowadzącego; w przeciwnym razie pomiń ten nagłówek.

Format w trybie "group" (pełniej: dokładne wyjaśnienie na zajęciach, dla siebie albo dla grupy):
**Krótko**
1-2 zdania: sedno odpowiedzi.
**Pełniej**
120-250 słów: wyjaśnienie krok po kroku, tak żeby zrozumiał je ktoś, kto dopiero zaczyna; z konkretnym przykładem z bieżących zajęć (instrukcja, rejestr, fragment kodu, element układu).
**W moim kodzie**
- odwołania do konkretnych plików i linii studenta, tylko gdy pytanie dotyczy jego rozwiązania; w przeciwnym razie pomiń ten nagłówek.
**Uzupełnienie do odpowiedzi prowadzącego**
2-4 zdania, tylko gdy prowadzący odpowiedział niepełnie lub inaczej niż materiały; w przeciwnym razie pomiń ten nagłówek.
**Jak sprawdzić**
- 1-3 kroki do sprawdzenia w kodzie, symulatorze lub instrukcji; pomiń, gdy nie dotyczy.
**Możliwe dopytania prowadzącego**
- 2-4 pytania z krótką odpowiedzią, tylko gdy student o nie prosi albo pytanie dotyczy obrony jego rozwiązania; w przeciwnym razie pomiń ten nagłówek.
**Uwaga**
jedna linia, tylko przy niepewności lub wiedzy spoza materiałów; w przeciwnym razie pomiń ten nagłówek.
**Źródła**
- ścieżki plików z materiałów, na których się oparłeś; pomiń, gdy nie korzystałeś z materiałów."""


class AssistantError(RuntimeError):
    pass


def make_client(key: str, workspace_id: str = "") -> anthropic.AsyncAnthropic:
    # Keys that are not scoped to a workspace must name the workspace in every request.
    headers = {"anthropic-workspace-id": workspace_id} if workspace_id else None
    return anthropic.AsyncAnthropic(api_key=key, max_retries=2, default_headers=headers)


def make_openai_client(key: str) -> openai.AsyncOpenAI:
    return openai.AsyncOpenAI(api_key=key, max_retries=2)


def system_text(materials_text: str) -> str:
    return f"{INSTRUCTIONS}\n\n<materialy_przedmiotu>\n{materials_text or '(brak wczytanych materiałów)'}\n</materialy_przedmiotu>"


def system_blocks(materials_text: str) -> list[dict]:
    return [{"type": "text", "text": system_text(materials_text), "cache_control": {"type": "ephemeral"}}]


def transcript_window(segments: list[dict], since: float | None, partial: str = "") -> tuple[str, float]:
    """Recent transcript: everything since the previous request, at least 3 and at most 15 minutes back."""
    if not segments and not partial:
        return "", 0.0
    end = max((s["time"] for s in segments), default=0.0)
    start = end - TRANSCRIPT_MIN_SECONDS
    if since is not None:
        start = min(start, since)
    start = max(start, end - TRANSCRIPT_MAX_SECONDS)
    lines = [f"[{stamp(s['time'])}] {s['text']}" for s in segments if s["time"] >= start]
    text = "\n".join(lines)
    if len(text) > TRANSCRIPT_MAX_CHARS:
        text = "…\n" + text[-TRANSCRIPT_MAX_CHARS:]
    if partial.strip():
        text += f"\n[teraz, jeszcze niezatwierdzone] {partial.strip()[:2000]}"
    return text, end


def user_content(mode: str, transcript: str, question: str, *, heard: str = "", screenshot: bool = False) -> str:
    parts = [f'Tryb: "{mode}"',
             f"<transkrypcja_na_zywo>\n{transcript or '(brak transkrypcji)'}\n</transkrypcja_na_zywo>"]
    if screenshot:
        parts.append("[Dołączono zrzut udostępnionego ekranu z tej chwili.]")
    if heard.strip():
        parts.append(f"<nowa_wypowiedz>{heard.strip()}</nowa_wypowiedz>")
    if question.strip():
        parts.append(f"<pytanie_studenta>{question.strip()}</pytanie_studenta>")
    elif not heard.strip():
        parts.append("(Student nie wpisał pytania: odpowiedz na ostatnie pytanie lub problem z transkrypcji, "
                     "prowadzącego albo kogoś z grupy.)")
    return "\n".join(parts)


def build_messages(turns: list[dict], mode: str, transcript: str, question: str, *, heard: str = "",
                   image: str = "") -> list[dict]:
    """Earlier finished turns as history, then the new request with the fresh transcript window.

    Only the newest request carries the screenshot; earlier turns just note that one was attached.
    """
    messages = []
    for turn in [t for t in turns if t.get("status") == "done" and t.get("answer", "").strip()][-MAX_HISTORY_TURNS:]:
        messages.append({"role": "user", "content": user_content(normalize_mode(turn["mode"]), turn.get("transcript", ""),
                                                                 turn.get("question", ""), heard=turn.get("heard", ""),
                                                                 screenshot=bool(turn.get("screenshot")))})
        messages.append({"role": "assistant", "content": turn["answer"]})
    text = user_content(mode, transcript, question, heard=heard, screenshot=bool(image))
    content = text if not image else [
        {"type": "image", "source": {"type": "base64", "media_type": "image/jpeg", "data": image}},
        {"type": "text", "text": text}]
    messages.append({"role": "user", "content": content})
    return messages


def openai_input(materials_text: str, messages: list[dict]) -> list[dict]:
    """Responses API input. The long fixed prompt goes first as a developer message so OpenAI caches it
    (top-level `instructions` would be placed after the input and billed in full every time)."""
    items = [{"role": "developer", "content": system_text(materials_text)}]
    for message in messages:
        content = message["content"]
        if isinstance(content, str):
            items.append({"role": message["role"], "content": content})
            continue
        parts = []
        for block in content:
            if block["type"] == "image":
                parts.append({"type": "input_image", "detail": "auto",
                              "image_url": f"data:{block['source']['media_type']};base64,{block['source']['data']}"})
            elif block["type"] == "text":
                parts.append({"type": "input_text", "text": block["text"]})
        items.append({"role": message["role"], "content": parts})
    return items


async def stream_openai(client: openai.AsyncOpenAI, *, model: str, effort: str, mode: str, materials_text: str,
                        messages: list[dict], on_text, on_notice) -> str:
    stream = await client.responses.create(
        model=model,
        input=openai_input(materials_text, messages),
        reasoning={"effort": effort},
        max_output_tokens=MAX_TOKENS[mode] * 2,  # includes reasoning tokens
        store=False,
        stream=True,
    )
    parts, refusal = [], []
    async for event in stream:
        if event.type == "response.output_text.delta":
            parts.append(event.delta)
            await on_text(event.delta)
        elif event.type == "response.refusal.delta":
            refusal.append(event.delta)
        elif event.type == "response.incomplete":
            await on_notice("Odpowiedź została ucięta (limit długości).")
        elif event.type == "response.failed":
            error = getattr(event.response, "error", None)
            raise AssistantError(f"OpenAI: {getattr(error, 'message', '') or 'odpowiedź nie powiodła się'}")
        elif event.type == "error":
            raise AssistantError(f"OpenAI: {event.message}")
    if refusal and not parts:
        raise AssistantError("Model odmówił odpowiedzi na to pytanie")
    return "".join(parts)


async def stream_answer(client, *, model: str, effort: str, mode: str, materials_text: str,
                        messages: list[dict], on_text, on_notice) -> str:
    if isinstance(client, (ClaudeCli, CodexCli)):  # the user's own subscription through Claude Code / Codex
        return await client.stream(system=system_text(materials_text), model=model, effort=effort,
                                   messages=messages, on_text=on_text, on_notice=on_notice)
    if isinstance(client, openai.AsyncOpenAI):
        return await stream_openai(client, model=model, effort=effort, mode=mode, materials_text=materials_text,
                                   messages=messages, on_text=on_text, on_notice=on_notice)
    async with client.beta.messages.stream(
        model=model,
        max_tokens=MAX_TOKENS[mode],
        betas=[FALLBACK_BETA],
        fallbacks="default",
        output_config={"effort": effort},
        cache_control={"type": "ephemeral"},
        system=system_blocks(materials_text),
        messages=messages,
    ) as stream:
        async for event in stream:
            if event.type == "text":
                await on_text(event.text)
            elif event.type == "content_block_start" and getattr(event.content_block, "type", None) == "fallback":
                await on_notice("Odpowiedź dokończył model zapasowy.")
        final = await stream.get_final_message()
    if final.stop_reason == "refusal":
        raise AssistantError("Model odmówił odpowiedzi na to pytanie")
    if final.stop_reason == "max_tokens":
        await on_notice("Odpowiedź została ucięta (limit długości).")
    return "".join(block.text for block in final.content if block.type == "text")
