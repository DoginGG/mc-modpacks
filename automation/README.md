# Aktualizowanie paczki NeoForge Survival

1. Otwórz Releases i edytuj draft `UPLOAD - NeoForge Survival`.
2. Dodaj jeden ZIP (jeśli pozostał poprzedni, sprawdź logi przed jego ręcznym usunięciem) o dowolnej nazwie (np. `neoforge-survival-1.1.7.zip`), zapisz draft. Nie publikuj draftu.
3. Harmonogram sprawdza paczkę co 10 minut (GitHub może opóźniać uruchomienia). Możesz też uruchomić Actions → Modpack publisher → Run workflow → publish.
4. Po udanej publikacji i weryfikacji index.json na main lub po potwierdzeniu identyczności z aktualnym wydaniem, tryb publish usuwa wyłącznie przetworzony załącznik z draftu UPLOAD. W razie błędu ZIP pozostaje. Opublikowane wydania nie są usuwane.
5. Tryb test sprawdza ZIP bez publikowania i usuwania; aby przetestować nowy ZIP bez ryzyka automatycznej publikacji, najpierw wyłącz harmonogram/workflow lub użyj osobnej gałęzi i testów jednostkowych. Tryb setup tworzy draft.

Publisher zwiększa ostatni człon wersji, sprawdza ZIP i SHA256, publikuje release i dopiero potem aktualizuje index.json. Nie zmienia launchera ani serwera. Stare wydania pozostają dostępne. ZIP musi zachować dotychczasową strukturę; kontrola nie uruchamia Minecrafta. Zmiana wersji loadera wymaga osobnej zmiany konfiguracji. Limit pojedynczego załącznika GitHub Releases to 2 GiB. GitHub może wyłączyć harmonogram publicznego repo po 60 dniach braku aktywności.

## Changelog i kontrola paczki

Każde nowe wydanie zawiera różnice modów (dodane, usunięte, zmienione według mod ID i SHA256) oraz ostrzeżenia kompatybilności. Sprawdzane są struktura katalogu plików JAR względem poprzedniej paczki (bezpośrednio w ZIP-ie lub w jednym podfolderze), poprawność archiwów JAR, duplikaty ścieżek i identyfikatorów oraz proste numeryczne zakresy wersji Minecraft i NeoForge z metadanych. Niezgodność wersji istniejącego, identycznego pliku JAR (SHA256) jest ostrzeżeniem; nowy lub zmieniony niezgodny mod blokuje publikację. Przy potwierdzonym rollbacku niezgodności deklaracji historycznego wydania są ostrzeżeniami. Brak lub nietypowe metadane powodują ostrzeżenia; nie jest to pełny test zależności ani uruchomienia gry.

## Rollback

1. Przywróć pasujące mody na serwerze i upewnij się, że nie ma oczekującej paczki w UPLOAD.
2. Actions → Modpack publisher → Run workflow → mode: rollback.
3. Wpisz starszą wersję (np. 1.1.5) w rollback_version i zaznacz server_ready.
4. Uruchom workflow. Zawartość starego wydania jest publikowana pod kolejnym numerem wersji, bez usuwania historii i bez cofania licznika. Gdy zawartość jest identyczna z aktualną, publikacja jest pomijana. Nie zmienia loadera ani konfiguracji serwera.

## Discord

Utwórz webhook na wybranym kanale Discord (Edytuj kanał → Integracje → Webhooki). W repozytorium Settings → Secrets and variables → Actions → New repository secret dodaj sekret DISCORD_WEBHOOK_URL z pełnym URL webhooka. Nie umieszczaj go w plikach repozytorium. Uruchom tryb discord-test, aby sprawdzić konfigurację. Sukces publikacji/rollbacku i błędy procesu wysyłają powiadomienia; brak aktualizacji nie generuje wiadomości. Brak sekretu nie blokuje publikacji, a awaria Discorda nie cofa wydania.
