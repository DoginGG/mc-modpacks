# Aktualizowanie paczki NeoForge Survival

1. Otwórz Releases i edytuj draft `UPLOAD - NeoForge Survival`.
2. Usuń poprzedni załącznik, dodaj jeden ZIP o dowolnej nazwie (np. `neoforge-survival-1.1.7.zip`), zapisz draft. Nie publikuj draftu.
3. Harmonogram sprawdza paczkę co 10 minut (GitHub może opóźniać uruchomienia). Możesz też uruchomić Actions → Modpack publisher → Run workflow → publish.
4. Tryb test sprawdza ZIP bez publikowania; aby przetestować nowy ZIP bez ryzyka automatycznej publikacji, najpierw wyłącz harmonogram/workflow lub użyj osobnej gałęzi i testów jednostkowych. Tryb setup tworzy draft.

Publisher zwiększa ostatni człon wersji, sprawdza ZIP i SHA256, publikuje release i dopiero potem aktualizuje index.json. Nie zmienia launchera ani serwera. Stare wydania pozostają dostępne. ZIP musi zachować dotychczasową strukturę; kontrola nie uruchamia Minecrafta. Zmiana wersji loadera wymaga osobnej zmiany konfiguracji. Limit pojedynczego załącznika GitHub Releases to 2 GiB. GitHub może wyłączyć harmonogram publicznego repo po 60 dniach braku aktywności.
